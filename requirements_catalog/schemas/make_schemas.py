"""Write the JSON schemas from the constants in model.py, so the documented interface cannot drift from the code.
Run: python -m requirements_catalog.schemas.make_schemas
"""

import json
from pathlib import Path

from ..model import (APPLICABILITY_KEYS, DECISIONS, INVENTORY_FORMAT, PROPOSAL_KINDS,
                     SOURCE_FIELDS)
from ..views import DEFINITIONS_FORMAT, LEDGER_FORMAT

HERE = Path(__file__).resolve().parent
S = "https://json-schema.org/draft/2020-12/schema"
NULLABLE_STR = {"type": ["string", "null"]}
STR_LIST = {"type": ["array", "null"], "items": {"type": "string"}}


def source_record() -> dict:
    props = {k: dict(NULLABLE_STR) for k in SOURCE_FIELDS}
    props["source_type"]["description"] = ("statute, regulation, manual_guidance, or project_rule; anything else is "
                                           "kept and reported as unsupported")
    props["origin"]["description"] = "cached or online; null when unknown"
    props["currency"]["description"] = "current or historical; null when unknown"
    for k in ("revision_date", "effective_date", "accessed_at"):
        props[k]["description"] = "null when unknown; never inferred"
    return {"type": "object", "properties": props}


def inventory() -> dict:
    return {
        "$schema": S, "$id": f"requirements_catalog/{INVENTORY_FORMAT}", "title": "Requirements inventory (input)",
        "description": "Any fields beyond these are kept exactly as supplied in the catalog's stored inventory.",
        "type": "object", "required": ["inventory_format", "inventory_id", "entries"],
        "properties": {
            "inventory_format": {"const": INVENTORY_FORMAT}, "inventory_id": {"type": "string"},
            "description": {"type": "string"},
            "sources": {"type": "array", "items": {**source_record(), "required": ["source_id"],
                                                   "properties": {"source_id": {"type": "string"},
                                                                  **source_record()["properties"]}}},
            "entries": {"type": "array", "items": {"type": "object", "properties": {
                "id": {"type": "string", "description": "Stable ID. If absent, one is generated from the entry's "
                       "content (auto-<hash>) and reported."},
                "title": NULLABLE_STR, "requirement": NULLABLE_STR,
                "explanation": {**NULLABLE_STR, "description": "Regulatory or manual explanation; null leaves the "
                                "item visible and unresolved."},
                "source_refs": {"type": ["array", "null"], "items": {"type": "object", "properties": {
                    "source_id": {"type": "string"}, "section": NULLABLE_STR}}},
                "cross_references": STR_LIST, "supersedes": STR_LIST,
                "applicability": {"type": ["object", "null"], "description": "null, or any key null, means pending",
                                  "properties": {k: {**STR_LIST, "description": '"*" means all'}
                                                 for k in APPLICABILITY_KEYS}},
                "evidence_expectation": {"type": ["object", "null"]}}}}}}


def decision() -> dict:
    return {
        "$schema": S, "$id": "requirements_catalog/decision-1.0", "title": "Review decision (signed by the reviewer)",
        "type": "object",
        "required": ["proposal_id", "item_id", "dependency_hash", "catalog_version", "decision", "reason",
                     "reviewer_ref", "signed_at", "signature"],
        "properties": {"proposal_id": {"type": "string"}, "item_id": {"type": "string"},
                       "dependency_hash": {"type": "string"}, "catalog_version": {"type": "integer"},
                       "decision": {"enum": list(DECISIONS)}, "reason": {"type": "string"},
                       "reviewer_ref": {"type": "string"}, "signed_at": {"type": "string"},
                       "signature": {"type": "string", "description": "Checked by the trusted ReviewerVerifier over "
                                     "the canonical JSON of the other fields."}}}


def definitions() -> dict:
    return {
        "$schema": S, "$id": f"requirements_catalog/{DEFINITIONS_FORMAT}", "title": "Checklist definitions (export)",
        "type": "object",
        "required": ["export_format", "catalog_id", "catalog_version", "snapshot_sha256", "items", "sources"],
        "properties": {
            "export_format": {"const": DEFINITIONS_FORMAT}, "catalog_id": {"type": "string"},
            "catalog_version": {"type": "integer"}, "snapshot_sha256": {"type": "string"},
            "items": {"type": "array", "items": {"type": "object",
                                                 "required": ["item_id", "status", "origins", "item_hash",
                                                              "dependency_hash"],
                                                 "properties": {
                                                     "item_id": {"type": "string"},
                                                     "status": {"enum": ["active", "pending_review", "omitted",
                                                                         "not_applicable", "merged", "superseded"]},
                                                     "origins": {"type": "array"},
                                                     "variants": {"type": ["array", "null"]},
                                                     "item_hash": {"type": "string"},
                                                     "dependency_hash": {"type": "string"}}}},
            "sources": {"type": "array", "items": {"type": "object", "required": ["source_id", "record", "variants",
                                                                                  "origins"]}}}}


def ledger() -> dict:
    return {
        "$schema": S, "$id": f"requirements_catalog/{LEDGER_FORMAT}", "title": "Unresolved-review ledger (export)",
        "type": "object", "required": ["export_format", "catalog_id", "catalog_version", "entries", "proposals"],
        "properties": {
            "export_format": {"const": LEDGER_FORMAT}, "catalog_id": {"type": "string"},
            "catalog_version": {"type": "integer"},
            "entries": {"type": "array", "items": {"type": "object", "required": ["issue", "detail"], "properties": {
                "issue": {"type": "string"}, "detail": {"type": "string"}, "item_id": {"type": "string"},
                "source_id": {"type": "string"}, "proposal_id": {"type": ["string", "null"]}}}},
            "proposals": {"type": "array", "items": {"type": "object", "required": ["proposal_id", "state"],
                                                     "properties": {"kind": {"enum": list(PROPOSAL_KINDS)},
                                                                    "state": {"enum": ["pending", "approved",
                                                                                       "rejected",
                                                                                       "review_stale"]}}}}}}


def fragment() -> dict:
    return {
        "$schema": S, "$id": "requirements_catalog/validation-fragment-0.1",
        "title": "Adapter output for the evidence validation candidate (unreviewed)",
        "type": "object", "required": ["compatibility", "catalog_version", "context", "fragment", "report"],
        "properties": {
            "compatibility": {"type": "string"}, "catalog_version": {"type": "integer"},
            "context": {"type": "object"},
            "fragment": {"type": "object", "required": ["checklist", "required_items"], "properties": {
                "checklist": {"type": "array", "items": {"type": "object", "required": ["item_id", "status"]}},
                "required_items": {"type": "array", "items": {"type": "string"}}}},
            "report": {"type": "object", "required": ["unsupported_mappings", "applicability_pending",
                                                      "out_of_scope", "superseded", "excluded_by_review",
                                                      "pending_review"]}}}


SCHEMAS = {"inventory.schema.json": inventory, "decision.schema.json": decision,
           "definitions.schema.json": definitions, "ledger.schema.json": ledger,
           "validation_fragment.schema.json": fragment}


def write() -> None:
    for name, make in SCHEMAS.items():
        (HERE / name).write_text(json.dumps(make(), indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write()
