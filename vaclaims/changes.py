"""Track amendments to Title 38: snapshot each section's text and report what changed between editions."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .cfr import CFR, DATA_DIR, section_sort_key

DEFAULT_SNAPSHOT = DATA_DIR / "derived" / "cfr_snapshot.json"


def snapshot(cfr: CFR) -> dict:
    return {
        "source": str(cfr.source.name),
        "sections": {
            number: {
                "heading": s.heading,
                "sha256": hashlib.sha256((s.heading + "\n" + s.text).encode("utf-8")).hexdigest(),
                "source_note": s.source_note,
            }
            for number, s in sorted(cfr.sections.items(), key=lambda kv: section_sort_key(kv[0]))
        },
    }


def save_snapshot(cfr: CFR, path: Path = DEFAULT_SNAPSHOT) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snapshot(cfr), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


@dataclass
class Changes:
    added: list[str]
    removed: list[str]
    changed: list[str]

    def __bool__(self) -> bool:
        return bool(self.added or self.removed or self.changed)


def diff(old: dict, new: dict) -> Changes:
    a, b = old["sections"], new["sections"]
    key = section_sort_key
    return Changes(
        added=sorted(set(b) - set(a), key=key),
        removed=sorted(set(a) - set(b), key=key),
        changed=sorted((n for n in set(a) & set(b) if a[n]["sha256"] != b[n]["sha256"]), key=key),
    )


def affected(changes: Changes, watched: dict[str, str]) -> dict[str, list[str]]:
    """Which watched citations (e.g. the sections an app's checklists or codes rely on) a change touches."""
    touched = set(changes.changed) | set(changes.removed)
    out: dict[str, list[str]] = {}
    for label, citation in watched.items():
        number = citation.split("(")[0]
        if number in touched:
            out.setdefault(number, []).append(label)
    return out


def watched_citations() -> dict[str, str]:
    """Every section this package depends on: service-connection checklists and Part 4 diagnostic codes."""
    from .schedule import DERIVED, load
    from .service_connection import THEORIES

    watched = {f"{t.key}.{e.key}": e.citation for t in THEORIES.values() for e in t.elements}
    watched.update({f"{t.key}.list": c for t in THEORIES.values() for c in t.list_citations})
    watched.update({"ratings.combined": "4.25", "ratings.bilateral": "4.26", "evidence.reasonable_doubt": "3.102"})
    if DERIVED.exists():
        watched.update({f"DC {code}": dc.section for code, dc in load().items()})
    return watched
