"""Measures per run, comparison of compatible runs, and the per-finding view the viewer shows.

Rules kept here:
- Time, completion, factual acceptance, and source-reference accuracy are separate measures, each with its own
  numerator and denominator.
- A run's denominators come from its own scope (16 questions, 3 records, or N software tests) and are never pooled
  across scopes.
- Only an independent reviewer's finding counts toward factual acceptance or reference accuracy. Automatic checks
  (valid JSON, an exact quote) are reported separately and never imply correctness.
- Anything without a review is "not reviewed"; an incomplete output stays incomplete.
"""

from .bundle import SCOPES, Bundle

CONTEXT_LINES = 2


def _latest_review(item: dict) -> dict | None:
    reviews = item.get("reviews") or []
    return sorted(reviews, key=lambda r: r.get("reviewed_at") or "")[-1] if reviews else None


def _frac(n: int, d: int) -> dict:
    return {"numerator": n, "denominator": d, "display": f"{n} of {d}" if d else "none"}


def measures(b: Bundle) -> dict:
    run = b.run
    kind = (run.get("scope") or {}).get("kind")
    items = b.data.get("items") or []
    out = {"bundle": b.name, "run_id": run.get("run_id"), "model": run.get("model"), "scope_kind": kind,
           "scope_label": SCOPES.get(kind, {}).get("label", "Unknown scope"),
           "run_status": (run.get("completion") or {}).get("status"),
           "time": {"run_seconds": (run.get("completion") or {}).get("duration_seconds"),
                    "item_seconds_total": round(sum((i.get("response") or {}).get("duration_seconds") or
                                                    i.get("duration_seconds") or 0 for i in items), 3)}}
    if kind == "offline_software_test":
        ran = [i for i in items if i.get("outcome") in ("pass", "fail", "error")]
        out["completion"] = _frac(len(ran), len(items))
        out["tests_passed"] = _frac(sum(i.get("outcome") == "pass" for i in items), len(ran))
        out["skipped"] = sum(i.get("outcome") == "skip" for i in items)
        return out
    complete = sum((i.get("response") or {}).get("completion") == "complete" for i in items)
    out["completion"] = _frac(complete, len(items))
    counts = {"accepted": 0, "rejected": 0, "omitted": 0, "not_reviewed": 0}
    refs = {"correct": 0, "incorrect": 0}
    auto = {"pass": 0, "fail": 0}
    unreviewed_items = 0
    for item in items:
        review = _latest_review(item)
        findings = (review or {}).get("findings") or []
        if review is None:
            unreviewed_items += 1
        decided = {f.get("fact_id"): f.get("status") for f in findings if f.get("kind") == "fact"}
        for fact in (item.get("expected") or {}).get("facts") or []:
            status = decided.get(fact.get("fact_id"))
            counts[status if status in counts else "not_reviewed"] += 1
        for f in findings:
            if f.get("kind") == "reference" and f.get("status") in refs:
                refs[f["status"]] += 1
        for c in (item.get("auto_validation") or {}).get("checks") or []:
            if c.get("result") in auto:
                auto[c["result"]] += 1
    reviewed_facts = counts["accepted"] + counts["rejected"] + counts["omitted"]
    out["factual_acceptance"] = {**_frac(counts["accepted"], reviewed_facts), "rejected": counts["rejected"],
                                 "omitted": counts["omitted"], "not_reviewed": counts["not_reviewed"]}
    out["reference_accuracy"] = {**_frac(refs["correct"], refs["correct"] + refs["incorrect"]),
                                 "items_not_reviewed": unreviewed_items}
    out["automatic_checks"] = {**auto, "note": "Format and quotation checks only; not factual acceptance."}
    return out


def compatibility_key(b: Bundle) -> tuple:
    run = b.run
    task = run.get("task") or {}
    return ((run.get("scope") or {}).get("kind"), task.get("task_id"), task.get("task_version"),
            tuple(sorted(i.get("item_id", "") for i in b.data.get("items") or [])))


def compare(bundles: list[Bundle]) -> dict:
    """Groups of compatible runs (same scope, task, task version, and items), and why other runs are not compared."""
    groups: dict[tuple, list[Bundle]] = {}
    for b in bundles:
        groups.setdefault(compatibility_key(b), []).append(b)
    out = []
    for key, members in groups.items():
        out.append({"scope_kind": key[0], "scope_label": SCOPES.get(key[0], {}).get("label", "Unknown scope"),
                    "task_id": key[1], "task_version": key[2], "item_count": len(key[3]),
                    "runs": [measures(b) for b in members]})
    notes = []
    keys = list(groups)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            reasons = []
            if a[0] != b[0]:
                reasons.append(f"different scopes ({a[0]} vs {b[0]}); their denominators are never combined")
            if a[1] != b[1]:
                reasons.append(f"different tasks ({a[1]} vs {b[1]})")
            elif a[2] != b[2]:
                reasons.append(f"different task versions ({a[2]} vs {b[2]})")
            if a[0] == b[0] and a[3] != b[3]:
                reasons.append("different item sets")
            ra = [m.name for m in groups[a]]
            rb = [m.name for m in groups[b]]
            notes.append({"runs_a": ra, "runs_b": rb, "reasons": reasons})
    return {"groups": sorted(out, key=lambda g: (str(g["scope_kind"]), str(g["task_id"]), str(g["task_version"]))),
            "not_compared": notes}


def _excerpt(b: Bundle, ref: dict | None) -> dict:
    if not ref:
        return {"status": "no_reference", "lines": []}
    s = b.sources.get(ref.get("source_id"))
    base = {"source_id": ref.get("source_id"), "page": ref.get("page"), "line_start": ref.get("line_start"),
            "line_end": ref.get("line_end") or ref.get("line_start")}
    if s is None:
        return {**base, "status": "unknown_source", "lines": []}
    base.update({"document": s.document, "source_status": s.status, "recorded_sha256": s.recorded_sha256,
                 "current_sha256": s.current_sha256, "origin": s.origin})
    if s.status == "missing":
        return {**base, "status": "source_missing", "lines": []}
    page, start, end = base["page"] or 0, base["line_start"] or 0, base["line_end"] or 0
    if s.lines(page, start, end) is None:
        return {**base, "status": "reference_broken", "lines": []}
    rows = s.pages[page - 1]
    lo, hi = max(1, start - CONTEXT_LINES), min(len(rows), end + CONTEXT_LINES)
    return {**base, "status": "ok" if s.status == "ok" else "stale",
            "lines": [{"line": n, "text": rows[n - 1], "cited": start <= n <= end} for n in range(lo, hi + 1)]}


def _segments(raw: str | None, finding: dict | None) -> dict:
    if raw is None:
        return {"status": "missing", "segments": []}
    if finding and finding.get("status") == "omitted":
        return {"status": "omission", "segments": [{"text": raw, "mark": False}],
                "note": "Omission: the output has no text for this fact, so nothing in it is highlighted."}
    span = (finding or {}).get("output_span")
    if span and 0 <= span.get("start", -1) < span.get("end", -1) <= len(raw):
        s, e = span["start"], span["end"]
        return {"status": "span", "segments": [{"text": raw[:s], "mark": False}, {"text": raw[s:e], "mark": True},
                                               {"text": raw[e:], "mark": False}]}
    quote = (finding or {}).get("actual_quote")
    if quote and quote in raw:
        s = raw.index(quote)
        return {"status": "quote", "segments": [{"text": raw[:s], "mark": False},
                                                {"text": quote, "mark": True},
                                                {"text": raw[s + len(quote):], "mark": False}]}
    note = "The finding's output location is outside the raw output." if span or quote else None
    return {"status": "unlocated" if note else "whole", "segments": [{"text": raw, "mark": False}], "note": note}


def entries(bundles: list[Bundle]) -> list[dict]:
    """One selectable entry per reviewer finding, per unreviewed fact, and per software test."""
    out = []
    for b in bundles:
        run = b.run
        kind = (run.get("scope") or {}).get("kind")
        common = {"bundle": b.name, "run_id": run.get("run_id"), "model": run.get("model"), "scope_kind": kind,
                  "scope_label": SCOPES.get(kind, {}).get("label", "Unknown scope"),
                  "task": run.get("task"), "settings": run.get("settings")}
        for item in b.data.get("items") or []:
            iid = item.get("item_id")
            problems = [p.to_dict() for p in b.problems if p.item_id == iid]
            if kind == "offline_software_test":
                out.append({**common, "entry_id": f"{b.name}::{iid}", "item_id": iid, "kind": "test",
                            "status": item.get("outcome"), "title": item.get("test_name") or iid,
                            "explanation": item.get("message"),
                            "output": _segments(item.get("log"), None), "problems": problems})
                continue
            resp = item.get("response") or {}
            facts = {f.get("fact_id"): f for f in (item.get("expected") or {}).get("facts") or []}
            review = _latest_review(item)
            shared = {**common, "item_id": iid, "question": item.get("question"),
                      "completion": resp.get("completion"), "raw_sha256": resp.get("raw_sha256"),
                      "auto_checks": (item.get("auto_validation") or {}).get("checks") or [],
                      "derived": item.get("derived") or [], "problems": problems,
                      "review_count": len(item.get("reviews") or [])}
            seen = set()
            for f in (review or {}).get("findings") or []:
                fact = facts.get(f.get("fact_id"), {})
                seen.add(f.get("fact_id"))
                out.append({**shared, "entry_id": f"{b.name}::{iid}::{f.get('finding_id')}",
                            "finding_id": f.get("finding_id"), "kind": f.get("kind"), "status": f.get("status"),
                            "title": fact.get("statement") or f.get("expected") or f.get("finding_id"),
                            "expected": f.get("expected") or fact.get("statement"), "actual": f.get("actual"),
                            "explanation": f.get("explanation"), "reviewer": review.get("reviewer"),
                            "reviewed_at": review.get("reviewed_at"),
                            "source": _excerpt(b, f.get("source_ref") or fact.get("source_ref")),
                            "output": _segments(resp.get("raw_output"), f)})
            for fid, fact in facts.items():
                if fid not in seen:
                    out.append({**shared, "entry_id": f"{b.name}::{iid}::{fid}", "finding_id": None, "kind": "fact",
                                "status": "not_reviewed", "title": fact.get("statement") or fid,
                                "expected": fact.get("statement"), "actual": None,
                                "explanation": "No independent review is recorded for this fact.",
                                "reviewer": None, "reviewed_at": None,
                                "source": _excerpt(b, fact.get("source_ref")),
                                "output": _segments(resp.get("raw_output"), None)})
    return out
