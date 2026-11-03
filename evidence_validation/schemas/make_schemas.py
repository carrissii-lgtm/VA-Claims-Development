"""Write input.schema.json and output.schema.json from the enums in model.py, so the documented interface cannot
drift from the code (a test compares them). Run: python -m evidence_validation.schemas.make_schemas
"""

import json
from pathlib import Path

from ..model import (ACTION_STATUSES, ATTRIBUTIONS, CHECKLIST_STATUSES, FINDING_TYPES, MEASURE_CONTEXTS,
                     REVIEW_STATUSES, SCHEMA_VERSION, SIDES, SOURCE_KINDS)

HERE = Path(__file__).resolve().parent
DATE = {"type": "string", "pattern": "^\\d{4}-\\d{2}-\\d{2}$"}


def input_schema() -> dict:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"evidence_validation/input-{SCHEMA_VERSION}",
        "title": f"Evidence validation bundle, version {SCHEMA_VERSION}",
        "description": "A reader's extracted findings, the sources they cite, and the review checklist. Unknown keys "
                       "are ignored.",
        "type": "object",
        "required": ["schema_version", "sources", "findings"],
        "properties": {
            "schema_version": {"const": SCHEMA_VERSION},
            "bundle_id": {"type": "string"},
            "sources": {"type": "array", "items": {
                "type": "object", "required": ["source_id", "name", "sha256", "kind"],
                "properties": {
                    "source_id": {"type": "string"}, "name": {"type": "string"},
                    "path": {"type": "string", "description": "Path relative to the bundle file; defaults to name. "
                             "UTF-8 text with pages separated by form feeds."},
                    "sha256": {"type": "string", "description": "SHA-256 of the source bytes when the reader read "
                               "it; a different current hash makes the source stale."},
                    "kind": {"enum": list(SOURCE_KINDS)}}}},
            "findings": {"type": "array", "items": {
                "type": "object",
                "required": ["finding_id", "type", "condition", "side", "encounter_date", "attribution", "citation",
                             "review"],
                "properties": {
                    "finding_id": {"type": "string"}, "type": {"enum": list(FINDING_TYPES)},
                    "condition": {"type": "string"}, "side": {"enum": list(SIDES)}, "encounter_date": DATE,
                    "attribution": {"enum": list(ATTRIBUTIONS), "description": "Whose statement this is. Diagnoses, "
                                    "favorable findings, opinions, and decisions stay separately attributed."},
                    "measure": {"type": "object", "required": ["name", "value", "units", "context"], "properties": {
                        "name": {"type": "string"}, "value": {"type": "number"}, "units": {"type": "string"},
                        "context": {"enum": list(MEASURE_CONTEXTS), "description": "Initial motion, pain onset, "
                                    "observed repetitions, repeated use over time, and flare estimates are separate "
                                    "findings."},
                        "repetitions": {"type": "integer", "description": "Required when context is "
                                        "after_repetitions."}}},
                    "action_status": {"enum": list(ACTION_STATUSES), "description": "Required for imaging and "
                                      "procedures."},
                    "citation": {"type": "object", "required": ["source_id", "page", "quote"], "properties": {
                        "source_id": {"type": "string"}, "page": {"type": "integer", "minimum": 1},
                        "quote": {"type": "string"}, "line_start": {"type": "integer", "minimum": 1},
                        "line_end": {"type": "integer", "minimum": 1}}},
                    "review": {"type": "object", "required": ["status"], "properties": {
                        "status": {"enum": list(REVIEW_STATUSES)}, "reviewer": {"type": "string"},
                        "reviewed_at": {"type": "string"}, "note": {"type": "string"},
                        "source_sha256": {"type": "string", "description": "Source version the reviewer saw."}}}}}},
            "required_items": {"type": "array", "items": {"type": "string"},
                               "description": "Checklist items the manual requires; each needs an entry."},
            "checklist": {"type": "array", "items": {
                "type": "object", "required": ["item_id", "status"],
                "properties": {
                    "item_id": {"type": "string"}, "condition": {"type": "string"},
                    "status": {"enum": list(CHECKLIST_STATUSES)},
                    "finding_ids": {"type": "array", "items": {"type": "string"}},
                    "requires": {"type": "object", "properties": {"type": {"type": "string"},
                                                                  "measure_name": {"type": "string"},
                                                                  "context": {"type": "string"}}},
                    "basis": {"type": "string", "description": "Regulatory or manual explanation; required for "
                              "not_applicable, omitted, and merged."},
                    "merged_into": {"type": "string"},
                    "decision": {"type": "object", "description": "Required for not_applicable, omitted, and merged.",
                                 "required": ["independent", "reviewer", "reviewed_at", "reason"], "properties": {
                                     "independent": {"const": True}, "reviewer": {"type": "string"},
                                     "reviewed_at": {"type": "string"}, "reason": {"type": "string"}}}}}}}}


def output_schema() -> dict:
    problem = {"type": "object", "required": ["code", "severity", "message"], "properties": {
        "code": {"type": "string"}, "severity": {"enum": ["error", "conflict", "pending"]},
        "message": {"type": "string"}, "finding_id": {"type": "string"}, "item_id": {"type": "string"},
        "source_id": {"type": "string"}, "page": {"type": "integer"}}}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"evidence_validation/output-{SCHEMA_VERSION}",
        "title": f"Evidence validation report, version {SCHEMA_VERSION}",
        "description": "Specific problems and the sources they affect. There is no score.",
        "type": "object",
        "required": ["schema_version", "validator_version", "validated_at", "sources", "findings", "checklist",
                     "problems", "summary", "notice"],
        "properties": {
            "schema_version": {"const": SCHEMA_VERSION}, "validator_version": {"type": "string"},
            "bundle_id": {"type": ["string", "null"]}, "validated_at": {"type": "string"},
            "sources": {"type": "array", "items": {
                "type": "object", "required": ["source_id", "available", "stale"], "properties": {
                    "source_id": {"type": "string"}, "name": {"type": "string"}, "available": {"type": "boolean"},
                    "stale": {"type": "boolean"}, "recorded_sha256": {"type": "string"},
                    "current_sha256": {"type": ["string", "null"]}}}},
            "findings": {"type": "array", "items": {
                "type": "object", "required": ["finding_id", "result", "problems"], "properties": {
                    "finding_id": {"type": "string"},
                    "result": {"enum": ["verified", "pending_review", "failed", "rejected"]},
                    "problems": {"type": "array", "items": {"type": "string"}}}}},
            "checklist": {"type": "array", "items": {
                "type": "object", "required": ["item_id", "recorded_status", "effective_status", "result", "problems"],
                "properties": {
                    "item_id": {"type": "string"}, "recorded_status": {"enum": [*CHECKLIST_STATUSES, None]},
                    "effective_status": {"enum": list(CHECKLIST_STATUSES)},
                    "result": {"enum": ["ok", "open", "problem"]},
                    "problems": {"type": "array", "items": {"type": "string"}}}}},
            "problems": {"type": "array", "items": problem},
            "summary": {"type": "object", "description": "Counts of findings by result and problems by code; no "
                        "score."},
            "notice": {"type": "string"}}}


def write() -> None:
    for name, schema in (("input.schema.json", input_schema()), ("output.schema.json", output_schema())):
        (HERE / name).write_text(json.dumps(schema, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write()
