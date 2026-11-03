"""The catalog on disk: a folder of write-once, hash-checked snapshots (snapshots/v0001.json, v0002.json, ...).

Every change (an import, a proposal, a review decision) creates a new snapshot; earlier snapshots are never
rewritten. Each snapshot keeps the raw inventories exactly as supplied, so items can always be traced back to the
entry they came from.
"""

import copy
from datetime import datetime, timezone
from pathlib import Path

from .model import (CATALOG_SCHEMA_VERSION, INVENTORY_FORMAT, ITEM_FIELDS, SOURCE_FIELDS, canonical, dump, sha256)


class CatalogError(Exception):
    pass


def _now(now: str | None) -> str:
    return now or datetime.now(timezone.utc).isoformat(timespec="seconds")


def seal(snapshot: dict) -> dict:
    body = {k: v for k, v in snapshot.items() if k != "snapshot_sha256"}
    return {**body, "snapshot_sha256": sha256(body)}


class Catalog:
    def __init__(self, path: str | Path):
        self.dir = Path(path)
        self.snapshots = self.dir / "snapshots"

    @classmethod
    def init(cls, path: str | Path, catalog_id: str, now: str | None = None) -> "Catalog":
        cat = cls(path)
        if cat.snapshots.exists() and any(cat.snapshots.glob("v*.json")):
            raise CatalogError(f"{path} already holds a catalog.")
        cat.snapshots.mkdir(parents=True, exist_ok=True)
        cat._write(seal({"schema_version": CATALOG_SCHEMA_VERSION, "catalog_id": catalog_id, "version": 1,
                         "parent_version": None, "created_at": _now(now), "change_note": "Catalog created.",
                         "inventories": [], "items": {}, "sources": {}, "proposals": [], "decisions": [],
                         "decision_attempts": [], "reports": []}))
        return cat

    def versions(self) -> list[int]:
        return sorted(int(p.stem[1:]) for p in self.snapshots.glob("v*.json"))

    def load(self, version: int | None = None) -> dict:
        versions = self.versions()
        if not versions:
            raise CatalogError(f"No catalog at {self.dir}.")
        version = version or versions[-1]
        path = self.snapshots / f"v{version:04d}.json"
        if not path.exists():
            raise CatalogError(f"Version {version} does not exist; versions: {versions}.")
        import json

        snap = json.loads(path.read_text(encoding="utf-8"))
        if seal(snap)["snapshot_sha256"] != snap.get("snapshot_sha256"):
            raise CatalogError(f"Snapshot v{version:04d} does not match its recorded hash; it was altered.")
        return snap

    def _write(self, snapshot: dict) -> Path:
        path = self.snapshots / f"v{snapshot['version']:04d}.json"
        with path.open("x", encoding="utf-8") as fh:  # write-once: refuses to overwrite an existing version
            fh.write(dump(snapshot))
        return path

    def commit(self, body: dict, change_note: str, now: str | None = None) -> dict:
        """Write a new snapshot built from the latest one; the latest is never modified."""
        latest = self.load()
        snap = {**copy.deepcopy(body), "schema_version": CATALOG_SCHEMA_VERSION, "catalog_id": latest["catalog_id"],
                "version": latest["version"] + 1, "parent_version": latest["version"], "created_at": _now(now),
                "change_note": change_note}
        snap = seal(snap)
        self._write(snap)
        return snap


def _content(entry: dict) -> dict:
    refs = entry.get("source_refs")
    if refs is None and entry.get("source_id"):
        refs = [{"source_id": entry["source_id"], "section": entry.get("section")}]
    return {"title": entry.get("title"), "requirement": entry.get("requirement"),
            "explanation": entry.get("explanation"), "source_refs": refs,
            "cross_references": entry.get("cross_references"), "applicability": entry.get("applicability"),
            "evidence_expectation": entry.get("evidence_expectation"), "supersedes": entry.get("supersedes")}


def derive(inventories: list[dict]) -> tuple[dict, dict, list[dict]]:
    """Items and sources from the stored inventories, in import order. Nothing is merged or dropped: identical
    duplicates keep every origin; different entries under one ID are all kept as variants."""
    items, sources, notes = {}, {}, []
    for inv in inventories:
        doc, inv_id, inv_sha = inv["document"], inv["inventory_id"], inv["sha256"]
        for n, src in enumerate(doc.get("sources") or []):
            sid = src.get("source_id")
            if not sid:
                notes.append({"inventory_id": inv_id, "issue": "source_without_id", "detail": f"Source {n} has no "
                              "source_id; it is kept in the stored inventory but cannot be referenced."})
                continue
            record = {k: src.get(k) for k in SOURCE_FIELDS}
            origin = {"inventory_id": inv_id, "inventory_sha256": inv_sha, "index": n}
            if sid not in sources:
                sources[sid] = {"source_id": sid, "record": record, "variants": [record], "origins": [origin]}
            else:
                s = sources[sid]
                s["origins"].append(origin)
                if record not in s["variants"]:
                    s["variants"].append(record)
                    notes.append({"source_id": sid, "issue": "source_conflict", "detail": f"{inv_id} describes "
                                  f"{sid} differently from an earlier inventory; both descriptions are kept."})
        for n, entry in enumerate(doc.get("entries") or []):
            iid = entry.get("id") or entry.get("item_id")
            generated = not iid
            if generated:
                iid = "auto-" + sha256(entry)[:12]
            content = _content(entry)
            # The raw entry stays in the stored inventory; the origin points to it exactly.
            origin = {"inventory_id": inv_id, "inventory_sha256": inv_sha, "entry_index": n}
            if iid not in items:
                items[iid] = {"item_id": iid, **content, "origins": [origin], "variants": [content],
                              "id_generated": generated}
            else:
                it = items[iid]
                it["origins"].append(origin)
                if content not in it["variants"]:
                    it["variants"].append(content)
    return items, sources, notes


def import_inventory(catalog: Catalog, inventory: dict, now: str | None = None) -> tuple[dict, dict]:
    """Add an inventory, or a newer version of one already imported (same inventory_id), as a new snapshot."""
    if inventory.get("inventory_format") != INVENTORY_FORMAT:
        raise CatalogError(f"inventory_format must be {INVENTORY_FORMAT!r}.")
    inv_id = inventory.get("inventory_id")
    if not inv_id:
        raise CatalogError("The inventory needs an inventory_id.")
    prev = catalog.load()
    inv_sha = sha256(inventory)
    stored = [i for i in prev["inventories"] if i["inventory_id"] != inv_id]
    replaced = next((i for i in prev["inventories"] if i["inventory_id"] == inv_id), None)
    position = prev["inventories"].index(replaced) if replaced else len(stored)
    stored.insert(position, {"inventory_id": inv_id, "sha256": inv_sha, "document": copy.deepcopy(inventory)})
    items, sources, notes = derive(stored)

    retained = []
    prev_docs = {i["inventory_id"]: i for i in prev["inventories"]}
    for iid, old in prev["items"].items():
        if iid not in items:  # no longer listed by any inventory: keep it, flagged, with its raw entries
            kept = copy.deepcopy(old)
            kept["missing_from_latest_import"] = True
            for o in kept["origins"]:
                doc = prev_docs.get(o["inventory_id"])
                if "entry" not in o and doc and doc["sha256"] == o["inventory_sha256"]:
                    o["entry"] = copy.deepcopy(doc["document"]["entries"][o["entry_index"]])
            items[iid] = kept
            retained.append(iid)
    for sid, old in prev["sources"].items():
        if sid not in sources:
            sources[sid] = copy.deepcopy(old)

    from .model import item_hash

    entries = inventory.get("entries") or []
    created = sorted(i for i in items if i not in prev["items"])
    changed = sorted(i for i in items if i in prev["items"] and item_hash(items[i]) != item_hash(prev["items"][i]))
    report = {"inventory_id": inv_id, "inventory_sha256": inv_sha, "replaced_inventory_sha256":
              replaced["sha256"] if replaced else None, "entries": len(entries),
              "items_created": created, "items_changed": changed, "items_retained_not_in_latest": sorted(retained),
              "duplicate_ids": sorted(i for i, it in items.items() if len(it.get("origins", [])) > 1),
              "conflicting_ids": sorted(i for i, it in items.items() if len(it.get("variants", [])) > 1),
              "generated_ids": sorted(i for i, it in items.items() if it.get("id_generated")),
              "notes": notes}
    body = {**prev, "inventories": stored, "items": items, "sources": sources,
            "reports": prev["reports"] + [report]}
    snap = catalog.commit(body, f"Imported inventory {inv_id} ({len(entries)} entries).", now)
    return snap, report


__all__ = ["Catalog", "CatalogError", "import_inventory", "derive", "canonical", "ITEM_FIELDS"]
