"""Load Title 38 CFR from the govinfo eCFR XML and look up sections by citation."""

import html
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_XML = DATA_DIR / "govinfo" / "ECFR-title38.xml"

_SECTION_RE = re.compile(r'<DIV8 N="§ ([^"]+)"[^>]*TYPE="SECTION">(.*?)</DIV8>', re.S)
_APPENDIX_RE = re.compile(r'<DIV9 N="([^"]+)"[^>]*TYPE="APPENDIX">(.*?)</DIV9>', re.S)
_HEAD_RE = re.compile(r"<HEAD>(.*?)</HEAD>", re.S)
_PARA_RE = re.compile(r"<(P|FP(?:-\d+)?)\b[^>]*>(.*?)</\1>", re.S)
_CITA_RE = re.compile(r"<CITA[^>]*>(.*?)</CITA>", re.S)
_TABLE_RE = re.compile(r"<TABLE.*?</TABLE>", re.S)
_CITATION_RE = re.compile(
    r"^\s*(?:38\s*C\.?\s*F\.?\s*R\.?\s*)?(?:§+\s*)?(\d+\.\d+[a-z]?)\s*((?:\([a-zA-Z0-9]+\))*)\s*$", re.I
)
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10,
          "xi": 11, "xii": 12, "xiii": 13, "xiv": 14, "xv": 15, "xvi": 16, "xvii": 17, "xviii": 18, "xix": 19, "xx": 20,
          "xxi": 21, "xxii": 22, "xxiii": 23, "xxiv": 24, "xxv": 25, "xxvi": 26, "xxvii": 27, "xxviii": 28, "xxix": 29, "xxx": 30}
_LEAD_RE = re.compile(r"^\(([a-zA-Z0-9]+)\)")
_CHAIN_RE = re.compile(r"^[^()]{0,160}?(?:—|[.:]\s)\s*\(([a-zA-Z0-9]+)\)")
_AUTHORITY_RE = re.compile(r"^(\((?:Authority|Approved)[^()]*(?:\([^()]*\)[^()]*)*\))\s*(.*)$", re.S)


def clean(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", " ", fragment)
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    return re.sub(r"\s+([.,;:)])", r"\1", text).replace("( ", "(")


@dataclass
class Section:
    number: str
    heading: str
    paragraphs: list[str]
    source_note: str = ""
    raw: str = field(default="", repr=False)

    @property
    def part(self) -> str:
        return self.number.split(".")[0]

    @property
    def citation(self) -> str:
        return f"38 C.F.R. § {self.number}"

    @property
    def text(self) -> str:
        return "\n".join(self.paragraphs)

    @property
    def table_rows(self) -> list[str]:
        """Each table row as one line, cells separated by " | " (rating schedules, Table I, etc.)."""
        rows = []
        for row in re.findall(r"<TR>(.*?)</TR>", self.raw, re.S):
            cells = [clean(re.sub(r"<sup>.*?</sup>", "", c, flags=re.S)) for c in re.findall(r"<T[DH][^>]*>(.*?)</T[DH]>", row, re.S)]
            cells = [c for c in cells if c]
            if cells:
                rows.append(" | ".join(cells))
        return rows

    def paragraph(self, designators: list[str]) -> list[str]:
        """Paragraphs under a designator path such as ['a', '1'], including their subparagraphs."""
        paths = paragraph_paths(self.paragraphs)
        return [p for p, path in zip(self.paragraphs, paths) if path[: len(designators)] == designators]


def _leading_labels(paragraph: str) -> list[str]:
    labels = []
    rest = paragraph
    m = _LEAD_RE.match(rest)
    while m:
        labels.append(m.group(1))
        rest = rest[m.end():].lstrip()
        m = _LEAD_RE.match(rest) or _CHAIN_RE.match(rest)
    return labels


def _kind(label: str, path: list[tuple[str, str]]) -> str:
    if label.isdigit():
        return "num"
    if label.isupper():
        return "upper"
    kinds = {k: v for v, k in path}
    if label in _ROMAN and len(label) > 1:
        return "roman"
    if label in _ROMAN:
        if "roman" in kinds and _ROMAN.get(kinds["roman"], 0) + 1 == _ROMAN[label]:
            return "roman"
        if label == "i" and path and path[-1][1] in ("num", "upper"):
            return "roman"
    if "letter" in kinds and len(label) == 1 and len(kinds["letter"]) == 1 and ord(label) == ord(kinds["letter"]) + 1:
        return "letter"
    if label in _ROMAN and path and path[-1][1] != "letter" and "roman" in kinds:
        return "roman"
    return "letter"


def paragraph_paths(paragraphs: list[str]) -> list[list[str]]:
    """Designator path, e.g. ['a', '1', 'i'], for each paragraph; unlabeled paragraphs continue the previous one."""
    path: list[tuple[str, str]] = []
    out = []
    for p in paragraphs:
        for label in _leading_labels(p):
            kind = _kind(label, path)
            same = [i for i, (_, k) in enumerate(path) if k == kind]
            path = (path[: same[0]] if same else path) + [(label, kind)]
        out.append([label for label, _ in path])
    return out


class CFR:
    def __init__(self, sections: dict[str, Section], appendices: dict[str, Section], source: Path):
        self.sections = sections
        self.appendices = appendices
        self.source = source

    @classmethod
    def load(cls, path: Path | str = DEFAULT_XML) -> "CFR":
        path = Path(path)
        xml = path.read_text(encoding="utf-8")
        sections = {n.strip(): _parse_section(n.strip(), body) for n, body in _SECTION_RE.findall(xml)}
        appendices = {clean(n): _parse_section(clean(n), body) for n, body in _APPENDIX_RE.findall(xml)}
        return cls(sections, appendices, path)

    def get(self, citation: str) -> Section:
        number, _ = parse_citation(citation)
        try:
            return self.sections[number]
        except KeyError:
            raise KeyError(f"No section {number} in Title 38") from None

    def quote(self, citation: str) -> str:
        """Exact regulation text for a citation, narrowed to a paragraph when one is given, e.g. '3.310(a)'."""
        number, designators = parse_citation(citation)
        section = self.get(number)
        paras = section.paragraph(designators) if designators else section.paragraphs
        if not paras:
            raise KeyError(f"No paragraph {''.join(f'({d})' for d in designators)} in § {number}")
        return "\n".join(paras)

    def exists(self, citation: str) -> bool:
        try:
            number, designators = parse_citation(citation)
        except ValueError:
            return False
        if number not in self.sections:
            return False
        return not designators or bool(self.sections[number].paragraph(designators))

    def part(self, part: int | str) -> list[Section]:
        return sorted((s for s in self.sections.values() if s.part == str(part)), key=lambda s: section_sort_key(s.number))

    def search(self, query: str, part: int | str | None = None, limit: int = 20) -> list[tuple[Section, str]]:
        terms = [t.lower() for t in query.split() if t]
        hits = []
        for s in self.sections.values():
            if part is not None and s.part != str(part):
                continue
            body = s.text + "\n" + "\n".join(s.table_rows)
            haystack = (s.heading + " " + body).lower()
            if all(t in haystack for t in terms):
                score = sum(haystack.count(t) for t in terms) + 20 * sum(t in s.heading.lower() for t in terms)
                hits.append((score, s, body))
        hits.sort(key=lambda h: (-h[0], section_sort_key(h[1].number)))
        return [(s, _snippet(body, terms[0])) for _, s, body in hits[:limit]]


def _parse_section(number: str, body: str) -> Section:
    head = _HEAD_RE.search(body)
    heading = clean(head.group(1)) if head else ""
    heading = re.sub(r"^(§\s*)?" + re.escape(number) + r"\s*", "", heading).strip()
    note = _CITA_RE.search(body)
    prose = _TABLE_RE.sub("", _CITA_RE.sub("", body))
    paragraphs = []
    for _, p in _PARA_RE.findall(prose):
        text = clean(p)
        m = _AUTHORITY_RE.match(text)
        paragraphs.extend(x for x in ((m.group(1), m.group(2)) if m else (text,)) if x)
    return Section(number, heading, paragraphs, clean(note.group(1)) if note else "", body)


def parse_citation(citation: str) -> tuple[str, list[str]]:
    m = _CITATION_RE.match(citation)
    if not m:
        raise ValueError(f"Not a 38 CFR citation: {citation!r}")
    return m.group(1), re.findall(r"\(([a-zA-Z0-9]+)\)", m.group(2))


def section_sort_key(number: str):
    def split(s: str):
        m = re.match(r"(\d+)(.*)", s)
        return (int(m.group(1)), m.group(2)) if m else (0, s)

    part, _, sec = number.partition(".")
    return (*split(part), *split(sec))


def _snippet(text: str, term: str, width: int = 160) -> str:
    i = text.lower().find(term)
    if i < 0:
        return text[:width]
    start = max(0, i - width // 2)
    return ("…" if start else "") + text[start: start + width] + "…"


@lru_cache(maxsize=1)
def default_cfr() -> CFR:
    return CFR.load()
