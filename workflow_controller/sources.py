"""Source material. Only files listed in the source manifest are used, each inside the source root, with a recorded
fingerprint. Files are read, never written.

Documents are divided into complete units (a whole letter, a whole encounter), which may run across pages. A step
receives whole units only: nothing is truncated, and nothing is reconstructed. A missing file, a changed fingerprint,
an input larger than the step allows, or a document whose role is not evidence is a blocker.
"""

from pathlib import Path

from .contracts import SOURCES_FORMAT, ControllerError, read_json, safe_join, sha256

ROLES = ("evidence", "answer_key", "prior_output", "review_record", "secret")


class Sources:
    def __init__(self, manifest_path: str | Path):
        self.path = Path(manifest_path)
        self.data = read_json(self.path)
        if self.data.get("sources_format") != SOURCES_FORMAT:
            raise ControllerError(f"sources_format must be {SOURCES_FORMAT!r}.")
        self.root = (self.path.parent / self.data.get("source_root", ".")).resolve()
        self.docs = {d["document_id"]: d for d in self.data.get("documents", [])}
        # Explicit re-registrations (from the run store's event log): document_id -> (version, sha256). The source
        # manifest file itself is never edited; version 1 is what it lists.
        self.registered: dict[str, tuple[int, str]] = {}

    def expected(self, document_id: str) -> tuple[int, str | None]:
        d = self.docs.get(document_id) or {}
        return self.registered.get(document_id, (1, d.get("sha256")))

    def current_fingerprint(self, document_id: str) -> str | None:
        d = self.docs.get(document_id)
        try:
            path = safe_join(self.root, d["path"]) if d else None
        except ControllerError:
            return None
        return sha256(path.read_bytes()) if path and path.is_file() else None

    def load(self, document_id: str) -> tuple[dict | None, list[dict]]:
        d = self.docs.get(document_id)
        if d is None:
            return None, [{"code": "source_not_listed", "detail": f"{document_id!r} is not in the source manifest; "
                           "only explicitly supplied files are used."}]
        try:
            path = safe_join(self.root, d["path"])
        except ControllerError as err:
            return None, [{"code": "source_path_rejected", "detail": str(err)}]
        if not path.is_file():
            return None, [{"code": "source_missing", "detail": f"{document_id}: {d['path']} was not found."}]
        data = path.read_bytes()
        current = sha256(data)
        version, expected = self.expected(document_id)
        if current != expected:
            return None, [{"code": "source_changed", "detail": f"{document_id}: the file's fingerprint differs from "
                           f"registered version {version}; it changed after registration. Re-register it explicitly "
                           "to use the new version."}]
        pages = [p.split("\n") for p in data.decode("utf-8").split("\f")]
        units, blockers = {}, []
        for u in d.get("units") or [{"unit_id": "whole", "kind": "document",
                                     "start": {"page": 1, "line": 1},
                                     "end": {"page": len(pages), "line": len(pages[-1])}}]:
            lines = _unit_lines(pages, u)
            if lines is None:
                blockers.append({"code": "unit_out_of_range", "detail": f"{document_id}: unit {u['unit_id']} points "
                                 "outside the document."})
            else:
                units[u["unit_id"]] = {**u, "lines": lines}
        return {"document_id": document_id, "title": d.get("title"), "document_type": d.get("document_type"),
                "role": d.get("role"), "sha256": current, "version": version, "text": data.decode("utf-8"),
                "units": units}, blockers


def _unit_lines(pages: list[list[str]], unit: dict) -> list[dict] | None:
    s, e = unit["start"], unit["end"]
    if not (1 <= s["page"] <= e["page"] <= len(pages)):
        return None
    out = []
    for p in range(s["page"], e["page"] + 1):
        rows = pages[p - 1]
        first = s["line"] if p == s["page"] else 1
        last = e["line"] if p == e["page"] else len(rows)
        if not (1 <= first <= len(rows)) or not (1 <= last <= len(rows)) or first > last:
            return None
        out += [{"page": p, "line": n, "text": rows[n - 1]} for n in range(first, last + 1)]
    return out
