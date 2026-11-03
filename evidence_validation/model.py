"""Interface constants and structural checks for the versioned JSON bundle (schemas/input.schema.json)."""

import re
from dataclasses import asdict, dataclass

SCHEMA_VERSION = "1.0"
VALIDATOR_VERSION = "1.0.0"

FINDING_TYPES = ("measurement", "diagnosis", "symptom", "imaging", "procedure", "event", "favorable_finding",
                 "adverse_opinion", "favorable_opinion", "decision")
# Who a finding belongs to. Diagnoses, favorable findings, adverse opinions, and decisions stay attributed to their
# author and are never merged into one another.
ATTRIBUTIONS = ("treating_provider", "va_examiner", "private_examiner", "va_adjudicator", "veteran", "witness",
                "service_department")
SOURCE_KINDS = ("service_treatment_record", "private_treatment", "va_treatment", "va_exam", "nexus_opinion",
                "decision_letter", "lay_statement", "other")
SIDES = ("left", "right", "bilateral", "not_applicable")
# Motion measurements are kept apart by when and how they were taken.
MEASURE_CONTEXTS = ("initial", "pain_onset", "after_repetitions", "repeated_use_over_time", "flare_estimate")
ACTION_STATUSES = ("completed", "ordered", "recommended", "conditional")
REVIEW_STATUSES = ("unreviewed", "pending", "verified", "rejected")
CHECKLIST_STATUSES = ("addressed", "missing", "conflicting", "review_pending", "not_applicable", "omitted", "merged")
EXCLUSIONS = ("not_applicable", "omitted", "merged")

# Which source kinds and attributions fit each attributed finding type.
TYPE_RULES = {
    "decision": ({"decision_letter"}, {"va_adjudicator"}),
    "favorable_finding": ({"decision_letter"}, {"va_adjudicator"}),
    "adverse_opinion": ({"va_exam", "nexus_opinion", "private_treatment", "va_treatment"},
                        {"va_examiner", "private_examiner", "treating_provider"}),
    "favorable_opinion": ({"va_exam", "nexus_opinion", "private_treatment", "va_treatment"},
                          {"va_examiner", "private_examiner", "treating_provider"}),
    "diagnosis": ({"va_exam", "nexus_opinion", "private_treatment", "va_treatment", "service_treatment_record"},
                  {"va_examiner", "private_examiner", "treating_provider", "service_department"}),
}

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class Problem:
    code: str
    severity: str  # "error" (blocks verification), "conflict" (visible, needs a decision), "pending" (needs review)
    message: str
    finding_id: str | None = None
    item_id: str | None = None
    source_id: str | None = None
    page: int | None = None

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


def structure_problems(bundle: dict) -> list[Problem]:
    """Required fields, enums, and dates. Anything wrong here is an error on the item it belongs to."""
    out = []
    if bundle.get("schema_version") != SCHEMA_VERSION:
        out.append(Problem("unsupported_schema_version", "error",
                           f"schema_version must be {SCHEMA_VERSION!r}, got {bundle.get('schema_version')!r}."))
    ids = set()
    for s in bundle.get("sources", []):
        for key in ("source_id", "name", "sha256", "kind"):
            if not s.get(key):
                out.append(Problem("source_field_missing", "error", f"Source is missing {key!r}.",
                                   source_id=s.get("source_id")))
        if s.get("kind") and s["kind"] not in SOURCE_KINDS:
            out.append(Problem("invalid_value", "error", f"Unknown source kind {s['kind']!r}.",
                               source_id=s.get("source_id")))
    for f in bundle.get("findings", []):
        fid = f.get("finding_id")
        if not fid or fid in ids:
            out.append(Problem("finding_id_invalid", "error", f"Missing or duplicate finding_id {fid!r}.", fid))
        ids.add(fid)
        for key in ("type", "condition", "side", "encounter_date", "attribution"):
            if f.get(key) in (None, ""):
                out.append(Problem("finding_field_missing", "error", f"Finding is missing {key!r}.", fid))
        for key, allowed in (("type", FINDING_TYPES), ("side", SIDES), ("attribution", ATTRIBUTIONS)):
            if f.get(key) and f[key] not in allowed:
                out.append(Problem("invalid_value", "error", f"{key} {f[key]!r} is not one of {list(allowed)}.", fid))
        if f.get("encounter_date") and not _DATE.match(f["encounter_date"]):
            out.append(Problem("invalid_value", "error", "encounter_date must be YYYY-MM-DD.", fid))
        m = f.get("measure")
        if f.get("type") == "measurement":
            if not m:
                out.append(Problem("finding_field_missing", "error", "A measurement needs 'measure'.", fid))
            else:
                for key in ("name", "value", "units", "context"):
                    if m.get(key) in (None, ""):
                        out.append(Problem("finding_field_missing", "error", f"measure is missing {key!r}.", fid))
                if m.get("context") and m["context"] not in MEASURE_CONTEXTS:
                    out.append(Problem("invalid_value", "error",
                                       f"measure.context must be one of {list(MEASURE_CONTEXTS)}.", fid))
        if f.get("action_status") and f["action_status"] not in ACTION_STATUSES:
            out.append(Problem("invalid_value", "error", f"action_status must be one of {list(ACTION_STATUSES)}.", fid))
        review = f.get("review")
        if not review or review.get("status") not in REVIEW_STATUSES:
            out.append(Problem("review_status_missing", "error",
                               "Every finding needs a review entry with a status (unreviewed, pending, verified, "
                               "rejected).", fid))
    items = set()
    for item in bundle.get("checklist", []):
        iid = item.get("item_id")
        if not iid or iid in items:
            out.append(Problem("item_id_invalid", "error", f"Missing or duplicate item_id {iid!r}.", item_id=iid))
        items.add(iid)
        if item.get("status") not in CHECKLIST_STATUSES:
            out.append(Problem("checklist_status_missing", "error",
                               f"Every checklist item needs an explicit status from {list(CHECKLIST_STATUSES)}.",
                               item_id=iid))
    return out
