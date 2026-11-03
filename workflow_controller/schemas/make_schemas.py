"""Write the versioned JSON contracts in schemas/. Run: python -m workflow_controller.schemas.make_schemas"""

import json
from pathlib import Path

from ..contracts import (EVENT_FORMAT, HANDOFF_FORMAT, MANIFEST_FORMAT, REGISTRY_FORMAT, REQUEST_FORMAT,
                         REVIEW_FORMAT, SOURCES_FORMAT)
from ..manifest import STEP_KINDS, USES
from ..review import DECISIONS
from ..sources import ROLES

HERE = Path(__file__).resolve().parent
S = "https://json-schema.org/draft/2020-12/schema"
REF = {"type": "object", "required": ["document_id"], "properties": {
    "document_id": {"type": "string"}, "units": {"type": "array", "items": {"type": "string"}}}}
POS = {"type": "object", "required": ["page", "line"], "properties": {"page": {"type": "integer", "minimum": 1},
                                                                       "line": {"type": "integer", "minimum": 1}}}


def schemas() -> dict:
    return {
        "workflow_manifest.schema.json": {
            "$schema": S, "$id": MANIFEST_FORMAT, "title": "Workflow manifest", "type": "object",
            "required": ["manifest_format", "workflow_id", "workflow_version", "case_id", "paths", "steps"],
            "properties": {
                "manifest_format": {"const": MANIFEST_FORMAT}, "workflow_id": {"type": "string"},
                "case_id": {"type": "string", "description": "A run store holds one case; findings never cross cases."},
                "workflow_version": {"type": "string"}, "mode": {"enum": ["production", "development"]},
                "paths": {"type": "object", "required": ["sources", "registry", "skills_root"],
                          "description": "Relative to the manifest; paths that escape its folder are rejected."},
                "steps": {"type": "array", "items": {"type": "object", "required": ["step_id", "kind"], "properties": {
                    "step_id": {"type": "string"}, "kind": {"enum": list(STEP_KINDS)}, "task": {"type": "string"},
                    "skill": {"type": "object", "required": ["skill_id", "version"],
                              "description": "Exact approved version; required for model steps."},
                    "validates": {"type": "string", "description": "validation steps: the step whose output is checked"},
                    "depends_on": {"type": "array", "items": {"type": "string"}},
                    "inputs": {"type": "object", "properties": {
                        "sources": {"type": "array", "items": REF},
                        "optional_sources": {"type": "array", "items": REF,
                                             "description": "Missing ones are recorded as missing records."},
                        "upstream": {"type": "array", "items": {"type": "object", "required": ["step_id", "use"],
                                                                "properties": {"use": {"enum": list(USES)}}}}}},
                    "outputs": {"type": "array", "items": {"type": "string"}},
                    "review": {"type": "object", "properties": {"required": {"type": "boolean"},
                                                                "role": {"type": "string"}}},
                    "limits": {"type": "object", "properties": {"max_evidence_chars": {"type": "integer"}}}}}}}},
        "skill_registry.schema.json": {
            "$schema": S, "$id": REGISTRY_FORMAT, "title": "Skill approval registry", "type": "object",
            "required": ["registry_format", "registry_version", "skills"], "properties": {
                "registry_format": {"const": REGISTRY_FORMAT}, "registry_version": {"type": "string"},
                "skills": {"type": "array", "items": {"type": "object", "required": [
                    "skill_id", "version", "status", "instructions", "fingerprint"], "properties": {
                    "status": {"enum": ["approved", "draft", "revoked", "development_only"]},
                    "instructions": {"type": "string"}, "resources": {"type": "array", "items": {"type": "string"}},
                    "fingerprint": {"type": "string", "description": "sha256 over the instruction and resource "
                                    "hashes; any change blocks the skill until re-approved."}}}}}},
        "source_manifest.schema.json": {
            "$schema": S, "$id": SOURCES_FORMAT, "title": "Source manifest", "type": "object",
            "required": ["sources_format", "source_root", "documents"], "properties": {
                "sources_format": {"const": SOURCES_FORMAT}, "source_root": {"type": "string"},
                "documents": {"type": "array", "items": {"type": "object", "required": [
                    "document_id", "path", "sha256", "role", "document_type"], "properties": {
                    "role": {"enum": list(ROLES), "description": "Only evidence may reach a model."},
                    "units": {"type": ["array", "null"], "items": {"type": "object", "required": [
                        "unit_id", "kind", "start", "end"], "properties": {"start": POS, "end": POS}}}}}},
                "referenced_not_supplied": {"type": "array"}}},
        "model_request.schema.json": {
            "$schema": S, "$id": REQUEST_FORMAT, "title": "Model-visible request (saved exactly)", "type": "object",
            "required": ["request_format", "step_id", "attempt", "skill", "messages", "inputs"]},
        "workflow_event.schema.json": {
            "$schema": S, "$id": EVENT_FORMAT, "title": "Event (append-only, hash-chained)", "type": "object",
            "required": ["format", "seq", "type", "at", "prev_hash", "hash"], "properties": {
                "type": {"enum": ["run_started", "step_blocked", "step_waiting", "attempt_claimed",
                                  "attempt_completed", "attempt_failed", "attempt_reconciled", "attempt_cancelled",
                                  "parsed_recorded", "retry_requested", "review_recorded", "review_refused",
                                  "handoff_written", "source_registered", "paused", "resumed", "cancelled"]}}},
        "review_event.schema.json": {
            "$schema": S, "$id": REVIEW_FORMAT, "title": "Independent review event", "type": "object",
            "additionalProperties": False,
            "description": "Decisions are per item and accumulate across reviews of one attempt; undecided required "
                           "items stay unresolved. Extra fields (a blanket 'verified' or 'approved') are refused.",
            "required": ["review_format", "review_id", "step_id", "attempt_id", "reviewer_id", "role", "decided_at",
                         "bindings", "decisions", "signature"], "properties": {
                "bindings": {"type": "object", "required": ["attempt_bindings_sha256", "request_sha256",
                                                            "response_sha256", "parsed_sha256", "validation_reports"]},
                "decisions": {"type": "array", "items": {"type": "object", "required": ["item_id", "decision", "reason"],
                                                         "properties": {"decision": {"enum": list(DECISIONS)}}}},
                "signature": {"type": "string", "description": "Verified by the review authority. The fictional "
                              "authority used here is not production authentication."}}},
        "accepted_handoff.schema.json": {
            "$schema": S, "$id": HANDOFF_FORMAT, "title": "Accepted handoff", "type": "object",
            "required": ["handoff_format", "accepted_findings", "rejected", "checklist", "unresolved", "notice"]},
    }


def write() -> None:
    for name, schema in schemas().items():
        (HERE / name).write_text(json.dumps(schema, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write()
