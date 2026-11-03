"""Rebuttal memo answering a VA denial or negative exam opinion, point by point, formatted for the chosen review
option. Built from the decision-letter reader and the exam review; every point carries its authority and evidence.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from .decision_letter import read
from .exam_review import Defect, review_exam
from .statements import CERTIFICATION, EVIDENCE_INTAKE

LANES = {
    "supplemental": "Attachment to a Supplemental Claim (VA Form 20-0995), submitted with new and relevant evidence "
                    "(38 C.F.R. § 3.2501)",
    "higher_level_review": "Talking points for a Higher-Level Review informal conference (VA Form 20-0996; "
                           "38 C.F.R. § 3.2601(h))",
    "board": "Statement for a Board appeal (VA Form 10182; 38 C.F.R. § 20.202)",
}
REASONABLE_DOUBT = ("\"Mere suspicion or doubt as to the truth of any statements submitted, as distinguished from "
                    "impeachment or contradiction by evidence or known facts, is not justifiable basis for denying the "
                    "application of the reasonable doubt doctrine.\" 38 C.F.R. § 3.102.")


@dataclass
class Point:
    va_said: str
    why_wrong: str
    authority: list[str]
    evidence: list[str] = field(default_factory=list)


@dataclass
class RebuttalInput:
    veteran_name: str
    claimed_issue: str
    lane: str
    theory: str = "direct"
    section: str | None = None
    decision_letter: str | None = None
    exam_report: str | None = None
    overlooked: list[dict] = field(default_factory=list)  # {"document", "page", "shows", optional "va_said"}
    records_not_obtained: list[str] = field(default_factory=list)
    persistent_symptoms: bool = False
    in_service_surgery: bool = False
    enclosures: list[dict] = field(default_factory=list)  # {"name", "shows", "new": bool}
    base_dir: Path = Path(".")

    def __post_init__(self):
        if self.lane not in LANES:
            raise ValueError(f"lane must be one of {list(LANES)}")

    @classmethod
    def from_json(cls, path: str | Path) -> "RebuttalInput":
        path = Path(path)
        return cls(base_dir=path.parent, **json.loads(path.read_text(encoding="utf-8")))


def _defect_point(d: Defect) -> Point:
    return Point(f"The VA examination: {d.problem[0].lower()}{d.problem[1:]}", f"{d.why} {d.fix}", list(d.authority))


def build(inp: RebuttalInput) -> tuple[list[str], list[Point], list[str]]:
    """Favorable findings, rebuttal points, and warnings."""
    findings, points, warnings = [], [], []
    letter = read((inp.base_dir / inp.decision_letter).read_text(encoding="utf-8")) if inp.decision_letter else None
    if letter:
        findings = letter.favorable_findings
    for item in inp.overlooked:
        points.append(Point(
            item.get("va_said", "The decision does not address this evidence."),
            f"The record already contains {item['document']}, page {item['page']}, which shows {item['shows']}. "
            "This evidence was before VA and was not addressed.",
            ["38 C.F.R. § 3.2601(f)", "38 C.F.R. § 3.2601(i)", "38 C.F.R. § 3.303(a)"],
            [f"{item['document']}, page {item['page']}"]))
    for record in inp.records_not_obtained:
        points.append(Point(
            f"VA decided the claim without {record}.",
            "VA must make efforts to obtain relevant records held by a federal agency, including service records; "
            "deciding without them is a duty-to-assist error that a Higher-Level Review returns for correction.",
            ["38 C.F.R. § 3.159(c)(2)", "38 C.F.R. § 3.2601(g)"]))
    if letter and "missing_evidence" in letter.problems:
        if inp.persistent_symptoms and findings and not inp.exam_report:
            points.append(Point(
                "The claim was denied for lack of evidence without a VA medical examination or opinion.",
                "The record contains a conceded in-service event or service-connected disability and persistent or "
                "recurrent symptoms, and indicates they may be associated; that triggers VA's duty to provide an "
                "examination or opinion.",
                ["38 C.F.R. § 3.159(c)(4)(i)"]))
        if inp.in_service_surgery:
            points.append(Point(
                "The decision found no current diagnosed disability.",
                "In-service surgery leaves residuals that are themselves current disabilities, including surgical scars "
                "rated under the skin schedule, and any limitation of function that followed.",
                ["38 C.F.R. § 4.118 (DCs 7800-7805)", "38 C.F.R. § 3.303(a)"]))
    if inp.exam_report:
        text = (inp.base_dir / inp.exam_report).read_text(encoding="utf-8")
        points += [_defect_point(d) for d in review_exam(text, inp.theory, inp.section)]
    new = [e for e in inp.enclosures if e.get("new")]
    if inp.lane == "higher_level_review" and new:
        warnings.append("A Higher-Level Review cannot consider new evidence (38 C.F.R. § 3.2601(f)); the new items are "
                        "left out of the talking points. Submit them with a Supplemental Claim instead.")
    if inp.lane == "supplemental" and not new:
        warnings.append("A Supplemental Claim needs new and relevant evidence (38 C.F.R. § 3.2501); none is marked new.")
    if not points:
        warnings.append("No specific errors were identified; add overlooked documents, the exam report, or the "
                        "decision letter.")
    return findings, points, warnings


def memo(inp: RebuttalInput) -> str:
    return render(inp, *build(inp))


def render(inp: RebuttalInput, findings: list[str], points: list[Point], warnings: list[str]) -> str:
    """The memo from a given set of findings and points, e.g. only the points a user confirmed."""
    hlr = inp.lane == "higher_level_review"
    lines = [f"REBUTTAL: {inp.claimed_issue.upper()}", "",
             f"Format: {LANES[inp.lane]}", f"To: {EVIDENCE_INTAKE}", f"Veteran: {inp.veteran_name}",
             "VA file number: [WRITER: write the VA file or claim number by hand on every page]",
             "Date: [WRITER: date]", f"Re: {inp.claimed_issue}", ""]
    if findings:
        lines += ["Favorable findings that bind VA",
                  "These findings are binding on later adjudicators unless clear and unmistakable error is shown "
                  "(38 C.F.R. § 3.104(c)). An element already conceded does not need to be proven again, and any "
                  "medical opinion may treat it as established:"]
        lines += [f"- {f}" for f in findings]
        lines.append("")
    lines.append("Errors in the decision" if not hlr else "Points for the informal conference")
    for n, p in enumerate(points, 1):
        lines += ["", f"{n}. What VA said: {p.va_said}", f"   Why it is wrong: {p.why_wrong}",
                  f"   Authority: {'; '.join(p.authority)}"]
        if p.evidence:
            lines.append(f"   Evidence: {'; '.join(p.evidence)}")
    lines += ["", "Benefit of the doubt",
              "When the evidence is in approximate balance, the doubt is resolved in the veteran's favor. "
              + REASONABLE_DOUBT, "", "Relief requested",
              f"Grant service connection for {inp.claimed_issue}, or, at minimum, correct the errors above and obtain "
              "an adequate examination and opinion before deciding the claim again."]
    shown = [e for e in inp.enclosures if not (hlr and e.get("new"))]
    if shown:
        lines += ["", "Enclosed evidence" if not hlr else "Evidence already in the record"]
        lines += [f"- {e['name']}: {e['shows']}" for e in shown]
    lines += ["", "Certification", CERTIFICATION, "",
              "Signature: ______________________________    Date: ______________",
              "Printed name: [WRITER: name of the veteran or representative]"]
    if warnings:
        lines += ["", "[WRITER: before submitting, resolve these notes and delete this section:]"]
        lines += [f"[WRITER: {w}]" for w in warnings]
    return "\n".join(lines) + "\n"
