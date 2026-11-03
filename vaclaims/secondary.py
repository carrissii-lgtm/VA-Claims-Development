"""Secondary and separately rated conditions for a service-connected disability, from the regulation only: the
conditions § 3.310(c) and (d) presume to follow an amputation or a TBI, and the rating schedule's own directions to
rate associated conditions separately. It does not guess medical links; any other secondary condition needs a medical
opinion under § 3.310(a) (caused) or § 3.310(b) (aggravated).
"""

import re
from dataclasses import dataclass, field

from .cfr import CFR, default_cfr
from .schedule import load

LOWER_EXTREMITY_AMPUTATION = range(5160, 5168)  # 38 C.F.R. § 4.71a, amputations of the thigh and leg
TBI = "8045"


@dataclass
class Lead:
    condition: str
    citation: str
    basis: str


@dataclass
class SecondaryReport:
    code: str
    title: str
    presumed: list[Lead] = field(default_factory=list)
    rate_separately: list[Lead] = field(default_factory=list)


def _section_notes(cfr: CFR, section: str, formula: str) -> list[str]:
    s = cfr.get(section)
    rows = s.table_rows if isinstance(s.table_rows, list) else []
    text = "\n".join([s.text, *rows])
    start = text.find(formula)
    if start < 0:
        return []
    end = text.find("Formula", start + len(formula))
    scope = text[start: end if end > 0 else len(text)]
    return re.findall(r"Note[^\n]{0,400}?separately[^\n]*", scope)


def find(code: str, cfr: CFR | None = None) -> SecondaryReport:
    cfr = cfr or default_cfr()
    dc = load()[str(code)]
    report = SecondaryReport(dc.code, dc.title)
    if int(dc.code) in LOWER_EXTREMITY_AMPUTATION:
        report.presumed.append(Lead("Ischemic heart disease or other cardiovascular disease, if the amputation meets "
                                    "§ 3.310(c) (one leg at or above the knee, or both legs at or above the ankles)",
                                    "3.310(c)",
                                    cfr.quote("3.310(c)")))
    if dc.code == TBI:
        for item in ("i", "ii", "iii", "iv", "v"):
            text = cfr.quote(f"3.310(d)(1)({item})")
            report.presumed.append(Lead(text.split(")", 1)[1].strip().rstrip(";. or"), f"3.310(d)(1)({item})", text))
    seen = set()
    for note in dc.notes + dc.instructions:
        if "separate" in note.lower() and note not in seen:
            seen.add(note)
            report.rate_separately.append(Lead("As the note directs", dc.section, note))
    for formula in dc.formulas:
        for note in _section_notes(cfr, dc.section, formula):
            if note not in seen:
                seen.add(note)
                report.rate_separately.append(Lead("Rating formula note", dc.section, note))
    return report


def markdown(r: SecondaryReport) -> str:
    lines = [f"# Secondary and separately rated conditions: DC {r.code} ({r.title})", ""]
    if r.presumed:
        lines += ["## Presumed to result from it (no medical opinion on the link needed)", ""]
        lines += [f"- **{p.condition}** (§ {p.citation})" + ("" if p.condition in p.basis else f": {p.basis}")
                  for p in r.presumed] + [""]
    if r.rate_separately:
        lines += ["## The rating schedule says to rate these separately", ""]
        lines += [f"- {p.condition} (§ {p.citation}): {p.basis}" for p in r.rate_separately] + [""]
    if not r.presumed and not r.rate_separately:
        lines += ["The regulation names no presumed secondary conditions or separate ratings for this code.", ""]
    lines += ["## Any other secondary condition", "",
              "A condition caused by this disability (§ 3.310(a)) or made worse by it (§ 3.310(b)) can be service "
              "connected with a medical opinion on the link. Use `python -m vaclaims nexus checklist secondary` and "
              "`python -m vaclaims theory secondary`. Medical sources, not this list, identify which conditions are "
              "linked."]
    return "\n".join(lines) + "\n"
