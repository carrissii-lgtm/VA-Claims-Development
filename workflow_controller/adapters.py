"""Versioned mock adapters for the existing evidence validator and requirements catalogue. They stand in for those
components' interfaces only; they do not replace them, and nothing here imports or changes them.

Mock evidence validator: format and quotation checks on parsed findings. Passing is not acceptance.
Mock requirements catalogue: checklist items by document type, with unresolved issues and unsupported mappings kept
verbatim. A catalogue "out of scope" label becomes a proposed exclusion that still needs an independent review;
examination requirements are not applied to treatment notes.
"""

from .contracts import CATALOG_ADAPTER, VALIDATOR_ADAPTER, read_json

REQUIRED_FIELDS = ("finding_id", "field", "value", "document_id", "page", "line", "quote")


def validate_findings(parsed: dict, docs: dict[str, dict]) -> dict:
    results, unresolved = [], []
    for f in parsed.get("findings") or []:
        checks = []
        missing = [k for k in REQUIRED_FIELDS if f.get(k) in (None, "")]
        checks.append({"check": "fields_present", "result": "fail" if missing else "pass",
                       "detail": f"missing {missing}" if missing else ""})
        doc = docs.get(f.get("document_id"))
        if doc is None:
            checks.append({"check": "record_supplied", "result": "fail",
                           "detail": f"{f.get('document_id')!r} was not supplied; the finding cannot be checked."})
            unresolved.append({"finding_id": f.get("finding_id"), "issue": "record_not_supplied",
                               "detail": f"Cites {f.get('document_id')!r}, which is not among the supplied records."})
        else:
            checks.append({"check": "record_supplied", "result": "pass", "detail": ""})
            line = next((x["text"] for u in doc["units"].values() for x in u["lines"]
                         if x["page"] == f.get("page") and x["line"] == f.get("line")), None)
            exact = line is not None and str(f.get("quote", "")) in line
            checks.append({"check": "quote_exact", "result": "pass" if exact else "fail",
                           "detail": "" if exact else "The quote is not on the cited page and line."})
            if exact:
                in_quote = str(f.get("value")) in str(f.get("quote"))
                checks.append({"check": "value_in_quote", "result": "pass" if in_quote else "fail", "detail": ""})
        results.append({"finding_id": f.get("finding_id"), "checks": checks,
                        "result": "issues" if any(c["result"] == "fail" for c in checks) else "no_issues_found"})
    return {"adapter": VALIDATOR_ADAPTER, "results": results, "unresolved": unresolved,
            "notice": "Format and quotation checks only. Passing them does not mean a finding is correct or "
                      "accepted; only an independent review accepts a finding."}


def checklist(catalog_path, docs: dict[str, dict]) -> dict:
    cat = read_json(catalog_path)
    entries = []
    for doc_id in sorted(docs):
        dtype = docs[doc_id]["document_type"]
        for item in cat.get("items", []):
            applies = (item.get("applicability") or {}).get("document_types")
            if applies is None:
                status, why = "applicability_unresolved", "The catalogue does not say which documents this applies to."
            elif dtype not in applies and "*" not in applies:
                status, why = "not_applicable_by_definition", f"Defined for {applies}, not {dtype}."
            elif item.get("catalog_status") == "out_of_scope":
                status, why = "proposed_exclusion_pending_review", ("The catalogue labels this out of scope; that "
                                                                    "label is a proposal, not approval to exclude it.")
            else:
                status, why = "open", "Applies to this document; evidence not yet checked."
            entries.append({"entry_id": f"{doc_id}::{item['item_id']}", "document_id": doc_id,
                            "document_type": dtype, "item_id": item["item_id"],
                            "requirement": item.get("requirement"), "status": status, "reason": why,
                            "unresolved": item.get("unresolved", []),
                            # The catalogue's own decision is kept as evidence; it is not this controller's approval.
                            "catalog_decision_evidence": item.get("catalog_decision"),
                            "unsupported_mappings": item.get("unsupported_mappings", [])})
    return {"adapter": CATALOG_ADAPTER, "catalog_id": cat.get("catalog_id"),
            "catalog_version": cat.get("catalog_version"), "entries": entries,
            "catalog_unresolved": cat.get("unresolved", []),
            "notice": "Catalogue labels are inputs. Exclusions need an independent review before they take effect."}
