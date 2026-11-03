"""Append-only history: originals, every validation attempt (including failed ones), and reviewer decisions, each
with a version number and the source fingerprints it depended on. Nothing is edited or removed; a later entry
supersedes an earlier one. Keep the history file with the case (for real cases, in private/).
"""

import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def _hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


class History:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def _append(self, kind: str, body: dict, now: datetime | None = None) -> dict:
        entries = self.entries()
        entry = {"version": len(entries) + 1, "kind": kind,
                 "at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
                 "previous": _hash(entries[-1]) if entries else None, **body}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def record_bundle(self, bundle: dict, now: datetime | None = None) -> dict:
        """Keep the original bundle exactly as submitted."""
        return self._append("bundle", {"bundle_sha256": _hash(bundle), "bundle": copy.deepcopy(bundle)}, now)

    def record_report(self, report: dict, now: datetime | None = None) -> dict:
        """Keep every validation run, passed or failed."""
        return self._append("validation", {"report": report}, now)

    def record_review(self, finding_id: str, status: str, reviewer: str, note: str, source_sha256: str,
                      now: datetime | None = None) -> dict:
        """A reviewer's decision on one finding, tied to the source version they looked at."""
        if status not in ("verified", "rejected", "pending"):
            raise ValueError("status must be verified, rejected, or pending")
        if not reviewer:
            raise ValueError("A review decision must name the reviewer.")
        return self._append("review", {"finding_id": finding_id, "status": status, "reviewer": reviewer, "note": note,
                                       "source_sha256": source_sha256}, now)

    def chain_intact(self) -> bool:
        entries = self.entries()
        return all(e["previous"] == _hash(entries[i - 1]) for i, e in enumerate(entries) if i)

    def apply_reviews(self, bundle: dict) -> dict:
        """A new version of the bundle with the latest review for each finding applied. The original is untouched;
        a review made against a different source fingerprint is still applied, and the validator reports it as
        outdated."""
        latest = {}
        for e in self.entries():
            if e["kind"] == "review":
                latest[e["finding_id"]] = e
        out = copy.deepcopy(bundle)
        for f in out.get("findings", []):
            e = latest.get(f.get("finding_id"))
            if e:
                f["review"] = {"status": e["status"], "reviewer": e["reviewer"], "reviewed_at": e["at"],
                               "note": e["note"], "source_sha256": e["source_sha256"]}
        return out
