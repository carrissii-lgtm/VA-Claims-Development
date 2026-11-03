"""Turn the vaclaims authority inventory (python -m vaclaims citations --format json) into a catalog inventory.

These are the authorities the toolkit cites, not checklist requirements, so each entry arrives with no requirement
text, no explanation, and no applicability; those stay unresolved for a person to supply. Nothing is filled in:
URLs, revision and effective dates, and currency are left empty unless given. Court cases are kept, but their source
type ("case_law") is not one of the catalog's four types and is reported as unsupported. The inventory's size does
not establish complete regulatory coverage.
"""

INVENTORY_ID = "vaclaims-authorities"


def from_citations(doc: dict, accessed_at: str | None = None, cache_path: str | None = "data/govinfo/ECFR-title38.xml",
                   cache_sha256: str | None = None, revision_date: str | None = None) -> dict:
    sources, entries = [], []
    for c in doc.get("citations", []):
        if c["kind"] == "regulation":
            sid = f"38-CFR-{c['cite']}"
            sources.append({"source_id": sid, "source_type": "regulation", "citation": f"38 C.F.R. § {c['cite']}",
                            "section": c["cite"], "url": None, "revision_date": revision_date,
                            "effective_date": None, "accessed_at": accessed_at, "origin": "cached",
                            "cache_path": cache_path, "sha256": cache_sha256, "currency": None,
                            "historical_applicability": None})
        else:
            sid = f"case-{c['cite'].split(',')[0].replace(' ', '-')}"
            sources.append({"source_id": sid, "source_type": "case_law", "citation": c["cite"], "section": None,
                            "url": None, "revision_date": None, "effective_date": None, "accessed_at": accessed_at,
                            "origin": None, "cache_path": None, "sha256": None, "currency": None,
                            "historical_applicability": None})
        entries.append({"id": f"authority:{c['cite']}", "title": c.get("heading") or c.get("holding") or None,
                        "requirement": None, "explanation": None, "source_refs": [{"source_id": sid,
                                                                                   "section": c["cite"]}],
                        "applicability": None, "vaclaims_status": c.get("status"),
                        "vaclaims_modules": c.get("modules", [])})
    return {"inventory_format": "requirements-inventory/1.0", "inventory_id": INVENTORY_ID,
            "description": "Authorities cited by the vaclaims toolkit (regulations and cases), imported as-is.",
            "sources": sources, "entries": entries}
