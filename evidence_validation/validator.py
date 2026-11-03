"""Run every rule over a bundle and build the report (schemas/output.schema.json).

Results per finding:
- "failed": at least one error. Never passed on.
- "rejected": a reviewer rejected it.
- "pending_review": no error found, but a person has not verified it (or a check needs interpretation).
- "verified": no error, no open conflict, and a named reviewer verified it against the current source.
Only "verified" findings should reach an analyzer, chat, or document generator. There is no score.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from . import rules
from .model import SCHEMA_VERSION, VALIDATOR_VERSION, Problem, structure_problems
from .sources import load

NOTICE = ("This report lists defined errors the validator can detect. Passing these checks does not prove a reading "
          "is correct, and the report is not a measure of claim strength. Unknown or unreviewed information is shown "
          "as open, not counted for or against the claim.")


def _result(f: dict, problems: list[Problem], source_sha: str | None) -> tuple[str, list[Problem]]:
    extra = []
    review = f.get("review") or {}
    errors = [p for p in problems if p.severity == "error"]
    conflicts = [p for p in problems if p.severity == "conflict"]
    if review.get("status") == "verified":
        if errors:
            extra.append(Problem("invalid_marked_verified", "error", f"Marked verified, but it has {len(errors)} "
                                 "error(s); verification is blocked.", f["finding_id"]))
        elif conflicts:
            extra.append(Problem("verification_blocked_by_conflict", "conflict", "Marked verified while another "
                                 "finding disagrees; it stays pending until a reviewer resolves the conflict.",
                                 f["finding_id"]))
        if not (review.get("reviewer") and review.get("reviewed_at")):
            extra.append(Problem("review_record_incomplete", "error", "A verification must name the reviewer and the "
                                 "date.", f["finding_id"]))
        if review.get("source_sha256") and source_sha and review["source_sha256"] != source_sha:
            extra.append(Problem("review_outdated", "error", "Verified against an earlier version of the source; review "
                                 "again.", f["finding_id"]))
    if errors or any(p.severity == "error" for p in extra):
        return "failed", extra
    if review.get("status") == "rejected":
        return "rejected", extra
    if review.get("status") == "verified" and not conflicts:
        return "verified", extra
    return "pending_review", extra


def validate(bundle: dict, base_dir: str | Path = ".", now: datetime | None = None) -> dict:
    base = Path(base_dir)
    problems = structure_problems(bundle)
    sources = {s["source_id"]: load(s, base) for s in bundle.get("sources", []) if s.get("source_id")}
    findings = [f for f in bundle.get("findings", []) if f.get("finding_id")]
    problems += rules.source_problems(sources, findings)
    for f in findings:
        cited, found = rules.citation_problems(f, sources)
        problems += cited
        source = sources.get((f.get("citation") or {}).get("source_id"))
        if found:
            problems += rules.support_problems(f, source)
        problems += rules.attribution_problems(f, source if source and source.available else None)
    problems += rules.omitted_favorable_findings(sources, findings)
    problems += rules.conflict_problems(findings, {p.finding_id for p in problems if p.severity == "error"})

    results = {}
    for f in findings:
        own = [p for p in problems if p.finding_id == f["finding_id"] and p.item_id is None]
        source = sources.get((f.get("citation") or {}).get("source_id"))
        status, extra = _result(f, own, source.current_sha256 if source else None)
        problems += extra
        results[f["finding_id"]] = status
    failed = {fid for fid, r in results.items() if r == "failed"}
    problems += rules.checklist_problems(bundle, {f["finding_id"]: f for f in findings}, failed)

    checklist = []
    for item in bundle.get("checklist", []):
        own = [p for p in problems if p.item_id == item.get("item_id")]
        errors = [p for p in own if p.severity == "error"]
        effective = item.get("status")
        if errors and effective in ("not_applicable", "omitted", "merged", "addressed"):
            effective = "review_pending" if effective != "addressed" else "missing"
        checklist.append({"item_id": item.get("item_id"), "recorded_status": item.get("status"),
                          "effective_status": effective,
                          "result": "problem" if errors else "open" if own else "ok",
                          "problems": sorted({p.code for p in own})})
    for iid in bundle.get("required_items", []):
        if iid not in {i.get("item_id") for i in bundle.get("checklist", [])}:
            checklist.append({"item_id": iid, "recorded_status": None, "effective_status": "missing",
                              "result": "problem", "problems": ["checklist_item_missing"]})

    by_code = {}
    for p in problems:
        by_code[p.code] = by_code.get(p.code, 0) + 1
    counts = {k: sum(1 for r in results.values() if r == k) for k in ("verified", "pending_review", "failed", "rejected")}
    return {
        "schema_version": SCHEMA_VERSION,
        "validator_version": VALIDATOR_VERSION,
        "bundle_id": bundle.get("bundle_id"),
        "validated_at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
        "sources": [{"source_id": s.source_id, "name": s.name, "available": s.available, "stale": s.stale,
                     "recorded_sha256": s.recorded_sha256, "current_sha256": s.current_sha256}
                    for s in sources.values()],
        "findings": [{"finding_id": fid, "result": r,
                      "problems": sorted({p.code for p in problems if p.finding_id == fid and p.item_id is None})}
                     for fid, r in results.items()],
        "checklist": checklist,
        "problems": [p.to_dict() for p in problems],
        "summary": {"findings": counts, "problems_by_code": dict(sorted(by_code.items())),
                    "open_checklist_items": sum(1 for c in checklist if c["result"] != "ok")},
        "notice": NOTICE,
    }


def validate_file(path: str | Path, now: datetime | None = None) -> dict:
    path = Path(path)
    return validate(json.loads(path.read_text(encoding="utf-8")), path.parent, now)


def verified_findings(bundle: dict, report: dict) -> list[dict]:
    """The only findings safe to hand to an analyzer, chat, or document generator."""
    ok = {f["finding_id"] for f in report["findings"] if f["result"] == "verified"}
    return [f for f in bundle.get("findings", []) if f.get("finding_id") in ok]
