"""Diagnostic codes and rating criteria parsed from the 38 C.F.R. Part 4 Schedule for Rating Disabilities."""

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .cfr import CFR, DATA_DIR, clean, default_cfr

DERIVED = DATA_DIR / "derived" / "diagnostic_codes.json"

_TABLE_RE = re.compile(r'(?:<P class="gpotbl_title">(?P<title>[^<]*)</P>\s*</DIV>\s*<DIV[^>]*>\s*)?<TABLE(?P<table>.*?)</TABLE>', re.S)
_ROW_RE = re.compile(r"<TR>(.*?)</TR>", re.S)
_CELL_RE = re.compile(r"<(TD|TH)([^>]*)/>|<(TD|TH)([^>]*)>(.*?)</\3>", re.S)
_SUP_RE = re.compile(r"<sup>.*?</sup>", re.S)
_INDENT_RE = re.compile(r"padding-left:\s*([\d.]+)em")
_DC_RE = re.compile(r"^(\d{4})\b\s*(.*)$")
_RANGE_RE = re.compile(r"diagnostic codes?\s+(\d{4})\s+(?:to|through)\s+(\d{4})", re.I)
_LIST_DC_RE = re.compile(r"^(\d{4})\s+(.+)$")

# Formulas in § 4.130 sit in their own tables, titled by the paragraph before each table.
SECTION_FORMULAS = {
    "4.130": [
        (range(9201, 9441), "General Rating Formula for Mental Disorders"),
        (range(9520, 9522), "Rating Formula for Eating Disorders"),
    ],
}
# Default formulas the regulation states for a whole section ("Unless otherwise directed, use this general rating formula...").
SECTION_DEFAULT_FORMULA = {
    "4.104": ("GENERAL RATING FORMULA FOR DISEASES OF THE HEART", range(7000, 7021)),
    "4.79": ("General Rating Formula for Diseases of the Eye", range(6000, 6092)),
}
# Where the default comes from the table layout rather than an explicit statement, say so.
DEFAULT_NOTES = {"4.79": "Inferred: no rule is stated for this code; the General Rating Formula for Diseases of the Eye "
                         "heads the eye table and applies to codes that give no other direction. Confirm before relying "
                         "on it."}
# Formulas that state no code range in their own text.
FORMULA_CODES = {"Formula for Rating Intervertebral Disc Syndrome Based on Incapacitating Episodes": range(5243, 5244)}
# Provisions whose rating tables eCFR publishes only as images.
IMAGE_ONLY = {
    "4.85": "Hearing impairment Tables VI, VIa and VII (DC 6100) are published only as images; ratings cannot be read from the text.",
}


@dataclass
class Criterion:
    text: str
    ratings: dict[str, int]
    indent: int = 0
    context: list[str] = field(default_factory=list)

    @property
    def rating(self) -> int:
        return max(self.ratings.values())


@dataclass
class DiagnosticCode:
    code: str
    title: str
    section: str
    table: str
    group: str = ""
    criteria: list[Criterion] = field(default_factory=list)
    formulas: list[str] = field(default_factory=list)
    instructions: list[str] = field(default_factory=list)
    refers_to: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    needs_review: bool = False

    @property
    def citation(self) -> str:
        return f"38 C.F.R. § {self.section}, DC {self.code}"

    @property
    def full_title(self) -> str:
        """Prefix the group heading only where the title is a fragment of it, e.g. "Sciatic nerve, paralysis of"."""
        fragment = self.title.startswith(("Paralysis", "Neuritis", "Neuralgia", "Malignant", "Benign")) or self.title.endswith(" of")
        return f"{self.group}, {self.title[0].lower()}{self.title[1:]}" if self.group and fragment else self.title

    @property
    def possible_ratings(self) -> list[int]:
        return sorted({r for c in self.criteria for r in c.ratings.values()}, reverse=True)


def _cells(row: str) -> list[tuple[str, str, bool]]:
    out = []
    for m in _CELL_RE.finditer(row):
        tag, attrs = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        out.append((clean(_SUP_RE.sub("", m.group(5) or "")), attrs, tag == "TH"))
    return out


def _rating(cell: str) -> int | None:
    cell = cell.strip()
    return int(cell) if cell.isdigit() and int(cell) <= 100 else None


def _columns(header_rows: list[list[tuple[str, str, bool]]]) -> list[str]:
    leaves = [c for c, _, _ in header_rows[-1]]
    if len(header_rows) == 1:
        leaves = leaves[1:]
    return [c for c in leaves if c and c.lower() != "rating"]


def _ratings(columns: list[str], values: list[int | None]) -> dict[str, int]:
    found = [v for v in values if v is not None]
    if len(found) == 2 and len(columns) == 2:
        return dict(zip(columns, found))
    return {"Rating": found[-1]} if found else {}


@dataclass
class _Formula:
    name: str
    codes: set[str] = field(default_factory=set)
    criteria: list[Criterion] = field(default_factory=list)
    preceding: set[str] = field(default_factory=set)


_CODE_LIST_RE = re.compile(r"(?:DC'?s?|diagnostic codes?|codes?)\s+((?:\d{4}(?:\s*(?:-|–|through|to)\s*\d{4})?(?:,?\s*(?:and\s+)?)?)+)", re.I)
_INSTRUCTION_ANYWHERE_RE = re.compile(r"\b(?:evaluate|rate|rated)\b", re.I)
_LEADING_INSTRUCTION_RE = re.compile(r"\b(?:Evaluate|Rate|Rated)\b")
_INLINE_RATING_RE = re.compile(r"^(.*?)\s*[—–]\s*(\d{1,3})$")
_TITLE_INSTRUCTION_RE = re.compile(r"^(.*?)[:.]\s+((?:Evaluate|Rate|Rated|Assign)\b.*)$", re.S)
_FORMULA_HEAD_RE = re.compile(r"^(?:General\s+)?(?:Rating\s+)?Formula\b", re.I)
_INSTRUCTION_RE = re.compile(r"^(?:Evaluate|Rate|Rated|Assign|Separately evaluate|Alternatively)\b", re.I)


def codes_in_ranges(text: str) -> set[str]:
    """Only the codes inside explicit spans like "5013 through 5024", not lists of alternatives like "5256, 5257"."""
    out: set[str] = set()
    for m in _CODE_LIST_RE.finditer(text):
        for a, b in re.findall(r"(\d{4})\s*(?:-|–|through|to)\s*(\d{4})", m.group(1)):
            out.update(str(c) for c in range(int(a), int(b) + 1))
    return out


def codes_in(text: str) -> set[str]:
    """Diagnostic codes named in text such as "DCs 7806, 7809, 7813-7816" or "diagnostic codes 5013 through 5024"."""
    out: set[str] = set()
    for m in _CODE_LIST_RE.finditer(text):
        for a, b in re.findall(r"(\d{4})(?:\s*(?:-|–|through|to)\s*(\d{4}))?", m.group(1)):
            out.update(str(c) for c in range(int(a), int(b or a) + 1))
    return out


def parse_section(section) -> tuple[list[DiagnosticCode], list[_Formula]]:
    codes: list[DiagnosticCode] = []
    formulas: list[_Formula] = []
    range_notes: list[str] = []
    range_instructions: list[str] = []
    for block in _TABLE_RE.finditer(section.raw):
        table_title = clean(block.group("title") or "")
        rows = [_cells(r) for r in _ROW_RE.findall(block.group("table"))]
        header_rows = []
        while rows and rows[0] and all(th for _, _, th in rows[0]):
            header_rows.append(rows.pop(0))
        if not header_rows or "rating" not in " ".join(c.lower() for c, _, _ in header_rows[0]):
            continue
        columns = _columns(header_rows)
        rows = [r for r in rows if r]
        current: DiagnosticCode | _Formula | None = None
        run_formula: str | None = None
        previous_was_dc = False
        group = ""
        stack: list[tuple[int, str]] = []
        for i, row in enumerate(rows):
            text, attrs, _ = row[0]
            indent_m = _INDENT_RE.search(attrs)
            indent = int(float(indent_m.group(1))) if indent_m else 0
            values = [_rating(c) for c, _, _ in row[1:]]
            has_value = any(v is not None for v in values)
            inline = _INLINE_RATING_RE.match(text) if not has_value else None
            if inline and _rating(inline.group(2)) is not None:
                text, values, has_value = inline.group(1).strip(), [_rating(inline.group(2))], True
            next_is_dc = i + 1 < len(rows) and bool(_DC_RE.match(rows[i + 1][0][0]))
            dc = _DC_RE.match(text)
            if dc and not indent:
                # Codes listed directly beneath a formula, with nothing of their own, are rated under it (e.g. eye DCs 6000-6009).
                if isinstance(current, _Formula):
                    run_formula = current.name
                elif not previous_was_dc:
                    run_formula = None
                title, instruction = dc.group(2).rstrip(":").strip(), ""
                embedded = _TITLE_INSTRUCTION_RE.match(title)
                if embedded:
                    title, instruction = embedded.group(1).strip(), embedded.group(2).strip()
                current = DiagnosticCode(dc.group(1), title, section.number, table_title, group)
                if instruction:
                    current.instructions.append(instruction)
                codes.append(current)
                stack = []
                if has_value:
                    current.criteria.append(Criterion(current.title, _ratings(columns, values)))
                    run_formula = None
                elif run_formula:
                    current.formulas.append(run_formula)
                previous_was_dc = True
                continue
            previous_was_dc = False
            first_criterion = None
            if _FORMULA_HEAD_RE.match(text) and has_value and ":" in text:
                text, first_criterion = (part.strip() for part in text.split(":", 1))
                has_value = False
            if _FORMULA_HEAD_RE.match(text) and not has_value and len(text) < 200:
                preceding = []
                for prior in reversed(codes):
                    if prior.table != table_title or prior.criteria or prior.instructions or prior.formulas:
                        break
                    preceding.append(prior.code)
                current = _Formula(text.rstrip(":"), codes_in(text) or set(), preceding=set(preceding))
                if first_criterion:
                    current.criteria.append(Criterion(first_criterion, _ratings(columns, values)))
                formulas.append(current)
                stack = []
                continue
            if isinstance(current, _Formula) and not current.codes and _RANGE_RE.search(text) and not has_value:
                current.codes = codes_in(text)
                continue
            if text.lower().startswith("note"):
                if isinstance(current, DiagnosticCode) and not text.lower().startswith("note to"):
                    current.notes.append(text)
                    if not current.criteria and _INSTRUCTION_ANYWHERE_RE.search(text):
                        for prior in reversed(codes[:-1]):
                            if prior.table != table_title or prior.criteria or prior.instructions or prior.notes:
                                break
                            prior.notes.append(text)
                if codes_in_ranges(text):
                    range_notes.append(text)
                continue
            if isinstance(current, DiagnosticCode) and not has_value and (
                _INSTRUCTION_RE.match(text) or (not current.criteria and _INSTRUCTION_ANYWHERE_RE.search(text[:160]))
            ):
                current.instructions.append(text)
                if codes_in_ranges(text):
                    range_instructions.append(text)
                if "General Rating Formula" in text:
                    current.formulas.append(_formula_named(text, formulas))
                # A row that only mentions rating further in may also head the criteria under it; keep it as context.
                if not current.criteria and (_INSTRUCTION_RE.match(text) or _LEADING_INSTRUCTION_RE.search(text[:60])):
                    continue
            if not has_value and next_is_dc and _looks_like_heading(text):
                group = text.rstrip(":.")
                current = None
                continue
            if current is None:
                continue
            stack = [(i2, t) for i2, t in stack if i2 < indent]
            if has_value:
                current.criteria.append(Criterion(text, _ratings(columns, values), indent, [t for _, t in stack]))
            elif text:
                stack.append((indent, text.rstrip(":")))
    for f in formulas:
        if not f.codes and f.preceding:
            f.codes = set(f.preceding)
        if f.name in FORMULA_CODES:
            f.codes = {str(c) for c in FORMULA_CODES[f.name]}
    by_code = {c.code: c for c in codes}
    for code in codes:
        # A criterion such as "Rate the vascular conditions under Codes 8007 through 8009" covers its whole range.
        for crit in code.criteria:
            for other in codes_in_ranges(crit.text) - {code.code}:
                target = by_code.get(other)
                if target and not target.criteria and code.code in codes_in_ranges(crit.text):
                    target.criteria = list(code.criteria)
                    target.instructions.append(f"Rated with DC {code.code}: {crit.text}")
    for code in codes:
        for f in formulas:
            if code.code in f.codes and f.name not in code.formulas:
                code.formulas.append(f.name)
        code.formulas = [f for f in dict.fromkeys(code.formulas) if f]
        code.notes.extend(n for n in range_notes if code.code in codes_in_ranges(n) and n not in code.notes)
        code.instructions.extend(t for t in range_instructions if code.code in codes_in_ranges(t) and t not in code.instructions)
        default = SECTION_DEFAULT_FORMULA.get(section.number)
        if default and int(code.code) in default[1] and not code.criteria and not code.instructions and not code.formulas:
            code.formulas.append(next(f.name for f in formulas if f.name.upper().startswith(default[0].upper())))
            if section.number in DEFAULT_NOTES:
                code.notes.append(DEFAULT_NOTES[section.number])
    seen = {c.code for c in codes}
    for codes_range, name in SECTION_FORMULAS.get(section.number, []):
        formulas.append(_Formula(name, {str(c) for c in codes_range}, _formula_table(section, name)))
    for p in section.paragraphs:
        m = _LIST_DC_RE.match(p)
        if m and m.group(1) not in seen and any(m.group(1) in f.codes for f in formulas):
            seen.add(m.group(1))
            codes.append(DiagnosticCode(m.group(1), m.group(2).strip(), section.number, "",
                                        formulas=[f.name for f in formulas if m.group(1) in f.codes]))
    return codes, formulas


def _looks_like_heading(text: str) -> bool:
    """A short label such as "Sciatic nerve" or "DISEASES OF THE NOSE AND THROAT", not an instruction or criterion."""
    body = text.rstrip(":.")
    return (len(body) < 80 and ":" not in body and not body.startswith(("(", "Or ", "Inactive", "Active"))
            and not _INSTRUCTION_RE.match(body))


def referenced_codes(text: str, own_code: str) -> list[str]:
    """Codes a code's instructions or notes point to, leaving out any range the code itself belongs to."""
    own = int(own_code)
    out: set[str] = set()
    for m in _CODE_LIST_RE.finditer(text):
        for a, b in re.findall(r"(\d{4})(?:\s*(?:-|–|through|to)\s*(\d{4}))?", m.group(1)):
            lo, hi = int(a), int(b or a)
            if lo <= own <= hi:
                continue
            out.update(str(c) for c in range(lo, hi + 1))
    return sorted(out)


def _formula_named(text: str, formulas: list[_Formula]) -> str:
    m = re.search(r"(General Rating Formula[^.,;]*)", text)
    wanted = m.group(1).strip().lower() if m else ""
    for f in formulas:
        if f.name.lower().startswith(wanted) or wanted.startswith(f.name.lower()):
            return f.name
    generic = [f.name for f in formulas if f.name.lower().startswith("general rating formula")]
    return generic[-1] if generic else ""


def _formula_table(section, name: str) -> list[Criterion]:
    """Criteria from a § 4.130-style table that follows a paragraph naming the formula."""
    i = section.raw.find(name)
    if i < 0:
        return []
    m = re.search(r"<TABLE.*?</TABLE>", section.raw[i:], re.S)
    out = []
    for row in _ROW_RE.findall(m.group(0) if m else ""):
        cells = _cells(row)
        if len(cells) >= 2 and _rating(cells[-1][0]) is not None:
            out.append(Criterion(cells[0][0], {"Rating": _rating(cells[-1][0])}))
    return out


def build(cfr: CFR | None = None) -> dict[str, DiagnosticCode]:
    cfr = cfr or default_cfr()
    codes: dict[str, DiagnosticCode] = {}
    for section in cfr.part(4):
        parsed, formulas = parse_section(section)
        by_name = {f.name: f for f in formulas}
        for dc in parsed:
            for name in dc.formulas:
                dc.criteria.extend(Criterion(c.text, c.ratings, c.indent, [name, *c.context]) for c in by_name[name].criteria)
            dc.refers_to = [c for c in referenced_codes(" ".join(dc.instructions + dc.notes), dc.code) if c != dc.code]
            if section.number in IMAGE_ONLY:
                dc.notes.append(IMAGE_ONLY[section.number])
            codes.setdefault(dc.code, dc)
    _link_nerve_codes(codes)
    if "6100" not in codes:
        codes["6100"] = DiagnosticCode(
            "6100", "Hearing impairment", "4.85", "Numeric tables VI, VIa, and VII",
            instructions=[cfr.quote("4.85(b)"), cfr.quote("4.85(e)"), cfr.quote("4.85(f)"), "See also § 4.86 (exceptional patterns of hearing impairment)."],
            notes=[IMAGE_ONLY["4.85"] + " The images are in data/govinfo/ECFR-title38-graphics.zip."],
        )
    for dc in codes.values():
        pointers = dc.refers_to or dc.instructions or any(re.search(r"\b(?:Evaluate|Rate|rate|evaluate)\b", n) for n in dc.notes)
        dc.needs_review = not dc.criteria and not pointers and "[Removed]" not in dc.title
    return codes


def _link_nerve_codes(codes: dict[str, DiagnosticCode]) -> None:
    """Neuritis (paralysis code + 100) and neuralgia (+ 200) are rated on the paralysis scale, capped by §§ 4.123–4.124."""
    caps = {
        "Neuritis": "§ 4.123: rate on the scale for the nerve involved, maximum equal to severe incomplete paralysis "
                    "(moderate, or moderately severe for the sciatic nerve, without organic changes).",
        "Neuralgia": "§ 4.124: rate on the scale for the nerve involved, maximum equal to moderate incomplete paralysis "
                     "(tic douloureux may be rated up to complete paralysis).",
    }
    for dc in codes.values():
        kind = next((k for k in caps if dc.title.startswith(k)), None)
        if dc.section != "4.124a" or not kind or dc.criteria:
            continue
        paralysis = codes.get(str(int(dc.code) - (100 if kind == "Neuritis" else 200)))
        if paralysis and paralysis.title.startswith("Paralysis"):
            dc.group = dc.group or paralysis.group
            dc.refers_to = sorted(set(dc.refers_to) | {paralysis.code})
            dc.instructions.append(caps[kind])


def save(codes: dict[str, DiagnosticCode], path: Path = DERIVED) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": "38 C.F.R. Part 4, govinfo eCFR XML (data/govinfo/ECFR-title38.xml)",
        "image_only_provisions": IMAGE_ONLY,
        "codes": {k: asdict(v) for k, v in sorted(codes.items())},
    }
    path.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load(path: Path = DERIVED) -> dict[str, DiagnosticCode]:
    data = json.loads(path.read_text(encoding="utf-8"))["codes"]
    return {k: DiagnosticCode(**{**v, "criteria": [Criterion(**c) for c in v["criteria"]]}) for k, v in data.items()}
