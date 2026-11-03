"""Claim strength meters (docs/ARCHITECTURE.md, section 2): three headline meters over element meters for the claim's
theory and shared meters for weight and credibility, rating, effective date, review option, and file readiness.
Levels are heuristics from the evidence rubric, not a prediction of VA's decision; there is no percentage of winning.
"""

import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from .inventory import ELEMENT_SOURCES, SOURCES
from .package import build as build_package

LEVELS = ["missing", "weak", "adequate", "strong"]


@dataclass
class Meter:
    key: str
    label: str
    level: str
    detail: str
    authority: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    next_step: str = ""


@dataclass
class Strength:
    claim_type: str
    headline: dict
    meters: list[Meter]
    notes: list[str]


def _weakest(levels: list[str]) -> str:
    return min(levels, key=LEVELS.index) if levels else "missing"


def _element_level(status: str, detail: str) -> str:
    if status == "no evidence":
        return "missing"
    if status != "established":
        return "weak"
    return "adequate" if "approximate balance" in detail else "strong"


def measure(claim_path: str | Path, documents: list[str | Path], today: date | None = None) -> Strength:
    today = today or date.today()
    pkg = build_package(claim_path, documents)
    claim, assessment = pkg.claim, pkg.assessment
    meters: list[Meter] = []
    for s in assessment.elements:
        level = _element_level(s.status, s.detail)
        docs = [r.file for r in pkg.documents if s.element.key in r.elements]
        source = ELEMENT_SOURCES.get(s.element.key, ("private_records",))[0]
        nxt = "" if level == "strong" else f"{SOURCES[source][0]}: {SOURCES[source][1]}"
        meters.append(Meter(f"element:{s.element.key}", s.element.requirement, level, s.detail,
                            [f"38 C.F.R. § {s.element.citation}"], docs, nxt))
    elements = [m for m in meters if m.key.startswith("element:")]

    issues = [n for r in pkg.documents for n in r.notes if n.startswith(("Exam defects:", "Nexus review gaps:"))
              and not n.endswith(("none found by the text scan.", "none."))]
    outweighed = any("persuasively outweighs" in m.detail for m in elements)
    w_level = "weak" if outweighed else ("adequate" if issues else "strong")
    meters.append(Meter("weight", "Weight and credibility", w_level,
                        "; ".join(issues) or "No defects found in the opinions and exams reviewed.",
                        ["38 C.F.R. § 3.102", "38 C.F.R. § 3.159(a)", "38 C.F.R. § 4.2"], [],
                        "Rebut the weak or opposing evidence (`vaclaims rebuttal-session`)." if w_level != "strong" else ""))

    report = pkg.report
    if claim.diagnostic_code and report.outlook:
        tiers = ", ".join(f"{r}%" for r, _ in report.outlook)
        r_detail = f"DC {claim.diagnostic_code} tiers: {tiers}; current combined rating {report.current_combined}%."
        measures = "; ".join(report.prep.measures) if report.prep else ""
        meters.append(Meter("rating", "Rating level", "adequate" if measures else "missing", r_detail,
                            ["38 C.F.R. § 4.7", "38 C.F.R. § 4.10"], [],
                            f"Make sure the exam or records document: {measures}. Keep a symptom diary "
                            "(`vaclaims diary`)." if measures else "Add the diagnostic code to the claim file."))

    if claim.decision:
        notice = date.fromisoformat(claim.decision["notice_date"])
        try:
            anniversary = notice.replace(year=notice.year + 1)
        except ValueError:
            anniversary = notice.replace(year=notice.year + 1, day=28)
        protected = today <= anniversary
        meters.append(Meter("effective_date", "Effective date", "strong" if protected else "weak",
                            f"Original effective date protected until {anniversary:%B} {anniversary.day}, "
                            f"{anniversary.year}." if protected else "More than a year since the decision; a new "
                            "filing generally sets a later effective date.", ["38 C.F.R. § 3.2500(h)"], [],
                            "File within the year to keep the original date." if protected else
                            "Screen the decision for clear and unmistakable error (`vaclaims cue`)."))
        best = next((o for o in report.options if o.available), None)
        meters.append(Meter("review_option", "Review-option eligibility", "strong" if best else "weak",
                            f"Best fit: {best.name} ({best.form}). {best.deadline}" if best else
                            "No review option is open.", [f"38 C.F.R. § {best.citation}"] if best else [], [],
                            "" if best else "Screen for clear and unmistakable error (`vaclaims cue`)."))

    file_checks = [c for c in pkg.checks if not c.item.startswith("Evidence on")]
    failing = [c for c in file_checks if not c.passed]
    f_level = "strong" if not failing else ("adequate" if len(failing) <= len(file_checks) // 2 else "weak")
    meters.append(Meter("readiness", "File readiness", f_level,
                        f"{len(file_checks) - len(failing)} of {len(file_checks)} file checks pass.",
                        ["38 C.F.R. § 3.200(b)"], [], "; ".join(c.item for c in failing)))

    granted = _weakest([m.level for m in elements])
    if w_level == "weak" and granted != "missing":
        granted = "weak"
    worth = {m.key: m.level for m in meters if m.key in ("rating", "effective_date")}
    ready = _weakest([m.level for m in meters if m.key in ("review_option", "readiness")])
    notes = ["Levels are heuristics from the evidence rubric, not a prediction of VA's decision.",
             "The overall reading is the weakest element: one missing element defeats service connection."]
    return Strength(claim.theory, {"granted": granted, "worth": worth, "ready": ready}, meters, notes)


def markdown(s: Strength) -> str:
    worth = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in s.headline["worth"].items()) or "not measured"
    lines = [f"# Claim strength ({s.claim_type.replace('_', ' ')})", "",
             f"- **Will it be granted?** {s.headline['granted']}",
             f"- **What is it worth?** {worth}",
             f"- **Is it ready to file?** {s.headline['ready']}", "", "| Meter | Level | Detail | Next step |",
             "| --- | --- | --- | --- |"]
    for m in s.meters:
        lines.append(f"| {m.label} ({'; '.join(m.authority)}) | {m.level} | {m.detail} | {m.next_step or '-'} |")
    lines += [""] + [f"_{n}_" for n in s.notes]
    return "\n".join(lines) + "\n"


def to_json(s: Strength) -> str:
    return json.dumps(asdict(s), indent=1, ensure_ascii=False) + "\n"
