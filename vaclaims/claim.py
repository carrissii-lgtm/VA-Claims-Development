"""One claim file through every step: evidence assessment, nexus letter review or draft, C&P prep, rating outlook,
and (after a decision) the review options, with each step's output feeding the next.
"""

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from . import cp_prep, letter, nexus, review_options, schedule, statements
from .evidence import Evidence, weigh
from .ratings import Disability, combined_rating
from .service_connection import THEORIES, TheoryAssessment, assess

# The element a nexus opinion speaks to, for each theory that needs one.
NEXUS_ELEMENT = {"direct": "nexus", "secondary": "causation_or_aggravation", "ptsd": "link",
                 "aggravation": "not_natural_progress", "gulf_war": "qualifying_illness"}
OPINION_PROBLEMS = {"standard", "no_speculation", "rationale", "records_reviewed", "history", "causation_and_aggravation"}


@dataclass
class Claim:
    theory: str
    intake: dict
    evidence: dict = field(default_factory=dict)
    diagnostic_code: str | None = None
    nexus_letter: str | None = None
    current_ratings: list = field(default_factory=list)
    decision: dict | None = None
    statements: list = field(default_factory=list)
    base_dir: Path = Path(".")

    @classmethod
    def from_json(cls, path: str | Path) -> "Claim":
        path = Path(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(base_dir=path.parent, **data)


@dataclass
class ClaimReport:
    claim: Claim
    assessment: TheoryAssessment
    letter_review: nexus.Review | None
    letter_draft: letter.Draft | None
    prep: cp_prep.PrepSheet | None
    outlook: list[tuple[int, int]]
    current_combined: int | None
    problems: list[str]
    options: list[review_options.Option]
    notes: list[str]
    next_steps: list[str] = field(default_factory=list)
    statement_reviews: list = field(default_factory=list)


def _evidence(items: dict) -> dict[str, list[Evidence]]:
    return {k: [Evidence(**e) for e in v] for k, v in items.items()}


def derive_problems(assessment: TheoryAssessment, evidence: dict[str, list[Evidence]],
                    letter_review: nexus.Review | None) -> list[str]:
    """Translate what the earlier steps found into the review chooser's problem list."""
    problems = []
    if any(s.status != "established" for s in assessment.elements):
        problems.append("missing_evidence")
    if letter_review and {f.item.key for f in letter_review.problems} & OPINION_PROBLEMS:
        problems.append("weak_medical_opinion")
    for items in evidence.values():
        for e in items:
            if e.kind == "medical_opinion" and not e.favorable and any(
                    e.ratings.get(f) in ("weak", "absent") for f in ("rationale", "factual_accuracy", "consistency")):
                problems.append("inadequate_exam")
    return list(dict.fromkeys(problems))


def run(claim: Claim, today: date | None = None) -> ClaimReport:
    if claim.theory not in THEORIES:
        raise ValueError(f"Unknown theory {claim.theory!r}")
    notes: list[str] = []
    evidence = _evidence(claim.evidence)

    letter_review, letter_draft = None, None
    element = NEXUS_ELEMENT.get(claim.theory)
    if element and claim.nexus_letter:
        text = (claim.base_dir / claim.nexus_letter).read_text(encoding="utf-8")
        letter_review = nexus.review(text, claim.theory)
        favorable = letter_review.favorable if letter_review.favorable is not None else True
        evidence.setdefault(element, []).append(
            Evidence(f"Nexus letter ({claim.nexus_letter}), ratings from the automatic review", "medical_opinion",
                     favorable, letter_review.suggested_ratings))
        notes.append("The nexus letter's rubric ratings come from a text scan; confirm them before relying on them.")
    weak_letter = letter_review is not None and bool({f.item.key for f in letter_review.problems} & OPINION_PROBLEMS)
    if element and (claim.nexus_letter is None or weak_letter):
        letter_draft = letter.draft(letter.Intake(theory=claim.theory, **claim.intake))

    statement_reviews = []
    for item in claim.statements:
        text = (claim.base_dir / item["file"]).read_text(encoding="utf-8")
        weighed = statements.weigh_statement(text, item["element"], item.get("on_form", False),
                                             claim.intake.get("symptom_onset", ""), f"Statement ({item['file']})")
        statement_reviews.append((item, weighed))
        if weighed.evidence is not None:
            evidence.setdefault(item["element"], []).append(weighed.evidence)

    assessment = assess(claim.theory, evidence)

    prep, outlook, current = None, [], None
    if claim.diagnostic_code:
        prep = cp_prep.prep_sheet(claim.diagnostic_code)
        existing = [Disability(**r) for r in claim.current_ratings]
        current = combined_rating(existing).final_rating if existing else 0
        for rating in schedule.load()[claim.diagnostic_code].possible_ratings:
            if rating % 10 == 0:
                outlook.append((rating, combined_rating(existing + [Disability(rating)]).final_rating))

    problems, options = [], []
    if claim.decision:
        derived = derive_problems(assessment, evidence, letter_review)
        problems = list(dict.fromkeys([*claim.decision.get("problems", []), *derived]))
        situation = review_options.Situation(claim.decision.get("type", "initial"),
                                             date.fromisoformat(claim.decision["notice_date"]), problems,
                                             claim.decision.get("review_pending", False), today or date.today())
        options = review_options.choose(situation)
        for extra in (review_options.cue_hint(situation), review_options.court_note(situation)):
            if extra:
                notes.append(extra)
    report = ClaimReport(claim, assessment, letter_review, letter_draft, prep, outlook, current, problems, options, notes,
                         statement_reviews=statement_reviews)
    report.next_steps = _next_steps(report)
    return report


def _next_steps(report: ClaimReport) -> list[str]:
    steps = []
    for s in report.assessment.elements:
        if s.status != "established":
            steps.append(f"Strengthen {s.element.key.replace('_', ' ')} (§ {s.element.citation}): "
                         + "; ".join(s.element.evidence or ("evidence on this element",)) + ".")
    for item, weighed in report.statement_reviews:
        if weighed.evidence is None:
            steps.append(f"Certify `{item['file']}`: add the certification, then sign and date it (§ 3.200(b)).")
        elif weighed.review.problems:
            steps.append(f"Strengthen `{item['file']}`: " + "; ".join(f.check.ask for f in weighed.review.problems))
    lay_elements = [s for s in report.assessment.elements if s.status != "established"
                    and any("statement" in e.lower() for e in s.element.evidence)]
    if lay_elements and not report.statement_reviews:
        steps.append("Get a lay/witness statement (a certified memo or VA Form 21-10210) from someone who saw it, for: "
                     + ", ".join(s.element.key.replace("_", " ") for s in lay_elements) + ".")
    if report.letter_draft:
        why = "the current letter is weak" if report.letter_review else "there is no nexus letter yet"
        steps.append(f"Because {why}, give the clinician `nexus_checklist.md` and the draft in `nexus_draft.txt`.")
    if report.prep:
        steps.append("Read `cp_prep.md` before the C&P exam.")
    best = next((o for o in report.options if o.available), None)
    if best and report.claim.decision:
        notice = date.fromisoformat(report.claim.decision["notice_date"])
        try:
            deadline = notice.replace(year=notice.year + 1)
        except ValueError:
            deadline = notice.replace(year=notice.year + 1, day=28)
        by = f"by {deadline:%B} {deadline.day}, {deadline.year}"
        when = f"{by} to keep the original effective date" if best.key == "supplemental" else by
        steps.append(f"File a {best.name} ({best.form}) {when}.")
    return steps


def markdown(report: ClaimReport) -> str:
    c, a = report.claim, report.assessment
    name = c.intake.get("veteran_name", "Veteran")
    lines = [f"# Claim report: {name}, {c.intake.get('condition', '')}", "",
             "Not legal or medical advice. Generated from 38 C.F.R. and the evidence entered.", "",
             f"## 1. {a.theory.name} (38 C.F.R. § {a.theory.citation})", "",
             f"**{'All elements established' if a.met else 'Not yet established'}.**", ""]
    for s in a.elements:
        lines.append(f"- **{s.element.key}** [{s.status}] (§ {s.element.citation}): {s.detail}")
    for caution in a.theory.cautions:
        lines.append(f"- Caution: {caution}")
    lines += ["", "## 2. Nexus letter", ""]
    if report.letter_review:
        r = report.letter_review
        stance = {True: "favorable", False: "unfavorable", None: "no clear conclusion"}[r.favorable]
        w = weigh(Evidence("letter", "medical_opinion", r.favorable is not False, r.suggested_ratings))
        lines.append(f"Reviewed `{c.nexus_letter}`: {stance}; estimated rubric weight {w.weight}/100 if confirmed.")
        for f in r.problems:
            lines.append(f"- [{f.status}] {f.item.ask} {f.detail}")
        if not r.problems:
            lines.append("- No gaps found by the automatic review.")
    if report.letter_draft:
        d = report.letter_draft
        lines += ["", f"A new draft is in `nexus_draft.txt` for the clinician. It covers {len(d.done)} checklist items; "
                      f"the clinician must complete {len(d.not_yet_met)} more and {len(d.doctor_todo)} [DOCTOR: ...] items."]
    elif not report.letter_review:
        lines.append("This theory usually does not need a nexus opinion.")
    if report.prep:
        dc = report.prep.code
        lines += ["", f"## 3. C&P exam: DC {dc.code} {dc.full_title}", "",
                  "Full prep sheet in `cp_prep.md`. The examiner needs to record:", ""]
        lines += [f"- {m}" for m in report.prep.measures] or ["- See the prep sheet."]
        lines += ["", "## 4. Rating outlook", "",
                  f"Current combined rating: {report.current_combined}%.", "",
                  "| If this condition is rated | Combined rating would be |", "| --- | --- |"]
        lines += [f"| {r}% | {total}% |" for r, total in report.outlook]
    if report.statement_reviews:
        lines += ["", "## Statements", ""]
        for item, weighed in report.statement_reviews:
            gaps = "; ".join(f"[{f.status}] {f.check.key}" for f in weighed.review.problems) or "no gaps found"
            counted = f"weight {weighed.weight}/100" if weighed.evidence is not None else "not counted"
            lines.append(f"- `{item['file']}` on {item['element']}: {counted}; {gaps}")
            lines += [f"  - {r}" for r in weighed.reasons]
    if report.options:
        lines += ["", "## 5. After the decision: review options", ""]
        if report.problems:
            lines.append("Problems identified: " + ", ".join(report.problems) + ".")
            lines.append("")
        for n, o in enumerate(report.options, 1):
            flag = "" if o.available else " (not available)"
            lines.append(f"{n}. **{o.name}**{flag}: {o.form}, § {o.citation}. {o.deadline}")
            if o.reasons:
                lines.append(f"   Fits: {' '.join(o.reasons)}")
    if report.next_steps:
        lines += ["", "## Next steps", ""] + [f"{n}. {step}" for n, step in enumerate(report.next_steps, 1)]
    if report.notes:
        lines += ["", "## Notes", ""] + [f"- {n}" for n in report.notes]
    return "\n".join(lines) + "\n"


def write(report: ClaimReport, out_dir: str | Path) -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = [out / "report.md"]
    written[0].write_text(markdown(report), encoding="utf-8")
    if report.letter_draft:
        written.append(out / "nexus_draft.txt")
        written[-1].write_text(report.letter_draft.text, encoding="utf-8")
        written.append(out / "nexus_checklist.md")
        written[-1].write_text(nexus.checklist_markdown(report.claim.theory), encoding="utf-8")
    if report.prep:
        written.append(out / "cp_prep.md")
        written[-1].write_text(cp_prep.markdown(report.prep), encoding="utf-8")
    return written
