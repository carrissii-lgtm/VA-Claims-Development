"""Remove identifiers before a document goes to an outside AI, and put them back afterward. The key that maps
placeholders to real values stays local (keep it in `private/`); only the redacted text leaves.

Pattern-based: it catches the common formats and every name the user lists, but no automatic redaction is perfect.
Read the redacted text before sending it.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

PATTERNS = [
    ("SSN", r"\b\d{3}-\d{2}-\d{4}\b|\b(?:SSN|Social Security(?: Number| No\.?)?)[:#\s]*\d{9}\b"),
    ("FILE_NUMBER", r"(?i)\b(?:VA |C-?)?file (?:number|no\.?)[:#\s]*\d{7,9}\b|\bC-?\d{7,9}\b"),
    ("EMAIL", r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"),
    ("PHONE", r"\(?\b\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b"),
    ("DOB", r"(?i)\b(?:DOB|date of birth|born)[:\s]*(?:\d{1,2}/\d{1,2}/\d{2,4}|\d{4}-\d{2}-\d{2}|[A-Z][a-z]+ \d{1,2}, \d{4})"),
    ("ADDRESS", r"\b\d{1,6} (?:[A-Z][a-z]+ ){1,3}(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Court|Ct|Boulevard|Blvd|"
                r"Way|Place|Pl|Circle|Cir)\b\.?(?:,? (?:Apt|Unit|#)\s?\w+)?"),
    ("ZIP", r"\b[A-Z]{2} \d{5}(?:-\d{4})?\b"),
]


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
    """Replace identifiers and the listed names (and each name's parts) with placeholders."""
    key = key or Key()
    for kind, pattern in PATTERNS:
        text = re.sub(pattern, lambda m: key.placeholder(kind, m.group(0)), text)
    variants = []
    for name in names or []:
        variants.append(name)
        variants += [p for p in name.split() if len(p) > 2 and p[0].isupper()]
    for variant in sorted(set(variants), key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(variant)}\b", lambda m: key.placeholder("NAME", m.group(0)), text)
    return text, key


def reidentify(text: str, key: Key) -> str:
    for ph, value in sorted(key.mapping.items(), key=lambda kv: len(kv[0]), reverse=True):
        text = text.replace(ph, value)
    return text


def leftovers(text: str) -> list[str]:
    """Anything still shaped like an identifier after redaction, for the user to check."""
    return [m.group(0) for kind, pattern in PATTERNS for m in re.finditer(pattern, text)]
