"""Filing package: an evidence index, a cover memo, the forms the claim likely needs, and a pre-submission check
that catches what most often weakens a claim before it is filed.
"""

from dataclasses import dataclass, field
from pathlib import Path

from .claim import Claim, run
from .evidence import Evidence
from .service_connection import assess
from .intake import IntakeResult, intake
from .nexus import PLACEHOLDER
from .statements import EVIDENCE_INTAKE, WRITER, review as statement_review

# Form numbers to confirm against va.gov before filing; versions change.
FORMS = {
    "claim": ("VA Form 21-526EZ", "Application for disability compensation"),
    "intent_to_file": ("VA Form 21-0966", "Intent to File, to hold the effective date while evidence is gathered"),
    "records_release": ("VA Forms 21-4142 and 21-4142a", "Authorization for VA to request private records"),
    "tdiu": ("VA Form 21-8940", "Total disability based on unemployability"),
    "aid_and_attendance": ("VA Form 21-2680", "Aid and attendance or housebound examination"),
    "ptsd_stressor": ("VA Form 21-0781", "Statement in support of a PTSD stressor"),
}


@dataclass
class Check:
    item: str
    passed: bool
    detail: str = ""


@dataclass
class Package:
    claim: Claim
    documents: list[IntakeResult]
    checks: list[Check]
    forms: list[tuple[str, str]]
    notes: list[str] = field(default_factory=list)
    assessment: object = None
    report: object = None

    @property
    def ready(self) -> bool:
        return all(c.passed for c in self.checks)


def build(claim_path: str | Path, documents: list[str | Path], tdiu: bool = False,
          aid_and_attendance: bool = False, records_release: bool = False) -> Package:
    claim = Claim.from_json(claim_path)
    report = run(claim)
    onset = claim.intake.get("symptom_onset", "")
    results = [intake(d, claim.theory, onset) for d in documents]
    # The package's own documents are the evidence being filed: weigh them with the claim file's listed evidence.
    evidence = {k: [Evidence(**e) for e in v] for k, v in claim.evidence.items()}
    for r in results:
        for element in r.elements:
            if r.evidence_for(element) is not None:
                evidence.setdefault(element, []).append(r.evidence_for(element))
    assessment = assess(claim.theory, evidence) if documents else report.assessment
    checks = []
    for s in assessment.elements:
        checks.append(Check(f"Evidence on {s.element.key.replace('_', ' ')} (§ {s.element.citation})",
                            s.status == "established", s.detail))
    for d in documents:
        text = Path(d).read_text(encoding="utf-8", errors="replace")
        open_items = PLACEHOLDER.findall(text) + WRITER.findall(text)
        checks.append(Check(f"No unfilled [DOCTOR: ...] or [WRITER: ...] items in {Path(d).name}", not open_items,
                            f"{len(open_items)} open item(s)" if open_items else ""))
    for r in results:
        if r.doc_type and r.doc_type.key == "lay_statement":
            text = Path(next(d for d in documents if Path(d).name == r.file)).read_text(encoding="utf-8")
            certified = not any(f.check.key == "certification" and f.status != "ok"
                                for f in statement_review(text).findings)
            checks.append(Check(f"{r.file} is certified (§ 3.200(b))", certified,
                                "" if certified else "Add the certification, then sign and date it."))
        if r.doc_type and r.doc_type.key == "nexus_opinion" and r.evidence:
            gaps = [n for n in r.notes if n.startswith("Nexus review gaps:") and not n.endswith("none.")]
            checks.append(Check(f"{r.file} passes the nexus review", not gaps, gaps[0] if gaps else ""))
    if claim.decision:
        best = next((o for o in report.options if o.available), None)
        checks.append(Check("A review option is still open", best is not None,
                            best.deadline if best else "All review deadlines have passed; see the CUE screen."))
    forms = [FORMS["claim"] if not claim.decision else ("Review form", "See the review option in the claim report")]
    if records_release:
        forms.append(FORMS["records_release"])
    if claim.theory == "ptsd":
        forms.append(FORMS["ptsd_stressor"])
    if tdiu:
        forms.append(FORMS["tdiu"])
    if aid_and_attendance:
        forms.append(FORMS["aid_and_attendance"])
    notes = ["Form numbers and versions change; confirm each on va.gov before filing.",
             "If evidence is not ready, file an Intent to File (VA Form 21-0966) first to hold the effective date "
             "(§ 3.155(b))."]
    return Package(claim, results, checks, forms, notes, assessment, report)


def write(pkg: Package, out_dir: str | Path) -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    name = pkg.claim.intake.get("veteran_name", "Veteran")
    issue = pkg.claim.intake.get("condition", "")
    index = ["# Evidence index", "", "| # | Document | Type | Supports | Weight |", "| --- | --- | --- | --- | --- |"]
    for n, r in enumerate(pkg.documents, 1):
        index.append(f"| {n} | {r.file} | {r.doc_type.label if r.doc_type else 'Unknown'} | "
                     f"{', '.join(r.elements) or '-'} | {r.weight if r.weight is not None else '-'} |")
    cover = ["COVER MEMORANDUM", "", f"To: {EVIDENCE_INTAKE}", f"Veteran: {name}",
             "VA file number: [WRITER: write by hand]", f"Re: {issue}", "",
             "Enclosed are the following documents in support of the claim, listed in the attached evidence index:"]
    cover += [f"{n}. {r.file} ({r.doc_type.label if r.doc_type else 'document'})" for n, r in enumerate(pkg.documents, 1)]
    checklist = ["# Pre-submission check", "", f"**{'Ready to file' if pkg.ready else 'Not ready yet'}.**", ""]
    checklist += [f"- [{'x' if c.passed else ' '}] {c.item}" + (f": {c.detail}" if c.detail and not c.passed else "")
                  for c in pkg.checks]
    checklist += ["", "## Forms", ""] + [f"- {f}: {why}" for f, why in pkg.forms]
    checklist += ["", "## Notes", ""] + [f"- {n}" for n in pkg.notes]
    paths = []
    for fname, lines in (("evidence_index.md", index), ("cover_memo.txt", cover), ("pre_submission_check.md", checklist)):
        p = out / fname
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        paths.append(p)
    return paths

