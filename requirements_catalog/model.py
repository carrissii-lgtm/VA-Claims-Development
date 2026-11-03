"""Data model, canonical hashing, and the rules for what counts as unresolved.

Nothing here infers a missing date, explanation, applicability, or source: unknown values stay null and are listed
as unresolved.
"""

import hashlib
import json

CATALOG_SCHEMA_VERSION = "1.0"
INVENTORY_FORMAT = "requirements-inventory/1.0"
PACKAGE_VERSION = "1.0.0"

SOURCE_TYPES = ("statute", "regulation", "manual_guidance", "project_rule")
SOURCE_ORIGINS = ("cached", "online")
CURRENCY = ("current", "historical")
PROPOSAL_KINDS = ("omit", "merge", "not_applicable")
DECISIONS = ("approve", "reject")
APPLICABILITY_KEYS = ("conditions", "pathways", "document_types", "assessment_scopes")
ITEM_FIELDS = ("title", "requirement", "explanation", "source_refs", "cross_references", "applicability",
               "evidence_expectation", "supersedes")
SOURCE_FIELDS = ("source_type", "citation", "section", "url", "revision_date", "effective_date", "accessed_at",
                 "origin", "cache_path", "sha256", "currency", "historical_applicability")


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256(obj) -> str:
    data = obj if isinstance(obj, bytes) else canonical(obj).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def dump(obj) -> str:
    """Deterministic, readable JSON for files."""
    return json.dumps(obj, sort_keys=True, indent=1, ensure_ascii=False) + "\n"


def item_content(item: dict) -> dict:
    """The fields that define a requirement; a change to any of them is a change to the item."""
    return {k: item.get(k) for k in ITEM_FIELDS}


def item_hash(item: dict) -> str:
    return sha256(item_content(item))


def dependency_hash(item: dict, sources: dict) -> str:
    """The item plus every source it cites. A review is bound to this; if any part changes, the review is stale."""
    refs = sorted({r.get("source_id") for r in item.get("source_refs") or [] if r.get("source_id")})
    return sha256({"item": item_content(item), "sources": {s: sources.get(s, {}).get("record") for s in refs}})


def source_unresolved(source_id: str, record: dict) -> list[dict]:
    out = []

    def add(code, detail):
        out.append({"source_id": source_id, "issue": code, "detail": detail})

    if record.get("source_type") not in SOURCE_TYPES:
        add("source_type_unsupported", f"source_type {record.get('source_type')!r} is not one of {list(SOURCE_TYPES)}")
    for key in ("section", "url"):
        if not record.get(key):
            add(f"source_{key}_missing", f"No {key} recorded.")
    if not record.get("revision_date") and not record.get("effective_date"):
        add("source_dates_unresolved", "Neither a revision date nor an effective date is recorded.")
    if not record.get("accessed_at"):
        add("source_access_date_unresolved", "No access date recorded.")
    if record.get("origin") not in SOURCE_ORIGINS:
        add("source_origin_unresolved", "Not recorded whether the text came from a cached copy or online.")
    if not record.get("sha256"):
        add("source_hash_missing", "No hash of the source text; later changes cannot be detected.")
    if record.get("currency") not in CURRENCY:
        add("source_currency_unresolved", "Not established whether this is the current version.")
    if not record.get("historical_applicability"):
        add("historical_applicability_unresolved", "Which periods this version applies to is not recorded.")
    return out


def item_unresolved(item: dict, sources: dict, item_ids: set[str]) -> list[dict]:
    iid, out = item["item_id"], []

    def add(code, detail):
        out.append({"item_id": iid, "issue": code, "detail": detail})

    if not item.get("requirement"):
        add("requirement_text_missing", "The entry states no requirement text.")
    if not item.get("explanation"):
        add("explanation_missing", "No regulatory or manual explanation was supplied; the item stays visible.")
    refs = item.get("source_refs") or []
    if not refs:
        add("source_missing", "The entry cites no source.")
    for r in refs:
        if r.get("source_id") not in sources:
            add("source_reference_unresolved", f"Cites source {r.get('source_id')!r}, which is not in the catalog.")
    for ref in item.get("cross_references") or []:
        if ref not in item_ids and ref not in sources:
            add("cross_reference_unresolved", f"Cross-reference {ref!r} matches no item or source in the catalog.")
    applicability = item.get("applicability") or {}
    unknown = [k for k in APPLICABILITY_KEYS if applicability.get(k) is None]
    if unknown:
        add("applicability_pending", f"Applicability not stated for: {', '.join(unknown)}.")
    for old in item.get("supersedes") or []:
        if old not in item_ids:
            add("superseded_item_unknown", f"Says it supersedes {old!r}, which is not in the catalog.")
    if item.get("id_generated"):
        add("id_generated", "The entry had no ID; a stable ID was generated from its content.")
    if len(item.get("variants") or []) > 1:
        add("id_conflict", f"{len(item['variants'])} different entries share this ID; all are kept; a reviewer must "
                           "decide.")
    if len(item.get("origins") or []) > len(item.get("variants") or [1]):
        add("duplicate_entry", "The same entry appears more than once in the imported inventories; all are kept.")
    if item.get("missing_from_latest_import"):
        add("missing_from_latest_import", "The latest import of its inventory no longer lists it; it is kept, not "
                                          "deleted.")
    return out
