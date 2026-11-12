"""Remove identifiers before a document goes to an outside AI, and put them back afterward. The key that maps
placeholders to real values stays local (keep it in `private/`); only the redacted text leaves.

Pattern-based: it catches the common formats and every name the user lists, but no automatic redaction is perfect.
Read the redacted text before sending it.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

# Each pattern replaces its named group "v" when it has one (so a label such as "DOB:" stays readable), otherwise the
# whole match. Labeled patterns come first so their values are not split by the looser unlabeled ones.
_NAME = r"[A-Z][A-Za-z'-]+(?:,? [A-Z][A-Za-z'.-]*){0,3}"
PATTERNS = [
    ("SSN", r"(?i)\b(?:SSN|SS ?#|Social Security(?: Number| No\.?| #)?)\s*[:#]?\s*(?P<v>\d{3}[-. ]?\d{2}[-. ]?\d{4})\b"
            r"|\b\d{3}-\d{2}-\d{4}\b|\b\d{3}[. ]\d{2}[. ]\d{4}\b"),
    ("FILE_NUMBER", r"(?i)\b(?:VA\s+)?(?:C-?\s?file|claim|file)\s*(?:number|no\.?|#)?\s*[:#]?\s*"
                    r"(?P<v>\d{2,3}[ -]?\d{3}[ -]?\d{3,4})\b|\bC-?\d{7,9}\b"),
    ("DOD_ID", r"(?i)\b(?:EDIPI|DoD ID(?: number| no\.?)?|DoD #)\s*[:#]?\s*(?P<v>\d{10})\b"),
    ("SERVICE_NUMBER", r"(?i)\bservice (?:number|no\.?|#)\s*[:#]?\s*(?P<v>[A-Z]{0,2}\d{6,9})\b"),
    ("RECORD_NUMBER", r"(?i)\b(?:MRN|ICN|medical record (?:number|no\.?|#)|patient ID)\s*[:#]?\s*(?P<v>[A-Z0-9-]*\d[A-Z0-9-]{4,})\b"),
    ("EMAIL", r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"),
    ("PHONE", r"(?:\+1[-.\s]?)?\(?\b\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b"),
    ("DOB", r"(?i)\b(?:DOB|D\.O\.B\.?|date of birth|birth ?date|born(?: on)?)\s*[:-]?\s*(?P<v>\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
            r"|\d{4}-\d{2}-\d{2}|[A-Z][a-z]+\.? \d{1,2},? \d{4}|\d{1,2} [A-Z][a-z]+\.? \d{4})"),
    ("ADDRESS", r"\b\d{1,6}(?: (?:[NSEW]\.?|North|South|East|West))? (?:(?:[A-Z][a-z]+|\d+(?:st|nd|rd|th)) ){1,3}"
                r"(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Court|Ct|Boulevard|Blvd|Way|Place|Pl|Circle|Cir|"
                r"Trail|Trl|Parkway|Pkwy|Highway|Hwy|Terrace|Ter|Loop|Pike|Square|Sq)\b\.?"
                r"(?:,? (?:Apt\.?|Unit|Suite|Ste\.?|#)\s?\w+)?"),
    ("ADDRESS", r"(?i)\bP\.?\s?O\.?\s?Box\s+\d+\b"),
    ("ZIP", r"\b(?:[A-Z][a-z]+(?: [A-Z][a-z]+)?, )?[A-Z]{2} \d{5}(?:-\d{4})?\b"),
    ("NAME", r"\b(?i:veteran|patient|claimant|appellant|beneficiary|spouse|witness|name|(?:veteran|patient)'?s? name|"
             r"full name)\s*:[ \t]*(?P<v>" + _NAME + ")"),
    ("NAME", r"\b(?i:spouse|wife|husband|son|daughter|mother|father|brother|sister|friend|witness|buddy)'?s? "
             r"(?!(?:Statements?|Support|Name|Information|Signature|Contact)\b)(?P<v>[A-Z][a-z'-]+(?: [A-Z][a-z'-]+)?)"),
    ("NAME", r"\bDear (?:(?:Mr|Mrs|Ms|Dr)\.? )?(?P<v>" + _NAME + ")"),
    ("NAME", r"\b(?:Mr|Mrs|Ms|Miss|Dr|SGT|SSG|SFC|CPL|SPC|PFC|LT|CPT|MAJ|COL)\.? (?P<v>[A-Z][a-z'-]+(?: [A-Z][a-z'-]+)?)"),
]


def _value(m: re.Match) -> tuple[int, int]:
    """The span to replace: the value group when the pattern has one and it matched, else the whole match."""
    if "v" in m.re.groupindex and m.group("v") is not None:
        return m.span("v")
    return m.span()


def _sub(pattern: str, text: str, repl) -> str:
    out, last = [], 0
    for m in re.finditer(pattern, text):
        a, b = _value(m)
        out += [text[last:a], repl(text[a:b])]
        last = b
    return "".join(out) + text[last:]


@dataclass
class Key:
    mapping: dict[str, str] = field(default_factory=dict)

    def placeholder(self, kind: str, value: str) -> str:
        for ph, v in self.mapping.items():
            if v == value:
                return ph
        n = sum(ph.startswith(f"[[{kind}_") for ph in self.mapping) + 1
        ph = f"[[{kind}_{n}]]"
        self.mapping[ph] = value
        return ph

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.mapping, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: str | Path) -> "Key":
        p = Path(path)
        return cls(json.loads(p.read_text(encoding="utf-8")) if p.exists() else {})


def deidentify(text: str, names: list[str] | None = None, key: Key | None = None) -> tuple[str, Key]:
    """Replace identifiers and the listed names (and each name's parts) with placeholders. A name found after a
    label ("Veteran: ...", "Dr. ...") is also redacted wherever its parts appear elsewhere in the text."""
    key = key or Key()
    for kind, pattern in PATTERNS:
        text = _sub(pattern, text, lambda v, kind=kind: key.placeholder(kind, v))
    found = [v for ph, v in key.mapping.items() if ph.startswith("[[NAME_")]
    variants = []
    for name in [*(names or []), *found]:
        variants.append(name)
        for part in re.split(r"[\s,]+", name):
            part = part.strip(".")
            if len(part) > 2 and part[0].isupper():
                variants += [part, part.title(), part.upper()]
    for variant in sorted(set(variants), key=len, reverse=True):
        text = re.sub(rf"(?<![\w\[]){re.escape(variant)}(?!\w)", lambda m: key.placeholder("NAME", m.group(0)), text)
    return text, key


def reidentify(text: str, key: Key) -> str:
    for ph, value in sorted(key.mapping.items(), key=lambda kv: len(kv[0]), reverse=True):
        text = text.replace(ph, value)
    return text


def leftovers(text: str) -> list[str]:
    """Anything still shaped like an identifier after redaction, for the user to check."""
    return [m.group(0) for kind, pattern in PATTERNS for m in re.finditer(pattern, text)
            if "[[" not in text[slice(*_value(m))]]
