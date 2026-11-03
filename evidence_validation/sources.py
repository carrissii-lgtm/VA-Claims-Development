"""Source documents: their text page by page, a fingerprint of the exact bytes, and lookups used by the rules.

A source's text is UTF-8 with pages separated by form feeds (\\f); a file with no form feed is one page. The
fingerprint is the SHA-256 of the file's bytes, so any change to the source makes results built on it stale.
"""

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def fingerprint(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize(text: str) -> str:
    """Collapse whitespace and unify quotes and dashes, so a quote is compared on its words, not its line breaks."""
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = text.replace("–", "-").replace("—", "-")
    return " ".join(text.split()).lower()


@dataclass
class Source:
    source_id: str
    name: str
    kind: str
    recorded_sha256: str
    current_sha256: str | None
    pages: list[str]

    @property
    def available(self) -> bool:
        return self.current_sha256 is not None

    @property
    def stale(self) -> bool:
        return self.available and self.current_sha256 != self.recorded_sha256

    def page_text(self, page: int) -> str | None:
        return self.pages[page - 1] if 1 <= page <= len(self.pages) else None

    def lines(self, page: int, start: int | None, end: int | None) -> str | None:
        text = self.page_text(page)
        if text is None:
            return None
        rows = text.splitlines()
        if start is None:
            return text
        end = end or start
        if not (1 <= start <= end <= len(rows)):
            return None
        return "\n".join(rows[start - 1:end])

    def pages_with(self, quote: str) -> list[int]:
        q = normalize(quote)
        return [n for n, p in enumerate(self.pages, 1) if q and q in normalize(p)]


def load(entry: dict, base_dir: Path) -> Source:
    """Read a source listed in a bundle. A missing file is reported by the rules, not raised."""
    path = base_dir / entry.get("path", entry.get("name", ""))
    if path.is_file():
        data = path.read_bytes()
        text = data.decode("utf-8", errors="replace")
        return Source(entry["source_id"], entry["name"], entry.get("kind", "other"), entry.get("sha256", ""),
                      fingerprint(data), text.split("\f"))
    return Source(entry["source_id"], entry["name"], entry.get("kind", "other"), entry.get("sha256", ""), None, [])


def date_forms(iso: str) -> list[str]:
    """The ways one date is commonly written in records, for checking an encounter date against its page."""
    d = date.fromisoformat(iso)
    month = MONTHS[d.month - 1]
    return [iso, f"{d.day} {month} {d.year}", f"{d.day:02d} {month} {d.year}", f"{month} {d.day}, {d.year}",
            f"{month[:3]} {d.day}, {d.year}", f"{d.day} {month[:3]} {d.year}", f"{d.month:02d}/{d.day:02d}/{d.year}",
            f"{d.month}/{d.day}/{d.year}"]


_ANY_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2} (?:%s)\w* \d{4}\b|\b(?:%s)\w* \d{1,2}, \d{4}\b|"
                       r"\b\d{1,2}/\d{1,2}/\d{4}\b" % ("|".join(m[:3] for m in MONTHS), "|".join(m[:3] for m in MONTHS)))


def has_date(text: str, iso: str) -> bool:
    flat = normalize(text)
    return any(normalize(form) in flat for form in date_forms(iso))


def any_dates(text: str) -> list[str]:
    return _ANY_DATE.findall(text)
