"""Read-only views of a snapshot: each item's effective status and open issues, the differences between two versions,
and the two exports (checklist definitions and the unresolved-review ledger). Exports are deterministic: the same
snapshot always gives byte-identical files.
"""

from collections import Counter

from .model import dependency_hash, item_hash, item_unresolved, source_unresolved
from .reviews import proposal_states

DEFINITIONS_FORMAT = "requirements-catalog-definitions/1.0"
LEDGER_FORMAT = "requirements-catalog-review-ledger/1.0"


def superseded_by(snapshot: dict) -> dict[str, list[str]]:
    out = {}
    for iid, item in snapshot["items"].items():
        for old in item.get("supersedes") or []:
            out.setdefault(old, []).append(iid)
    return {k: sorted(v) for k, v in out.items()}


def item_status(snapshot: dict, item_id: str, states: dict | None = None, by: dict | None = None) -> tuple[str, list]:
    """(status, scoped exclusions). Status is one of: active, pending_review, omitted, not_applicable, merged,
    superseded. A scoped "not applicable" leaves the item active and records the scope it was excluded from."""
    states = states if states is not None else proposal_states(snapshot)
    by = by if by is not None else superseded_by(snapshot)
    if item_id in by:
        return "superseded", []
    status, scoped = "active", []
    for s in states.values():
        p = s["proposal"]
        if p["item_id"] != item_id:
            continue
        if s["state"] in ("pending", "review_stale"):
            status = "pending_review"
        elif s["state"] == "approved":
            if p["kind"] == "not_applicable" and p.get("scope"):
                scoped.append({"proposal_id": p["proposal_id"], "scope": p["scope"]})
            elif status != "pending_review":
                status = {"omit": "omitted", "merge": "merged", "not_applicable": "not_applicable"}[p["kind"]]
    return status, scoped


def ledger_entries(snapshot: dict) -> list[dict]:
    states = proposal_states(snapshot)
    ids = set(snapshot["items"])
    out = []
    for iid, item in snapshot["items"].items():
        out += item_unresolved(item, snapshot["sources"], ids)
    for sid, src in snapshot["sources"].items():
        out += source_unresolved(sid, src["record"])
        if len(src.get("variants") or []) > 1:
            out.append({"source_id": sid, "issue": "source_conflict",
                        "detail": f"{len(src['variants'])} different descriptions of this source; all are kept."})
    for pid, s in states.items():
        p = s["proposal"]
        if s["state"] == "pending":
            out.append({"proposal_id": pid, "item_id": p["item_id"], "issue": "proposal_pending",
                        "detail": f"{p['kind']} proposed by {p['proposed_by']}: {p['reason']} Awaiting independent "
                                  "review."})
        elif s["state"] == "review_stale":
            out.append({"proposal_id": pid, "item_id": p["item_id"], "issue": "review_stale",
                        "detail": "The item or a source it cites changed after the review; it must be reviewed again."})
        item = snapshot["items"].get(p["item_id"])
        if s["state"] in ("pending", "review_stale") and item and item_hash(item) != p["item_hash"]:
            out.append({"proposal_id": pid, "item_id": p["item_id"], "issue": "proposal_item_changed",
                        "detail": "The item changed after this proposal was made."})
    for n, attempt in enumerate(snapshot["decision_attempts"], 1):
        out.append({"proposal_id": attempt["decision"].get("proposal_id"), "issue": "decision_attempt_rejected",
                    "detail": f"Attempt {n}: " + " ".join(attempt["problems"])})
    return sorted(out, key=lambda e: (e.get("item_id") or "", e.get("source_id") or "", e.get("proposal_id") or "",
                                      e["issue"], e["detail"]))


def origin_entries(snapshot: dict, item: dict) -> list[dict]:
    """Each origin with the raw entry exactly as supplied, looked up in the stored inventory."""
    docs = {i["inventory_id"]: i for i in snapshot["inventories"]}
    out = []
    for o in item.get("origins") or []:
        if "entry" in o:  # carried with a retained item
            out.append({**o, "entry_note": None})
            continue
        inv = docs.get(o["inventory_id"])
        current = inv is not None and inv["sha256"] == o["inventory_sha256"]
        entry = inv["document"]["entries"][o["entry_index"]] if current else None
        out.append({**o, "entry": entry, "entry_note": None if current else
                    "This inventory version is no longer the latest; the entry is in the earlier snapshot."})
    return out


def definitions(snapshot: dict) -> dict:
    states, by = proposal_states(snapshot), superseded_by(snapshot)
    items = []
    for iid in sorted(snapshot["items"]):
        item = snapshot["items"][iid]
        status, scoped = item_status(snapshot, iid, states, by)
        items.append({**{k: v for k, v in item.items() if k not in ("variants", "origins")},
                      "origins": origin_entries(snapshot, item),
                      "variants": item.get("variants") if len(item.get("variants") or []) > 1 else None,
                      "status": status, "scoped_exclusions": scoped, "superseded_by": by.get(iid, []),
                      "item_hash": item_hash(item), "dependency_hash": dependency_hash(item, snapshot["sources"])})
    return {"export_format": DEFINITIONS_FORMAT, "catalog_id": snapshot["catalog_id"],
            "catalog_version": snapshot["version"], "snapshot_sha256": snapshot["snapshot_sha256"],
            "created_at": snapshot["created_at"], "items": items,
            "sources": [snapshot["sources"][s] for s in sorted(snapshot["sources"])],
            "inventories": [{"inventory_id": i["inventory_id"], "sha256": i["sha256"],
                             "entries": len(i["document"].get("entries") or [])} for i in snapshot["inventories"]],
            "notice": "Checklist definitions as supplied, with provenance. The catalog does not decide legal "
                      "applicability and is only as complete as the imported inventories."}


def ledger(snapshot: dict) -> dict:
    entries = ledger_entries(snapshot)
    states = proposal_states(snapshot)
    return {"export_format": LEDGER_FORMAT, "catalog_id": snapshot["catalog_id"],
            "catalog_version": snapshot["version"], "snapshot_sha256": snapshot["snapshot_sha256"],
            "entries": entries, "counts": dict(sorted(Counter(e["issue"] for e in entries).items())),
            "proposals": [{**states[pid]["proposal"], "state": states[pid]["state"],
                           "decisions": states[pid]["decisions"]} for pid in sorted(states)],
            "decision_attempts": snapshot["decision_attempts"]}


def diff(old: dict, new: dict) -> dict:
    """What changed between two versions, and which reviews must be renewed."""
    o, n = old["items"], new["items"]
    changed = {}
    for iid in sorted(set(o) & set(n)):
        fields = sorted(k for k in set(o[iid]) | set(n[iid]) if k not in ("origins",) and o[iid].get(k) != n[iid].get(k))
        if item_hash(o[iid]) != item_hash(n[iid]) or fields:
            changed[iid] = fields
    old_by, new_by = superseded_by(old), superseded_by(new)
    old_states, new_states = proposal_states(old), proposal_states(new)
    renew = sorted(pid for pid, s in new_states.items() if s["state"] == "review_stale"
                   and old_states.get(pid, {}).get("state") in ("approved", "rejected"))
    return {"from_version": old["version"], "to_version": new["version"],
            "items_added": sorted(set(n) - set(o)), "items_changed": changed,
            "items_superseded": sorted(set(new_by) - set(old_by)),
            "items_no_longer_in_inventory": sorted(i for i in n if n[i].get("missing_from_latest_import")
                                                   and not o.get(i, {}).get("missing_from_latest_import")),
            "sources_added": sorted(set(new["sources"]) - set(old["sources"])),
            "sources_changed": sorted(s for s in set(old["sources"]) & set(new["sources"])
                                      if (old["sources"][s]["record"], old["sources"][s]["variants"]) !=
                                      (new["sources"][s]["record"], new["sources"][s]["variants"])),
            "proposals_added": sorted(set(new_states) - set(old_states)),
            "decisions_added": len(new["decisions"]) - len(old["decisions"]),
            "reviews_needing_renewal": renew}
