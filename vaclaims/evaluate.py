"""Accuracy evaluation: run the readers on documents whose correct results a person has recorded, and report how often
they agree. Real cases must be de-identified (`vaclaims deid`) and kept in `private/eval/`; the cases in
`examples/eval/` are fictional and only show the format.

Case file (JSON): {"document": "path relative to the case file", "kind": "decision_letter" | "intake" | "exam",
                   "theory": "...", "section": "...", "expected": {...}}
"""

import json
from dataclasses import dataclass
from pathlib import Path

from .decision_letter import read
from .exam_review import review_exam
from .intake import intake


@dataclass
class Result:
    case: str
    kind: str
    checks: list[tuple[str, bool, str]]

    @property
    def passed(self) -> bool:
        return all(ok for _, ok, _ in self.checks)


def _check(name: str, expected, actual) -> tuple[str, bool, str]:
    ok = expected == actual
    return name, ok, "" if ok else f"expected {expected!r}, got {actual!r}"


def run_case(path: Path) -> Result:
    case = json.loads(path.read_text(encoding="utf-8"))
    doc = path.parent / case["document"]
    exp, kind, checks = case["expected"], case["kind"], []
    if kind == "decision_letter":
        r = read(doc.read_text(encoding="utf-8"))
        if "decision_date" in exp:
            checks.append(_check("decision date", exp["decision_date"], r.decision_date))
        if "outcomes" in exp:
            checks.append(_check("issue outcomes", exp["outcomes"], [i.outcome for i in r.issues]))
        if "favorable_findings" in exp:
            checks.append(_check("favorable findings found", exp["favorable_findings"], len(r.favorable_findings)))
        if "problems" in exp:
            checks.append(_check("problems", sorted(exp["problems"]), sorted(r.problems)))
    elif kind == "intake":
        r = intake(doc, case.get("theory", "direct"))
        checks.append(_check("document type", exp["type"], r.doc_type.key if r.doc_type else None))
        if "elements" in exp:
            checks.append(_check("elements", sorted(exp["elements"]), sorted(r.elements)))
    elif kind == "exam":
        defects = review_exam(doc.read_text(encoding="utf-8"), case.get("theory", "direct"), case.get("section"))
        checks.append(_check("defects", sorted(exp["defects"]), sorted(d.key for d in defects)))
    else:
        raise ValueError(f"Unknown case kind {kind!r}")
    return Result(path.name, kind, checks)


def run(folder: str | Path) -> list[Result]:
    return [run_case(p) for p in sorted(Path(folder).glob("*.json"))]


def report(results: list[Result]) -> str:
    lines = ["# Accuracy evaluation", ""]
    by_kind: dict[str, list[Result]] = {}
    for r in results:
        by_kind.setdefault(r.kind, []).append(r)
    for kind, rs in by_kind.items():
        checks = [c for r in rs for c in r.checks]
        lines.append(f"- {kind}: {sum(r.passed for r in rs)} of {len(rs)} cases fully correct; "
                     f"{sum(ok for _, ok, _ in checks)} of {len(checks)} checks")
    misses = [(r.case, name, why) for r in results for name, ok, why in r.checks if not ok]
    if misses:
        lines += ["", "## Misses", ""] + [f"- {case}: {name}: {why}" for case, name, why in misses]
    lines += ["", f"{len(results)} cases. Fictional samples only show the format; accuracy on real VA documents needs "
                  "real de-identified cases in private/eval/."]
    return "\n".join(lines) + "\n"
