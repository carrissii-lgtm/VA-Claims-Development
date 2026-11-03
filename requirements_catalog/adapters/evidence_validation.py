"""Example adapter: catalog definitions -> the checklist fragment the evidence validation candidate accepts
(`checklist` items and `required_items`). Shape only; compatibility is not claimed until Atlas reviews the interface,
and the validation package is not changed.

For one context (condition, pathway, document type, assessment scope) each item is:
- in scope: a checklist item with status "review_pending" (no evidence has been checked yet) and listed in
  required_items;
- applicability pending: also exported as "review_pending" and required, so it stays visible rather than dropped;
- out of scope by its own definition (for example, an examination requirement for a treatment note): not required,
  listed in the report with the reason;
- excluded by an approved, verified review: exported with that status and the reviewer's decision;
- superseded: not required, listed in the report.
Fields the candidate has no place for are listed in the report as unsupported mappings; nothing is dropped silently.
"""

import re

from ..views import definitions

ADAPTER_VERSION = "0.1.0"
SUPPORTED_REQUIRES = ("type", "measure_name", "context")
DIMENSIONS = (("condition", "conditions"), ("pathway", "pathways"), ("document_type", "document_types"),
              ("assessment_scope", "assessment_scopes"))


def _match(value: str | None, allowed) -> str:
    if allowed is None:
        return "pending"
    if "*" in allowed:
        return "yes"
    if value is None:
        return "pending"
    v = value.lower()
    return "yes" if any(a.lower() == v or re.search(rf"\b{re.escape(a.lower())}\b", v) for a in allowed) else "no"


def applicability(item: dict, context: dict) -> tuple[str, list[str]]:
    a = item.get("applicability") or {}
    results, reasons = [], []
    for ctx_key, item_key in DIMENSIONS:
        r = _match(context.get(ctx_key), a.get(item_key))
        results.append(r)
        if r == "no":
            reasons.append(f"{ctx_key} {context.get(ctx_key)!r} is not in {a.get(item_key)}")
        elif r == "pending":
            reasons.append(f"{item_key} not stated" if a.get(item_key) is None else f"no {ctx_key} given")
    if "no" in results:
        return "out_of_scope", reasons
    return ("pending", reasons) if "pending" in results else ("in_scope", [])


def _scope_matches(scope: dict, context: dict) -> bool:
    return all(str(context.get(k, "")).lower() == str(v).lower() for k, v in scope.items())


def to_validation_fragment(snapshot: dict, context: dict) -> dict:
    defs = definitions(snapshot)
    proposals = {p["proposal_id"]: p for p in snapshot["proposals"]}
    decisions = {d["proposal_id"]: d for d in snapshot["decisions"]}
    checklist, required = [], []
    report = {"unsupported_mappings": [], "applicability_pending": [], "out_of_scope": [], "superseded": [],
              "excluded_by_review": [], "pending_review": []}
    for item in defs["items"]:
        iid, status = item["item_id"], item["status"]
        if status == "superseded":
            report["superseded"].append({"item_id": iid, "superseded_by": item["superseded_by"]})
            continue
        unsupported = [f for f in ("pathways", "document_types", "assessment_scopes")
                       if (item.get("applicability") or {}).get(f) is not None]
        unsupported += [f for f in ("source_refs", "cross_references", "explanation") if item.get(f)]
        expectation = item.get("evidence_expectation") or {}
        unsupported += [f"evidence_expectation.{k}" for k in sorted(expectation) if k not in SUPPORTED_REQUIRES]
        if unsupported:
            report["unsupported_mappings"].append({"item_id": iid, "fields": unsupported,
                                                   "note": "No field for these in the candidate's checklist item; "
                                                           "kept in the catalog export only."})
        scoped = [s for s in item["scoped_exclusions"] if _scope_matches(s["scope"], context)]
        if status in ("omitted", "merged", "not_applicable") or scoped:
            pid = scoped[0]["proposal_id"] if scoped else next(
                p for p, d in decisions.items() if proposals[p]["item_id"] == iid and d["decision"] == "approve")
            p, d = proposals[pid], decisions[pid]
            entry = {"item_id": iid, "condition": context.get("condition"),
                     "status": {"omit": "omitted", "merge": "merged", "not_applicable": "not_applicable"}[p["kind"]],
                     "basis": p["reason"],
                     "decision": {"independent": True, "reviewer": d["reviewer_ref"], "reviewed_at": d["signed_at"],
                                  "reason": d["reason"]}}
            if p["kind"] == "merge":
                entry["merged_into"] = p["merge_into"]
            checklist.append(entry)
            required.append(iid)
            report["excluded_by_review"].append({"item_id": iid, "proposal_id": pid})
            continue
        scope, reasons = applicability(item, context)
        if scope == "out_of_scope":
            report["out_of_scope"].append({"item_id": iid, "reasons": reasons})
            continue
        entry = {"item_id": iid, "condition": context.get("condition"), "status": "review_pending",
                 "finding_ids": []}
        requires = {k: expectation[k] for k in SUPPORTED_REQUIRES if k in expectation}
        if requires:
            entry["requires"] = requires
        checklist.append(entry)
        required.append(iid)
        if scope == "pending":
            report["applicability_pending"].append({"item_id": iid, "reasons": reasons})
        if status == "pending_review":
            report["pending_review"].append({"item_id": iid})
    return {"adapter": "requirements_catalog -> evidence_validation candidate", "adapter_version": ADAPTER_VERSION,
            "compatibility": "unreviewed: shape only, pending Atlas's interface review",
            "catalog_id": defs["catalog_id"], "catalog_version": defs["catalog_version"],
            "snapshot_sha256": defs["snapshot_sha256"], "context": context,
            "fragment": {"checklist": checklist, "required_items": required}, "report": report}
