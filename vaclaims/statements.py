"""Statements in support of a claim (VA Form 21-4138) and lay/witness statements (VA Form 21-10210): a drafter that
writes only the author's own first-hand facts, and a review that flags what weakens lay evidence.

The drafts never hold Social Security numbers or other identifiers; those go on the form by hand.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

FORMS = {
    "21-4138": "VA Form 21-4138, Statement in Support of Claim (Section II, Remarks)",
    "21-10210": "VA Form 21-10210, Lay/Witness Statement (item 17, Statement)",
}
RELATIONSHIPS = {
    "self": "the veteran",
    "served_with": "served with the veteran",
    "family_friend": "family member or friend of the veteran",
    "coworker": "coworker or supervisor of the veteran",
    "other": "other",
}
WRITER = re.compile(r"\[WRITER:[^\]]*\]")
AUTHORITY_BLOCK = re.compile(r"^Authority for considering this statement\n(?:- .*\n?)*", re.M)


def _body(text: str) -> str:
    """The writer's own words: without [WRITER: ...] prompts or the legal authority block."""
    return WRITER.sub(" ", AUTHORITY_BLOCK.sub("", text))


@dataclass
class Observation:
    when: str
    what: str
    where: str = ""


@dataclass
class StatementIntake:
    form: str
    author_name: str
    veteran_name: str
    claimed_issue: str
    relationship: str = "self"
    relationship_detail: str = ""
    known_since: str = ""
    in_service_event: str = ""
    observations: list[Observation] = field(default_factory=list)
    before: str = ""
    after: str = ""
    frequency: str = ""
    daily_impact: list[str] = field(default_factory=list)
    treatment: str = ""

    def __post_init__(self):
        if self.form not in FORMS:
            raise ValueError(f"form must be one of {list(FORMS)}")
        if self.relationship not in RELATIONSHIPS:
            raise ValueError(f"relationship must be one of {list(RELATIONSHIPS)}")
        if self.form == "21-4138" and self.relationship != "self":
            raise ValueError("VA Form 21-4138 is the veteran's or beneficiary's own statement; use 21-10210 for a witness")
        self.observations = [o if isinstance(o, Observation) else Observation(**o) for o in self.observations]

    @property
    def is_witness(self) -> bool:
        return self.relationship != "self"

    @classmethod
    def from_json(cls, path: str | Path) -> "StatementIntake":
        return cls(**json.loads(Path(path).read_text(encoding="utf-8")))


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


def draft(intake: StatementIntake) -> str:
    """A first-person statement built only from what the author provided; gaps become [WRITER: ...] prompts."""
    v, issue = intake.veteran_name, intake.claimed_issue
    lines = [f"Claimed issue: {issue}", ""]
    if intake.is_witness:
        relation = intake.relationship_detail or RELATIONSHIPS[intake.relationship]
        since = f" since {intake.known_since}" if intake.known_since else " [WRITER: since when, and how often you see them]"
        lines.append(f"My name is {intake.author_name}. I have known {v}{since}; I am the veteran's {relation}. "
                     f"I am writing about what I have personally seen of {v}'s {issue}.")
    else:
        lines.append(f"My name is {intake.author_name}. I am writing about my {issue}.")
    if intake.in_service_event:
        lines += ["", "What happened in service", _sentence(intake.in_service_event)]
    lines += ["", "What I saw" if intake.is_witness else "What happened and when"]
    if intake.observations:
        for o in intake.observations:
            where = f" at {o.where}" if o.where else ""
            lines.append(f"- In {o.when}{where}: {_sentence(o.what)}")
    else:
        lines.append("[WRITER: describe specific times you saw the symptoms yourself: when (month and year), where, "
                     "and exactly what you saw or heard.]")
    lines += ["", "Changes over time"]
    if intake.before or intake.after:
        if intake.before:
            lines.append(f"Before: {_sentence(intake.before)}")
        if intake.after:
            lines.append(f"Since then: {_sentence(intake.after)}")
    else:
        lines.append("[WRITER: describe what the veteran was like before, and what changed afterward.]")
    lines.append(_sentence(f"How often: {intake.frequency}") if intake.frequency
                 else "[WRITER: how often the symptoms happen, such as nightly or several times a week.]")
    lines += ["", "Effect on daily life and work"]
    if intake.daily_impact:
        lines += [f"- {_sentence(i)}" for i in intake.daily_impact]
    else:
        lines.append("[WRITER: specific examples of how it affects work, sleep, family life, and ordinary tasks.]")
    if intake.treatment and not intake.is_witness:
        lines += ["", "Treatment", _sentence(intake.treatment)]
    lines += ["", ("I have described only what I have personally seen and heard." if intake.is_witness
                   else "I have described my own symptoms and experiences.")]
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class Check:
    key: str
    ask: str
    why: str
    authority: tuple[str, ...]
    factor: str | None


CHECKS: tuple[Check, ...] = (
    Check("claimed_issue", "Name the claimed issue the statement supports.",
          "The form asks writers to indicate the claimed issue being addressed.", ("VA Form 21-10210, Section III",), None),
    Check("relationship", "Say who you are, how you know the veteran, and for how long.",
          "VA weighs how the writer came to know the facts.", ("38 C.F.R. § 3.159(a)(2)",), "competence"),
    Check("firsthand", "Describe what you yourself saw, heard, or experienced.",
          "Lay evidence is competent on facts the writer personally observed.",
          ("38 C.F.R. § 3.159(a)(2)", "VA Form 21-10210, item 17"), "competence"),
    Check("specifics", "Give specifics: months and years, places, and how often.",
          "Specific, dated accounts are more credible than general ones.",
          ("Caluza v. Brown, 7 Vet. App. 498 (1995)",), "plausibility"),
    Check("before_after", "Describe what changed: what the veteran was like before and after.",
          "Changes a witness saw firsthand help establish onset and continuity.", ("38 C.F.R. § 3.303(b)",), "consistency"),
    Check("daily_impact", "Give examples of the effect on work and daily life.",
          "Ratings are based on the ability to function in ordinary daily life, including work.", ("38 C.F.R. § 4.10",), None),
    Check("no_medical_conclusions", "Leave diagnoses and medical causes to clinicians; describe symptoms instead.",
          "A lay witness is generally not competent to give a diagnosis or say what caused a complex condition.",
          ("38 C.F.R. § 3.159(a)(2)", "Jandreau v. Nicholson, 492 F.3d 1372 (Fed. Cir. 2007)"), "competence"),
    Check("hearsay", "Separate what you saw yourself from what you were told.",
          "Second-hand accounts carry less weight than first-hand observation.", ("38 C.F.R. § 3.159(a)(2)",), "competence"),
    Check("length", "Give enough detail for a reader who does not know the veteran.",
          "Very short statements rarely establish anything specific.", (), None),
    Check("certification", "Certify the statement as true (or have it sworn) and sign and date it.",
          "Written testimony for service connection must be certified or under oath or affirmation.",
          ("38 C.F.R. § 3.200(b)",), None),
)

_PATTERNS = {
    "claimed_issue": r"\b(?:claimed issue|regarding|concerning|in support of|claim for)\b|^Re:",
    "relationship": r"\b(?:known|served with|my (?:husband|wife|spouse|son|daughter|father|mother|brother|sister|friend|"
                    r"coworker|supervisor)|I am the veteran|squad|platoon|unit)\b",
    "firsthand": r"\bI (?:saw|see|observed|witnessed|noticed|heard|watched|was (?:there|present|with)|have (?:seen|heard|noticed))\b"
                 r"|\bI (?:felt|feel|experienced|experience|was injured|injured|hurt|fell|woke|wake)\b",
    "specifics": r"\b(?:19|20)\d{2}\b|\b(?:January|February|March|April|May|June|July|August|September|October|November|"
                 r"December)\b|\b(?:nightly|daily|weekly|monthly|every (?:night|day|week)|times? a (?:day|week|month))\b",
    "before_after": r"\b(?:before|since|after|used to|no longer|anymore|changed|stopped|started)\b",
    "daily_impact": r"\b(?:work|job|sleep|family|daily|chores|drive|driving|walk|stairs|lift|shower|dress|social|friends)\b",
}
_CAUSAL = re.compile(r"\b(?:caused by|due to (?:his|her|their) (?:military )?service|because of (?:his|her|their) service|"
                     r"result of (?:his|her|their) (?:military )?service|is service[- ]connected|service[- ]related)\b", re.I)
_DIAGNOSIS = re.compile(r"\b(?:he|she|they) (?:has|have|suffers? from) (?:PTSD|depression|sleep apnea|radiculopathy|"
                        r"arthritis|a (?:\w+ )?disorder)\b", re.I)
_HEARSAY = re.compile(r"\b(?:(?:he|she|they) told me|I was told|I heard that|reportedly|according to (?:him|her|them))\b", re.I)


@dataclass
class Finding:
    check: Check
    status: str
    detail: str = ""


@dataclass
class StatementReview:
    findings: list[Finding]
    suggested_ratings: dict[str, str]
    open_prompts: list[str]

    @property
    def problems(self) -> list[Finding]:
        return [f for f in self.findings if f.status != "ok"]


def review(text: str, on_form: bool = False) -> StatementReview:
    """Flag what weakens a lay statement. A text scan: a person must confirm each flag.

    With on_form=True the statement will be copied onto VA Form 21-4138 or 21-10210, whose own certification
    and signature block satisfy § 3.200(b), so the certification check is skipped."""
    prompts = [p[len("[WRITER:"):-1].strip() for p in WRITER.findall(text)]
    body = _body(text)
    findings = []
    for check in CHECKS:
        status, detail = "ok", ""
        if check.key in _PATTERNS and not re.search(_PATTERNS[check.key], body, re.I | re.M):
            status, detail = "missing", "Not found in the statement."
        if check.key == "no_medical_conclusions":
            hits = [m.group(0) for rx in (_CAUSAL, _DIAGNOSIS) for m in rx.finditer(body)]
            if hits:
                status, detail = "weak", "Medical conclusion in a lay statement: " + "; ".join(dict.fromkeys(hits))
        if check.key == "hearsay":
            hits = [m.group(0) for m in _HEARSAY.finditer(body)]
            if hits:
                status, detail = "weak", "Second-hand: " + "; ".join(dict.fromkeys(hits))
        if check.key == "certification":
            certified = re.search(r"\b(?:certify|under (?:penalty of perjury|oath)|sworn|affirm\w*)\b", body, re.I)
            signed = re.search(r"\bsignature\b|/s/", body, re.I)
            if on_form:
                status, detail = "ok", "The form's certification and signature block cover this."
            elif not (certified and signed):
                status, detail = "missing", ("No certification and signature; without them it does not meet "
                                             "§ 3.200(b).")
        if check.key == "length" and len(body.split()) < 120:
            status, detail = "weak", f"Only {len(body.split())} words."
        findings.append(Finding(check, status, detail))
    return StatementReview(findings, _ratings(findings), prompts)


def _ratings(findings: list[Finding]) -> dict[str, str]:
    level = {"ok": "strong", "weak": "adequate", "missing": "weak"}
    order = ["weak", "adequate", "strong"]
    out: dict[str, list[str]] = {}
    for f in findings:
        if f.check.factor:
            out.setdefault(f.check.factor, []).append(level[f.status])
    return {k: min(v, key=order.index) for k, v in out.items()}


# Regulation quotes are verified against data/govinfo/ECFR-title38.xml by the tests. Case citations and their
# verification status are in CASE_LAW.md; the statute is not in this project's data.
REGULATION_AUTHORITIES: tuple[tuple[str, str], ...] = (
    ("3.303(a)", "service connection is decided on \"all pertinent medical and lay evidence\" and \"review of the "
                 "entire evidence of record.\""),
    ("3.159(a)(2)", "\"Lay evidence is competent if it is provided by a person who has knowledge of facts or "
                    "circumstances and conveys matters that can be observed and described by a lay person.\""),
    ("3.307(b)", "\"The factual basis may be established by medical evidence, competent lay evidence or both.\""),
    ("3.102", "\"Mere suspicion or doubt as to the truth of any statements submitted, as distinguished from "
              "impeachment or contradiction by evidence or known facts, is not justifiable basis for denying the "
              "application of the reasonable doubt doctrine.\""),
    ("3.200(b)", "this statement is certified as required for written testimony."),
)
STATUTE_AND_CASES: tuple[str, ...] = (
    "38 U.S.C. § 1154(a) (VA must give due consideration to all pertinent medical and lay evidence).",
    "Buchanan v. Nicholson, 451 F.3d 1331 (Fed. Cir. 2006) (lay evidence may not be found not credible solely "
    "because it lacks contemporaneous medical records).",
    "Jandreau v. Nicholson, 492 F.3d 1372 (Fed. Cir. 2007) (lay evidence can be competent to establish a diagnosis "
    "when the layperson can identify the condition, reports a contemporaneous diagnosis, or describes symptoms that "
    "later support a diagnosis).",
    "Davidson v. Shinseki, 581 F.3d 1313 (Fed. Cir. 2009) (VA may not categorically reject lay evidence because it is "
    "not medical evidence).",
    "Layno v. Brown, 6 Vet. App. 465 (1994) (a lay witness is competent to testify to what they observed through "
    "their senses).",
    "Barr v. Nicholson, 21 Vet. App. 303 (2007) (lay testimony is competent to establish observable symptoms).",
)
AUTHORITY_NOTE = ("Board of Veterans' Appeals decisions bind only the case decided (38 C.F.R. § 20.1303), so this "
                  "block cites the statute, the regulations, and precedential court decisions instead. The case "
                  "citations were checked against published sources (see CASE_LAW.md); the statute, 38 U.S.C. "
                  "§ 1154(a), is not in this project's data, so confirm it before filing.")


def authority_block() -> str:
    lines = ["Authority for considering this statement"]
    lines += [f"- 38 C.F.R. § {cite}: {text}" for cite, text in REGULATION_AUTHORITIES]
    lines += [f"- {item}" for item in STATUTE_AND_CASES]
    return "\n".join(lines)


EVIDENCE_INTAKE = "Department of Veterans Affairs, Evidence Intake Center, P.O. Box 4444, Janesville, WI 53547-4444"
CERTIFICATION = ("I certify that the statements in this memorandum are true and correct to the best of my knowledge "
                 "and belief.")


def memo(intake: StatementIntake, text: str, date_line: str = "[WRITER: date]", authorities: bool = True) -> str:
    """The statement as a signed memorandum. No form is required for evidence; written testimony for service
    connection must be certified or under oath or affirmation (38 C.F.R. § 3.200(b))."""
    kind = "Lay/witness statement" if intake.is_witness else "Statement in support of claim"
    body = text.split("\n", 2)[2] if text.startswith("Claimed issue:") else text
    lines = [
        f"MEMORANDUM: {kind.upper()}", "",
        f"To: {EVIDENCE_INTAKE}",
        f"From: {intake.author_name}" + (f" ({intake.relationship_detail or RELATIONSHIPS[intake.relationship]})"
                                         if intake.is_witness else ""),
        f"Date: {date_line}",
        f"Veteran: {intake.veteran_name}",
        "VA file number: [WRITER: write the veteran's VA file or claim number by hand on every page]",
        f"Re: {intake.claimed_issue}", "",
        *([authority_block(), ""] if authorities else []),
        "Statement",
        body.rstrip(), "",
        "Certification",
        CERTIFICATION + " I understand that the law provides severe penalties, including fine or imprisonment, for "
        "the willful submission of any statement or evidence of a material fact knowing it to be false.", "",
        "Signature: ______________________________    Date: ______________",
        f"Printed name: {intake.author_name}",
        "Telephone or email: [WRITER: contact information]",
    ]
    return "\n".join(lines) + "\n"


def form_worksheet(intake: StatementIntake, text: str) -> str:
    """Where each part goes on the paper form. Identifiers are left for the writer to enter by hand."""
    lines = [f"# {FORMS[intake.form]}", "",
             "Copy the statement onto the official form (July 2024 revision), or attach it as a continuation page.",
             "Write the veteran's Social Security or VA file number on every page by hand; this tool never stores it.", ""]
    if intake.form == "21-4138":
        lines += ["## Section I: Veteran/beneficiary's identification", "",
                  f"- 1. Name: {intake.veteran_name}", "- 2. Social Security number: (write on the form)",
                  "- 3. VA file number: (if applicable, write on the form)", "- 4-8. Date of birth, service number, phone, "
                  "email, mailing address: (write on the form)", "",
                  "## Section II: Remarks (continues on page 2)", ""]
    else:
        lines += ["## Section I: Veteran's identification", "",
                  f"- 1. Veteran's name: {intake.veteran_name}", "- 2-8. Social Security number, VA file number, date of "
                  "birth, address, phone, email: (write on the form)", "",
                  "## Section III: Statement, item 17 (continues on page 3)", ""]
    lines += ["```", text.rstrip(), "```", ""]
    lines += ["## Optional cover page", "",
              "The form's Remarks space is limited, so attach this as a cover page labeled with the veteran's name and "
              "VA file number.", "", "```", authority_block(), "```", ""]
    if intake.form == "21-10210" and intake.is_witness:
        lines += ["## Section IV: Witness contact information", "",
                  f"- 18. Witness name: {intake.author_name}",
                  f"- 19. Relationship (check all that apply): {RELATIONSHIPS[intake.relationship]}"
                  + (f" ({intake.relationship_detail})" if intake.relationship_detail else ""),
                  "- 20-21. Telephone and email: (write on the form)", ""]
    sign = "9-10" if intake.form == "21-4138" else "22A-22B"
    lines += [f"## Signature (items {sign})", "",
              f"{intake.author_name} must read the final statement, change anything that is not accurate, and sign and "
              "date it. The form certifies the statement is true and correct, and the law provides penalties for "
              "knowingly false statements."]
    return "\n".join(lines) + "\n"


# Elements that call for medical expertise; lay testimony on them is generally of little weight.
MEDICAL_ELEMENTS = {"nexus", "causation_or_aggravation", "link", "diagnosis", "not_natural_progress", "qualifying_illness"}
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


@dataclass
class StatementWeight:
    evidence: object | None
    weight: int
    reasons: list[str]
    review: StatementReview


def weigh_statement(text: str, element: str, on_form: bool = False, record_onset: str = "",
                    description: str = "Lay statement") -> StatementWeight:
    """Probative weight of a statement on one claim element, applying § 3.200(b) certification, § 3.159(a)(2)
    competence for that element, consistency with the record's onset date, and timing of the observations."""
    from .evidence import Evidence, weigh

    result = review(text, on_form)
    reasons: list[str] = []
    if any(f.check.key == "certification" and f.status != "ok" for f in result.findings):
        reasons.append("Not counted: written testimony for service connection must be certified or under oath or "
                       "affirmation (38 C.F.R. § 3.200(b)). Add the certification, then sign and date it.")
        return StatementWeight(None, 0, reasons, result)

    ratings = dict(result.suggested_ratings)
    if element in MEDICAL_ELEMENTS:
        ratings["competence"] = "weak"
        reasons.append(f"Offered on {element.replace('_', ' ')}, which calls for medical expertise. A lay witness is "
                       "competent to describe symptoms and events they observed, not medical cause or the diagnosis "
                       "of a complex condition, so it carries reduced weight here (38 C.F.R. § 3.159(a)(2); Jandreau v. "
                       "Nicholson, 492 F.3d 1372 (Fed. Cir. 2007)).")
    body = _body(text)
    years = sorted(int(y) for y in _YEAR.findall(body))
    record_years = sorted(int(y) for y in _YEAR.findall(record_onset or ""))
    if years and record_years:
        stated = min(years, key=lambda y: abs(y - record_years[0]))
        if abs(stated - record_years[0]) > 1:
            ratings["factual_accuracy"] = "weak"
            reasons.append(f"None of the statement's dates (nearest: {stated}) match the onset in the record "
                           f"({record_years[0]}); reconcile them or explain the difference.")
        else:
            ratings["factual_accuracy"] = "strong"
            reasons.append(f"The statement's dates are consistent with the onset in the record ({record_years[0]}).")
    else:
        ratings["factual_accuracy"] = "adequate"
    ratings["contemporaneity"] = "adequate" if years else "weak"
    reasons.append("The observations are dated, which helps place them in time." if years else
                   "The observations are not dated; add months and years.")
    reasons.append("Lack of medical records from the same period is not, by itself, a reason to discount it "
                   "(Buchanan v. Nicholson, 451 F.3d 1331 (Fed. Cir. 2006)).")
    evidence = Evidence(description, "lay_statement", True, ratings)
    return StatementWeight(evidence, weigh(evidence).weight, reasons, result)
