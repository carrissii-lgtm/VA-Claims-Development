"""Decision audit: an overall check of a VA decision letter against the rules VA must apply, question by question,
with the regulation behind each and the review path that fits a problem. It builds on the decision-letter reader and
adds what the person knows about the claim (what was claimed and submitted, dates, ratings, work status).

Pattern matching only. A "problem" or "check" is a lead to confirm by reading the letter and the file; "can't tell"
means the letter does not say enough either way. Not legal advice.

Context (JSON, all optional):
  {"claimed": ["sleep apnea", ...],            # conditions on the claim form
   "evidence_submitted": ["CPAP sleep study", ...],
   "lay_statements": true,                       # buddy, spouse, or the veteran's own statements were submitted
   "musculoskeletal": true,                      # joints, spine, or muscles are rated (or DC 5000-5399)
   "severity_changed": "2025-09",                # evidence shows the condition changed during the period
   "claim_date": "2025-01-15", "intent_to_file_date": "2024-11-01",
   "ratings": [50, 30, 10],                      # every service-connected rating after the decision
   "unable_to_work": true,
   "decision_type": "initial"}                   # initial, supplemental, higher_level_review, board, court
"""

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path

from .decision_letter import LetterReading, read
from .ratings import combine

STATUSES = ("ok", "problem", "check", "can't tell", "n/a")

# Review paths, by kind of problem (38 C.F.R. § 3.2500).
PATHS = {
    "law": ("Higher-Level Review", "3.2601", "A senior reviewer looks again at the same evidence for an error in "
            "applying the law or in weighing the evidence; no new evidence."),
    "evidence": ("Supplemental Claim", "3.2501", "Submit new and relevant evidence that fills the gap."),
    "undecided": ("Ask VA to decide the issue", "3.103(f)", "An issue that was claimed but not decided is still "
                  "pending; write to VA and identify it. It is not a review of this decision."),
}
# Audit checks, mapped to the review-option chooser's problem categories (review_options.PROBLEMS).
REVIEW_PROBLEMS = {
    "evidence_considered": "evidence_overlooked", "lay_evidence": "evidence_overlooked",
    "duty_to_assist": "duty_to_assist", "benefit_of_doubt": "law_misapplied", "higher_of_two": "law_misapplied",
    "staged_ratings": "law_misapplied", "functional_loss": "law_misapplied", "effective_date": "law_misapplied",
    "combined_math": "law_misapplied", "pyramiding": "law_misapplied", "notice": "law_misapplied",
    "favorable_findings": "law_misapplied", "tdiu": "law_misapplied",
}
CUE_PATH = ("Clear and unmistakable error screen", "3.105(a)(1)", "More than a year has passed, so the decision is "
            "final; only an undebatable error of fact or law that changed the outcome reopens it "
            "(`python -m vaclaims cue`). New evidence goes in a Supplemental Claim.")


@dataclass
class Check:
    key: str
    question: str
    authority: list[str]
    status: str
    detail: str
    path: str = ""  # key into PATHS when status is "problem" or "check"


@dataclass
class Audit:
    decision_date: str | None
    final: bool
    checks: list[Check]
    next_steps: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    review_problems: list[str] = field(default_factory=list)
    best_review: str = ""


def _has(text: str, pattern: str) -> bool:
    return re.search(pattern, text, re.I) is not None


def _date(value: str | None) -> date | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%Y-%m"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    return None


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", text.lower())}


def _mentioned(item: str, text: str) -> bool:
    """An item counts as mentioned if most of its longer words appear in the letter."""
    words = _words(item)
    return bool(words) and len(words & _words(text)) >= max(1, len(words) - len(words) // 3)


def audit(text: str, context: dict | None = None, today: date | None = None,
          reading: LetterReading | None = None, document=None) -> Audit:
    """`document` (a vaclaims.documents.Document) adds page numbers to quotes from a PDF or scan."""
    ctx, today = context or {}, today or date.today()
    r = reading or read(text)
    denied = [i for i in r.issues if i.outcome == "denied"]
    rated = [i for i in r.issues if i.percent is not None or _has(i.text, r"evaluation|rating")]
    checks: list[Check] = []

    # 1. Notice contents (§ 3.103(f)).
    missing = []
    if not r.issues:
        missing.append("the issues decided (f)(1)")
    if not _has(text, r"evidence (?:we )?(?:considered|used|reviewed)|we (?:considered|reviewed)|evidence:"):
        missing.append("a summary of the evidence considered (f)(2)")
    if denied and not r.reasons:
        missing.append("the elements not met for the denied issues (f)(5)")
    if rated and not _has(text, r"next higher|higher (?:evaluation|rating)|(?:criteria|requirements) for (?:a )?"
                                r"(?:\d+ percent|higher)"):
        missing.append("the criteria for the next higher rating (f)(6)")
    if not _has(text, r"higher-level review|supplemental claim|board appeal|review options"):
        missing.append("the review options (f)(8)")
    checks.append(Check("notice", "Does the letter contain what § 3.103(f) requires?", ["3.103(f)"],
                        "problem" if missing else "ok",
                        ("Missing or not found: " + "; ".join(missing) + ". Enclosures may hold some of these; "
                         "check them before relying on this.") if missing else "All required parts were found.",
                        "law" if missing else ""))

    # 2. Benefit of the doubt (§ 3.102).
    if not denied and not rated:
        status, detail = "n/a", "No denial or rating to weigh."
    elif _has(text, r"benefit of the doubt|reasonable doubt|approximate balance|equipoise"):
        status, detail = "ok", "The letter addresses the benefit of the doubt; check that the reasoning matches it."
    elif denied and (r.favorable_findings or ctx.get("evidence_submitted")):
        status, detail = "check", ("An issue was denied while favorable evidence is in the file, and the letter does "
                                   "not say how reasonable doubt was resolved. When the evidence is in approximate "
                                   "balance, doubt goes to the veteran.")
    else:
        status, detail = "can't tell", "The letter does not mention the benefit of the doubt."
    checks.append(Check("benefit_of_doubt", "Was the benefit of the doubt applied?", ["3.102"], status, detail,
                        "law" if status == "check" else ""))

    # 3. Higher of two ratings (§ 4.7).
    if not rated:
        status, detail = "n/a", "No rating was assigned or continued."
    elif _has(text, r"more nearly approximates"):
        status, detail = "ok", "The letter applies the 'more nearly approximates' test."
    else:
        status, detail = "check", ("The letter does not say whether the symptoms more nearly approximate a higher "
                                   "rating. Compare the evidence with the next tier's criteria "
                                   "(`python -m vaclaims dc <code>`).")
    checks.append(Check("higher_of_two", "Was the higher of two ratings considered?", ["4.7"], status, detail,
                        "law" if status == "check" else ""))

    # 4. Staged ratings (Fenderson v. West; Hart v. Mansfield).
    staged = len(set(re.findall(r"(\d{1,3}) percent", text))) > 1 and _has(text, r"\bfrom\b.{0,40}\b(?:to|until)\b|"
                                                                                r"effective")
    if not rated:
        status, detail = "n/a", "No rating was assigned or continued."
    elif ctx.get("severity_changed") and not staged:
        status, detail = "problem", (f"The file shows the condition changed around {ctx['severity_changed']}, but "
                                     "the letter assigns one rating for the whole period. Separate ratings for "
                                     "separate periods are required when the facts show distinct periods of "
                                     "different severity (Fenderson v. West; Hart v. Mansfield).")
    elif staged:
        status, detail = "ok", "The letter appears to assign ratings for different periods; check the dates."
    else:
        status, detail = "check", ("One rating covers the whole period. If the condition was better or worse at any "
                                   "time during the appeal period, ask for staged ratings (Fenderson v. West; "
                                   "Hart v. Mansfield).")
    checks.append(Check("staged_ratings", "Should the rating have been staged by time period?",
                        ["4.2", "Fenderson v. West, 12 Vet. App. 119 (1999)",
                         "Hart v. Mansfield, 21 Vet. App. 505 (2007)"], status, detail,
                        "law" if status in ("problem", "check") else ""))

    # 5. Evidence considered and whole history (§§ 4.1, 4.2; § 3.103(f)(2)).
    submitted = ctx.get("evidence_submitted", [])
    unlisted = [e for e in submitted if not _mentioned(e, text)]
    if not submitted:
        status, detail = "can't tell", "List the evidence submitted in the context file to check it against the letter."
    elif unlisted:
        status, detail = "problem", ("Submitted but not found in the letter: " + "; ".join(unlisted) + ". VA must "
                                     "consider the whole history; check the evidence list in the enclosures.")
    else:
        status, detail = "ok", "Every submitted item appears in the letter."
    checks.append(Check("evidence_considered", "Was all the evidence considered?", ["4.1", "4.2", "3.103(f)(2)"],
                        status, detail, "law" if status == "problem" else ""))

    # 6. Lay evidence (§ 3.159(a)(2)).
    if not ctx.get("lay_statements"):
        status, detail = "n/a" if "lay_statements" in ctx else "can't tell", "No lay statements reported."
    elif _has(text, r"statement|lay|buddy|testimony|you (?:reported|stated|said)"):
        status, detail = "ok", "The letter refers to the statements; check that it weighs them rather than dismissing them."
    else:
        status, detail = "problem", ("Lay statements were submitted but the letter does not mention them. Lay "
                                     "evidence is competent on what a person can observe.")
    checks.append(Check("lay_evidence", "Were lay statements considered?", ["3.159(a)(2)"], status, detail,
                        "law" if status == "problem" else ""))

    # 7. Functional loss for joints and spine (§§ 4.40, 4.45, 4.59).
    msk = ctx.get("musculoskeletal") or _has(text, r"\b(?:knee|back|spine|lumbar|cervical|shoulder|hip|ankle|elbow|"
                                                  r"wrist|range of motion|flexion)\b")
    if not msk:
        status, detail = "n/a", "No joint, spine, or muscle rating found."
    elif _has(text, r"flare|repetitive|functional loss|painful motion|pain on motion"):
        status, detail = "ok", "The letter addresses pain, flare-ups, or functional loss."
    else:
        status, detail = "check", ("A joint or spine rating with no mention of pain, flare-ups, repeated use, or "
                                   "functional loss. Examiners must estimate loss during flare-ups or explain why "
                                   "they cannot (Sharp v. Shulkin).")
    checks.append(Check("functional_loss", "Were pain, flare-ups, and functional loss considered?",
                        ["4.40", "4.45", "4.59"], status, detail, "law" if status == "check" else ""))

    # 8. Exam adequacy and duty to assist (§ 3.159(c)).
    problems = set(r.problems)
    if "inadequate_exam" in problems or "duty_to_assist" in problems:
        status, detail = "problem", ("The letter itself points to an exam gap or records not obtained. VA must make "
                                     "reasonable efforts to get records and provide an adequate exam; review the exam "
                                     "with `python -m vaclaims exam`.")
    elif _has(text, r"failed to report|did not report"):
        status, detail = "check", "The letter says an exam was missed; good cause can earn a new exam."
    else:
        status, detail = "can't tell", "No duty-to-assist gap stated in the letter; review the exam report itself."
    checks.append(Check("duty_to_assist", "Did VA get the records and an adequate exam?",
                        ["3.159(c)(1)", "3.159(c)(4)(i)"], status, detail,
                        "law" if status in ("problem", "check") else ""))

    # 9. Favorable findings (§ 3.104(c), § 3.103(f)(4)).
    if r.favorable_findings:
        status, detail = "ok", ("Favorable findings listed (binding later unless clearly and unmistakably wrong): "
                                + " / ".join(f + (document.cite(f) if document else "") for f in r.favorable_findings))
    elif denied:
        status, detail = "check", "No favorable findings listed for a denial; check the enclosures."
    else:
        status, detail = "can't tell", "No favorable findings found."
    checks.append(Check("favorable_findings", "Are favorable findings listed and kept?", ["3.104(c)", "3.103(f)(4)"],
                        status, detail, "law" if status == "check" else ""))

    # 10. Every claimed condition decided (§ 3.103(f)(1)).
    claimed = ctx.get("claimed", [])
    undecided = [c for c in claimed if not any(_mentioned(c, i.text) for i in r.issues) and not _mentioned(c, text)]
    if not claimed:
        status, detail = "can't tell", "List the claimed conditions in the context file to check them."
    elif undecided:
        status, detail = "problem", "Claimed but not decided: " + "; ".join(undecided) + "."
    else:
        status, detail = "ok", "Every claimed condition appears in the letter."
    checks.append(Check("all_decided", "Was every claimed condition decided?", ["3.103(f)(1)"], status, detail,
                        "undecided" if status == "problem" else ""))

    # 11. Effective date (§ 3.400).
    effective = [_date(d) for d in re.findall(r"effective (?:date (?:of |is )?)?((?:January|February|March|April|May|"
                                              r"June|July|August|September|October|November|December) \d{1,2}, \d{4})",
                                              text, re.I)]
    filed = [d for d in (_date(ctx.get("intent_to_file_date")), _date(ctx.get("claim_date"))) if d]
    granted = [i for i in r.issues if i.outcome == "granted"]
    if not granted:
        status, detail = "n/a", "Nothing was granted."
    elif not effective or not filed:
        status, detail = "can't tell", "Give the claim or intent-to-file date in the context file to compare."
    elif min(e for e in effective if e) > min(filed):
        status, detail = "check", (f"The effective date ({min(e for e in effective if e).isoformat()}) is later than "
                                   f"the earliest filing ({min(filed).isoformat()}). An intent to file can protect "
                                   "an earlier date; check the effective-date rules for this kind of claim.")
    else:
        status, detail = "ok", "The effective date is no later than the earliest filing."
    checks.append(Check("effective_date", "Is the effective date right?", ["3.400"], status, detail,
                        "law" if status == "check" else ""))

    # 12. Pyramiding (§ 4.14).
    if _has(text, r"pyramid"):
        status, detail = "check", ("The letter declines a separate rating as pyramiding. Separate ratings are allowed "
                                   "when the symptoms do not overlap (`python -m vaclaims protect`).")
    else:
        status, detail = "n/a", "No pyramiding finding in the letter."
    checks.append(Check("pyramiding", "Was a separate rating refused as double counting?", ["4.14"], status, detail,
                        "law" if status == "check" else ""))

    # 13. Combined rating math (§ 4.25).
    stated = re.search(r"combined (?:evaluation|rating|disability rating)[^.\d]{0,40}(\d{1,3}) percent", text, re.I)
    ratings = ctx.get("ratings")
    if not stated or not ratings:
        status, detail = "can't tell", "Needs the letter's combined rating and every rating in the context file."
    else:
        expected = combine(ratings)
        ok = int(stated.group(1)) == expected
        status = "ok" if ok else "check"
        detail = (f"Letter says {stated.group(1)}%; the combined ratings table gives {expected}% for {ratings}"
                  + ("." if ok else ", before any bilateral factor (§ 4.26). Run `python -m vaclaims combine`."))
    checks.append(Check("combined_math", "Is the combined rating right?", ["4.25"], status, detail,
                        "law" if status == "check" else ""))

    # 14. TDIU or extraschedular raised by the record (§ 4.16(b), § 3.321(b)(1)).
    raised = ctx.get("unable_to_work") or _has(text, r"unable to work|unemploy|lost (?:your|his|her) job")
    if not raised:
        status, detail = "n/a", "Inability to work was not reported."
    elif _has(text, r"individual unemployability|TDIU|extra-?schedular"):
        status, detail = "ok", "The letter addresses unemployability or extraschedular rating."
    else:
        status, detail = "problem", ("The record raises inability to work, but the letter does not decide "
                                     "unemployability. Run `python -m vaclaims strength` on a TDIU claim file and "
                                     "file VA Form 21-8940.")
    checks.append(Check("tdiu", "Did VA address unemployability raised by the record?", ["4.16(b)", "3.321(b)(1)"],
                        status, detail, "law" if status == "problem" else ""))

    decided = _date(r.decision_date)
    final = bool(decided) and (today - decided).days > 365
    steps = []
    flagged = [c for c in checks if c.status in ("problem", "check")]
    for kind in ("law", "evidence", "undecided"):
        keys = [c.key for c in flagged if c.path == kind]
        if not keys:
            continue
        name, cite, why = CUE_PATH if final and kind == "law" else PATHS[kind]
        steps.append(f"{name} (38 C.F.R. § {cite}) for: {', '.join(k.replace('_', ' ') for k in keys)}. {why}")
    if flagged and any(c.key in ("evidence_considered", "duty_to_assist") for c in flagged) and not final:
        steps.append("If new evidence would close the gap instead, a Supplemental Claim (38 C.F.R. § 3.2501) lets you "
                     "add it.")
    review_problems = sorted({REVIEW_PROBLEMS[c.key] for c in flagged if c.key in REVIEW_PROBLEMS}
                             | {p for p in r.problems if p in ("inadequate_exam", "duty_to_assist", "credibility")})
    best_review = ""
    if decided and review_problems:
        from .review_options import Situation, choose

        options = choose(Situation(ctx.get("decision_type", "initial"), decided, review_problems, today=today))
        best = next((o for o in options if o.available), None)
        if best:
            best_review = f"{best.name} ({best.form}, 38 C.F.R. § {best.citation}). {best.deadline}"
            steps.insert(0, f"Best fit from the review-option chooser: {best_review}")
    if any(c.status == "problem" for c in checks):
        steps.append("Turn the problems into a signed rebuttal memo: `python -m vaclaims rebuttal-session start --input <rebuttal input JSON>` (format: examples/rebuttal_input_sample.json).")
    notes = ["Pattern matching on the letter; confirm each lead by reading the letter, its enclosures, and the file.",
             "This is a checklist for review, not legal advice; an accredited representative can confirm the path."]
    if document is not None:
        notes = [n for n in (document.summary(), *document.notes) if n] + notes
    return Audit(r.decision_date, final, checks, steps, notes, review_problems, best_review)


def markdown(a: Audit) -> str:
    counts = {s: sum(c.status == s for c in a.checks) for s in STATUSES}
    unknown = counts["can't tell"]
    lines = ["# Decision audit", "",
             f"Decision date: {a.decision_date or 'not found'}"
             + (" (more than a year ago: final)" if a.final else ""), "",
             f"{counts['problem']} problem(s), {counts['check']} to check, {counts['ok']} ok, "
             f"{unknown} can't tell, {counts['n/a']} not applicable.", "",
             "| Question | Authority | Result | Detail |", "| --- | --- | --- | --- |"]
    for c in a.checks:
        auth = "; ".join(x if " v. " in x else f"§ {x}" for x in c.authority)
        lines.append(f"| {c.question} | {auth} | {c.status} | {c.detail} |")
    if a.next_steps:
        lines += ["", "## Next steps", ""] + [f"- {s}" for s in a.next_steps]
    if a.review_problems:
        lines += ["", "Compare every review option: `python -m vaclaims options --notice-date <YYYY-MM-DD> "
                  + " ".join(f"--problem {p}" for p in a.review_problems) + "`"]
    lines += [""] + [f"_{n}_" for n in a.notes]
    return "\n".join(lines) + "\n"


def to_json(a: Audit) -> str:
    return json.dumps(asdict(a), indent=1, ensure_ascii=False) + "\n"


def from_files(letter: str | Path, context: str | Path | None = None, today: date | None = None) -> Audit:
    ctx = json.loads(Path(context).read_text(encoding="utf-8")) if context else {}
    from .documents import load

    document = load(letter)
    return audit(document.text, ctx, today, document=document)
