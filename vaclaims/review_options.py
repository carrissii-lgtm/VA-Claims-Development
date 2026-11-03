"""After a decision: which review option fits what went wrong, under 38 C.F.R. §§ 3.2500-3.2601 and 20.202-20.203,
and a screen for clear and unmistakable error (CUE) in a final decision (§ 3.105(a); §§ 20.1400-20.1411).
"""

import gzip
import urllib.request
from dataclasses import dataclass, field
from datetime import date

from .cfr import _parse_section

PROBLEMS = {
    "missing_evidence": "An element had no evidence or too little, such as no nexus opinion.",
    "weak_medical_opinion": "The favorable medical opinion was weak: no rationale, hedged, or an inaccurate history.",
    "new_theory": "A theory of entitlement that was not raised before, such as secondary instead of direct.",
    "evidence_overlooked": "VA overlooked or misread evidence that was already in the file.",
    "law_misapplied": "VA applied the wrong rule or rating criteria to the evidence in the file.",
    "duty_to_assist": "VA did not get records or provide an examination it should have.",
    "inadequate_exam": "The VA examination was inadequate: no rationale, a wrong history, or ignored lay evidence.",
    "credibility": "VA doubted the veteran's or a witness's account.",
    "want_hearing": "The veteran wants to testify to a Veterans Law Judge.",
}

LANES = {
    "supplemental": dict(
        name="Supplemental Claim", form="VA Form 20-0995", citation="3.2501",
        fits={"missing_evidence": 3, "weak_medical_opinion": 3, "new_theory": 3, "inadequate_exam": 2,
              "duty_to_assist": 2},
        how="Submit new and relevant evidence (a new nexus opinion, records, statements) or raise a new theory; "
            "VA's duty to assist applies again (§ 3.2501(c))."),
    "higher_level_review": dict(
        name="Higher-Level Review", form="VA Form 20-0996", citation="3.2601",
        fits={"evidence_overlooked": 3, "law_misapplied": 3, "duty_to_assist": 2, "inadequate_exam": 1},
        how="A senior adjudicator re-decides on the same record with no deference (§ 3.2601(i)); no new evidence "
            "(§ 3.2601(f)). A duty-to-assist error found here is sent back for correction (§ 3.2601(g)). You may "
            "request an informal conference to point out the error (§ 3.2601(h))."),
    "board_direct": dict(
        name="Board appeal, direct review docket", form="VA Form 10182", citation="20.202(b)(1)",
        fits={"law_misapplied": 2, "evidence_overlooked": 2},
        how="A Veterans Law Judge decides on the record as it was, with no new evidence or hearing."),
    "board_evidence": dict(
        name="Board appeal, evidence docket", form="VA Form 10182", citation="20.202(b)(3)",
        fits={"missing_evidence": 2, "weak_medical_opinion": 2, "new_theory": 2, "law_misapplied": 1,
              "inadequate_exam": 1},
        how="A Veterans Law Judge decides; new evidence may be submitted with the form and for 90 days after."),
    "board_hearing": dict(
        name="Board appeal, hearing docket", form="VA Form 10182", citation="20.202(b)(2)",
        fits={"want_hearing": 3, "credibility": 3, "missing_evidence": 1},
        how="Testify to a Veterans Law Judge; new evidence may be submitted at the hearing and for 90 days after."),
}

# Which reviews may follow which decision (§ 3.2500(c)).
NEXT = {
    "initial": ("supplemental", "higher_level_review", "board_direct", "board_evidence", "board_hearing"),
    "supplemental": ("supplemental", "higher_level_review", "board_direct", "board_evidence", "board_hearing"),
    "higher_level_review": ("supplemental", "board_direct", "board_evidence", "board_hearing"),
    "board": ("supplemental",),
    "court": ("supplemental",),
}
ONE_YEAR = {"higher_level_review": "3.2601(d)", "board_direct": "20.203(b)", "board_evidence": "20.203(b)",
            "board_hearing": "20.203(b)"}


@dataclass
class Situation:
    decision_type: str  # initial, supplemental, higher_level_review, board, court
    notice_date: date
    problems: list[str] = field(default_factory=list)
    review_pending: bool = False
    today: date = field(default_factory=date.today)

    def __post_init__(self):
        if self.decision_type not in NEXT:
            raise ValueError(f"decision_type must be one of {list(NEXT)}")
        unknown = set(self.problems) - set(PROBLEMS)
        if unknown:
            raise ValueError(f"Unknown problems {sorted(unknown)}; choose from {list(PROBLEMS)}")

    @property
    def days_since_notice(self) -> int:
        return (self.today - self.notice_date).days

    @property
    def within_one_year(self) -> bool:
        try:
            anniversary = self.notice_date.replace(year=self.notice_date.year + 1)
        except ValueError:
            anniversary = self.notice_date.replace(year=self.notice_date.year + 1, day=28)
        return self.today <= anniversary


@dataclass
class Option:
    key: str
    name: str
    form: str
    citation: str
    score: int
    reasons: list[str]
    deadline: str
    available: bool = True
    note: str = ""


def choose(situation: Situation) -> list[Option]:
    """Review options that may follow this decision, best fit first, with the reasons and deadlines."""
    options = []
    for key in NEXT[situation.decision_type]:
        lane = LANES[key]
        hits = [p for p in situation.problems if p in lane["fits"]]
        score = sum(lane["fits"][p] for p in hits)
        reasons = [PROBLEMS[p] for p in hits]
        available, note = True, ""
        if key in ONE_YEAR:
            deadline = f"Within one year of the decision notice (§ {ONE_YEAR[key]})."
            if not situation.within_one_year:
                available, note = False, "The one-year filing period has passed."
        else:
            deadline = ("Any time (§ 3.2500(a)(2)). Filed within one year of the notice, it keeps the original "
                        "effective date (§ 3.2500(h)(1)); later, the effective date generally follows the new "
                        "filing (§ 3.2500(h)(2)).")
            if not situation.within_one_year:
                note = "More than a year has passed, so a grant would generally date from this new filing."
        if key == "higher_level_review" and situation.problems and not hits:
            score -= 1
        if key == "higher_level_review" and {"missing_evidence", "weak_medical_opinion", "new_theory"} & set(situation.problems):
            note = (note + " " if note else "") + "New evidence cannot be considered in a Higher-Level Review."
        options.append(Option(key, lane["name"], lane["form"], lane["citation"], score, reasons, deadline, available,
                              (note + " " + lane["how"]).strip()))
    if situation.review_pending:
        for o in options:
            o.note = ("A review is already pending on this issue; you cannot file another at the same time "
                      "(§ 3.2500(b)), but you may withdraw it and switch (§ 3.2500(d)-(e)). " + o.note)
    options.sort(key=lambda o: (not o.available, -o.score))
    return options


def cue_hint(situation: Situation) -> str | None:
    """Point to a CUE screen when the review deadlines have passed but the problem is an error in the record itself."""
    record_errors = {"law_misapplied", "evidence_overlooked"} & set(situation.problems)
    if situation.within_one_year or not record_errors:
        return None
    return ("The one-year review period has passed, but the problem is an error in the decision itself. If the "
            "decision is final, screen it for clear and unmistakable error (§ 3.105(a)(1); § 20.1403 for Board "
            "decisions), judged under the law as it stood then (`vaclaims cite SECTION --as-of DATE`).")


def court_note(situation: Situation) -> str | None:
    if situation.decision_type != "board":
        return None
    return ("After a Board decision you may also appeal to the U.S. Court of Appeals for Veterans Claims "
            "(§ 3.2500(c)(3)). The 120-day deadline is set by statute (38 U.S.C. § 7266), which is not in this data; "
            "confirm it before relying on it.")


# Clear and unmistakable error -------------------------------------------------------------------------------

CUE_KINDS = {
    "law_misapplied": "The law in effect at the time was applied incorrectly.",
    "facts_not_before_adjudicator": "The correct facts, as they were known then, were not before the adjudicator.",
    "weighing": "A disagreement with how the evidence was weighed.",
    "duty_to_assist": "VA failed in its duty to assist.",
    "new_diagnosis": "A later diagnosis that \"corrects\" the earlier one.",
    "later_interpretation": "A later change in how the law is interpreted.",
}
CUE_EXCLUDED = {
    "weighing": "20.1403(d)(3)",
    "duty_to_assist": "20.1403(d)(2)",
    "new_diagnosis": "20.1403(d)(1)",
    "later_interpretation": "20.1403(e)",
}


@dataclass
class CueAllegation:
    description: str
    kind: str
    outcome_manifestly_different: bool
    undebatable: bool
    based_on_record_and_law_at_the_time: bool

    def __post_init__(self):
        if self.kind not in CUE_KINDS:
            raise ValueError(f"kind must be one of {list(CUE_KINDS)}")


@dataclass
class CueScreen:
    viable: bool
    reasons: list[str]
    filing: str


def cue_screen(decision_type: str, final: bool, allegation: CueAllegation) -> CueScreen:
    """Screen one alleged error against the CUE elements. Passing the screen means it is worth a closer look."""
    board = decision_type == "board"
    cite = "20.1403" if board else "3.105(a)(1)"
    reasons = []
    if not final:
        reasons.append("The decision is not yet final (§ 3.160(d)), so CUE does not apply. Use a review option; "
                       "before final adjudication VA also revises binding decisions that are clearly erroneous, "
                       "a lower bar than CUE (§ 3.105(a)(2)).")
    if allegation.kind in CUE_EXCLUDED:
        reasons.append(f"{CUE_KINDS[allegation.kind]} This is not CUE (§ {CUE_EXCLUDED[allegation.kind]}).")
    if not allegation.based_on_record_and_law_at_the_time:
        reasons.append(f"CUE must rest on the record and the law that existed when the decision was made (§ {cite}).")
    if not allegation.outcome_manifestly_different:
        reasons.append("The error must be one that would have manifestly changed the outcome (§ 20.1403(c)).")
    if not allegation.undebatable:
        reasons.append("The error must be undebatable: reasonable minds could not differ (§ 20.1403(a)).")
    viable = not reasons
    if viable:
        reasons.append(f"{CUE_KINDS[allegation.kind]} The allegation meets each CUE element on its face (§ {cite}).")
    filing = ("A written motion to the Board, filed at any time (§ 20.1404(c)), stating the specific error, its "
              "factual or legal basis, and why the result would have been manifestly different; general allegations "
              "are dismissed (§ 20.1404(b))." if board else
              "A written request to the regional office to revise the decision for clear and unmistakable error "
              "(§ 3.105(a)), identifying the specific error and why the outcome would have been manifestly different. "
              "A supplemental claim cannot be filed on the denial of such a request (§ 3.2500(f)).")
    return CueScreen(viable, reasons, filing)


ECFR_POINT_IN_TIME = "https://www.ecfr.gov/api/versioner/v1/full/{date}/title-38.xml?part={part}&section={section}"


def law_at(section: str, on: date):
    """The text of a Title 38 section as it read on a past date, from the eCFR (history begins in 2017)."""
    if on < date(2017, 1, 3):
        raise ValueError("eCFR history starts in January 2017; use the govinfo annual CFR edition for earlier dates.")
    url = ECFR_POINT_IN_TIME.format(date=on.isoformat(), part=section.split(".")[0], section=section)
    request = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": "vaclaims"})
    with urllib.request.urlopen(request, timeout=60) as r:
        body = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return _parse_section(section, body.decode("utf-8"))
