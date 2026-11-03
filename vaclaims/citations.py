"""Every Title 38 paragraph and court case the toolkit cites, where each is used, and whether it resolves in the
regulation data (regulations) or has been verified (cases, from CASE_LAW.md).
"""

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .cfr import CFR, default_cfr, parse_citation, section_sort_key

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "vaclaims"
CASE_LAW = ROOT / "CASE_LAW.md"

# "§ 3.310(b)", "§§ 4.40, 4.45", "38 C.F.R. § 3.159(a)(2)", and quoted citation arguments such as "3.310(a)".
_SECTION_CITE = re.compile(r"§§?\s*((?:\d{1,2}\.\d{1,4}[a-z]?(?:\([a-zA-Z0-9]+\))*(?:\s*(?:,|and|or|-|–)\s*)?)+)")
_ONE = re.compile(r"\d{1,2}\.\d{1,4}[a-z]?(?:\([a-zA-Z0-9]+\))*")
_QUOTED = re.compile(r"[\"'](\d{1,2}\.\d{1,4}[a-z]?(?:\([a-zA-Z0-9]+\))*)[\"']")


@dataclass
class Citation:
    kind: str  # "regulation" or "case"
    cite: str
    modules: list[str] = field(default_factory=list)
    status: str = ""
    heading: str = ""
    holding: str = ""
    text: str = ""


def _regulations(cfr: CFR) -> dict[str, Citation]:
    found: dict[str, Citation] = {}
    for path in sorted(PACKAGE.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        explicit = {m for group in _SECTION_CITE.findall(source) for m in _ONE.findall(group)}
        quoted = set(_QUOTED.findall(source))
        for cite in explicit | quoted:
            resolves = cfr.exists(cite)
            if cite not in explicit and not resolves:
                continue  # a quoted number that is not a citation, such as Decimal("1.1")
            entry = found.setdefault(cite, Citation("regulation", cite, status="resolves" if resolves else "NOT FOUND"))
            if path.stem not in entry.modules:
                entry.modules.append(path.stem)
            if resolves and not entry.heading:
                entry.heading = cfr.get(cite).heading
    return found


def _cases() -> list[Citation]:
    out = []
    sources = {p.stem: p.read_text(encoding="utf-8") for p in PACKAGE.glob("*.py")}
    for line in CASE_LAW.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5 or " v. " not in cells[0]:
            continue
        name, cite, holding, _, status = cells
        modules = sorted(stem for stem, src in sources.items() if name in src)
        verified = status.lower().startswith("verified")
        out.append(Citation("case", f"{name}, {cite}", modules, "verified" if verified else "not verified",
                            holding=holding))
    return out


def collect(include_text: bool = False, cfr: CFR | None = None) -> list[Citation]:
    cfr = cfr or default_cfr()
    regs = _regulations(cfr)
    if include_text:
        for c in regs.values():
            if c.status == "resolves":
                c.text = cfr.quote(c.cite)
    ordered = sorted(regs.values(), key=lambda c: (section_sort_key(parse_citation(c.cite)[0]), c.cite))
    return ordered + _cases()


def markdown(items: list[Citation]) -> str:
    regs = [c for c in items if c.kind == "regulation"]
    cases = [c for c in items if c.kind == "case"]
    lines = ["# Citations used by the toolkit", "",
             f"{len(regs)} Title 38 paragraphs ({sum(c.status == 'resolves' for c in regs)} resolve in the regulation "
             f"data) and {len(cases)} court cases ({sum(c.status == 'verified' for c in cases)} verified; see "
             "CASE_LAW.md).", "", "## Regulations (38 C.F.R.)", "", "| Citation | Heading | Used in | Status |",
             "| --- | --- | --- | --- |"]
    lines += [f"| § {c.cite} | {c.heading} | {', '.join(c.modules)} | {c.status} |" for c in regs]
    if any(c.text for c in regs):
        lines += ["", "## Regulation text", ""]
        for c in regs:
            if c.text:
                lines += [f"### 38 C.F.R. § {c.cite}", "", c.text, ""]
    lines += ["", "## Court cases", "", "| Case | Holding relied on | Used in | Status |", "| --- | --- | --- | --- |"]
    lines += [f"| {c.cite} | {c.holding} | {', '.join(c.modules)} | {c.status} |" for c in cases]
    return "\n".join(lines) + "\n"


def to_json(items: list[Citation]) -> str:
    return json.dumps({"citations": [asdict(c) for c in items]}, indent=1, ensure_ascii=False) + "\n"
