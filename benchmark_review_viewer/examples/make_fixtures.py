"""Write the fictional review bundles in bundles/ and the demo report. Hashes are computed here, never typed.
Run from the repository root: python -m benchmark_review_viewer.examples.make_fixtures

Bundles:
- baseline_model_a.json, baseline_model_b.json: compatible sixteen-question baselines (same task and version).
- baseline_model_a_old_task.json: the same questions under an older task version (not compared with the others).
- diagnostic_three_records.json: a three-record diagnostic (its own denominators).
- software_tests.json: offline software tests (pass/fail; no factual measures).
- broken_references.json: a missing source file, a stale source hash, broken references, an altered output, and an
  omission that wrongly quotes the output.
Everything is fictional and marked (sample).
"""

import copy
import hashlib
import json
from pathlib import Path

from ..bundle import text_hash
from ..render import render
from ..bundle import load

HERE = Path(__file__).resolve().parent
BUNDLES = HERE / "bundles"
SOURCES = HERE / "sources"
NOW = "2026-11-03T12:00:00+00:00"

PAGE1 = [
    "SAMPLE FOR TESTING ONLY - fictional clinic record for Pat Example (sample).",
    "Visit date: 2025-03-14.",
    "Chief complaint: right shoulder pain for six months.",
    "Range of motion: right shoulder abduction 0 to 120 degrees.",
    "Pain began at 90 degrees of abduction.",
    "After three repetitions, abduction was 0 to 100 degrees.",
    "Flare-ups reported twice a month, lasting two days.",
    "Medication: naproxen 500 mg twice daily.",
    "Imaging: MRI of the right shoulder recommended if no improvement.",
    "Assessment: right rotator cuff tendinopathy.",
]
PAGE2 = [
    "Work: missed four days of work in February 2025.",
    "Sleep: wakes twice nightly from shoulder pain.",
    "Left shoulder: normal range of motion.",
    "Follow-up: return in six weeks.",
    "Signed: Clinician Example, NP (sample).",
]
RECORD_A = {"source_id": "REC-A", "document": "Fictional clinic record A (sample)",
            "pages": [{"page": 1, "lines": PAGE1}, {"page": 2, "lines": PAGE2}]}
RECORD_A["sha256"] = text_hash("\f".join("\n".join(p["lines"]) for p in RECORD_A["pages"]))


def ref(page, start, end=None):
    return {"source_id": "REC-A", "page": page, "line_start": start, "line_end": end or start}


# (item id, question, fact statement, source ref)
QUESTIONS = [
    ("Q01", "What was the visit date?", "The visit was on 2025-03-14.", ref(1, 2)),
    ("Q02", "What was the chief complaint?", "Right shoulder pain for six months.", ref(1, 3)),
    ("Q03", "What was the initial abduction range?", "Initial abduction was 0 to 120 degrees.", ref(1, 4)),
    ("Q04", "Where did pain begin?", "Pain began at 90 degrees of abduction.", ref(1, 5)),
    ("Q05", "What was the range after repetitions?", "After three repetitions abduction was 0 to 100 degrees.",
     ref(1, 6)),
    ("Q06", "How often are flare-ups?", "Flare-ups twice a month.", ref(1, 7)),
    ("Q07", "What medication and dose?", "Naproxen 500 mg twice daily.", ref(1, 8)),
    ("Q08", "What is the imaging status?", "An MRI is recommended only if there is no improvement; it was not done.",
     ref(1, 9)),
    ("Q09", "What was the assessment?", "Right rotator cuff tendinopathy.", ref(1, 10)),
    ("Q10", "How much work was missed?", "Four days of work in February 2025.", ref(2, 1)),
    ("Q11", "How is sleep affected?", "Wakes twice nightly from shoulder pain.", ref(2, 2)),
    ("Q12", "What is recorded about the left shoulder?", "The left shoulder has normal range of motion.", ref(2, 3)),
    ("Q13", "When is follow-up?", "Return in six weeks.", ref(2, 4)),
    ("Q14", "Who signed the record?", "Clinician Example, NP.", ref(2, 5)),
    ("Q15", "Which shoulder is affected?", "The right shoulder.", ref(1, 3)),
    ("Q16", "How long do flare-ups last?", "Two days.", ref(1, 7)),
]

SCRIPT_LIKE = ('{"answer": "<script>window.__pwned = true;</script><img src=x onerror=\\"window.__pwned=true\\">'
               'Clinician Example, NP", "source": "p2 L5"}')

ANSWERS_A = {
    "Q01": '{"answer": "2025-03-14", "source": "p1 L2"}',
    "Q02": '{"answer": "Right shoulder pain for six months", "source": "p1 L3"}',
    "Q03": '{"answer": "0 to 100 degrees", "source": "p1 L6"}',
    "Q04": '{"answer": "Pain began at 90 degrees", "source": "p1 L5"}',
    "Q05": '{"answer": "Range of motion was measured.", "source": "p1 L4"}',
    "Q06": '{"answer": "Twice a month", "source": "p1 L7"}',
    "Q07": '{"answer": "naproxen 500 mg tw',
    "Q08": '{"answer": "MRI of the right shoulder was completed", "source": "p1 L9"}',
    "Q09": '{"answer": "Right rotator cuff tendinopathy", "source": "p1 L10"}',
    "Q10": '{"answer": "Four days in February 2025", "source": "p2 L1"}',
    "Q11": '{"answer": "Wakes twice nightly", "source": "p2 L2"}',
    "Q12": '{"answer": "The right shoulder has normal range of motion", "source": "p2 L3"}',
    "Q13": '{"answer": "Return in six weeks", "source": "p1 L4"}',
    "Q14": SCRIPT_LIKE,
    "Q15": '{"answer": "Right", "source": "p1 L3"}',
    "Q16": '{"answer": "Two days", "source": "p1 L7"}',
}


def span(raw, text):
    s = raw.index(text)
    return {"start": s, "end": s + len(text)}


def fact_finding(n, fid, status, expected, explanation, raw=None, quote=None, actual=None):
    f = {"finding_id": f"F{n}", "kind": "fact", "fact_id": fid, "status": status, "expected": expected,
         "actual": actual if actual is not None else quote, "explanation": explanation}
    if quote and raw is not None:
        f["actual_quote"] = quote
        f["output_span"] = span(raw, quote)
    return f


def ref_finding(n, status, source_ref, explanation, raw, quote):
    return {"finding_id": f"R{n}", "kind": "reference", "status": status, "source_ref": source_ref,
            "expected": f"Page {source_ref['page']} line {source_ref['line_start']}", "actual": quote,
            "actual_quote": quote, "output_span": span(raw, quote), "explanation": explanation}


def item(qid, question, fact, sref, raw, completion="complete", reviews=None, checks=None, derived=None, secs=1.2):
    return {"item_id": qid, "question": question,
            "expected": {"facts": [{"fact_id": f"{qid}-fact", "statement": fact, "source_ref": sref}]},
            "response": {"raw_output": raw, "raw_sha256": text_hash(raw), "completion": completion,
                         "format": "json", "duration_seconds": secs},
            "auto_validation": {"checks": checks or []}, "reviews": reviews or [], "derived": derived or []}


def json_check(raw):
    try:
        json.loads(raw)
        return {"check_id": "json_valid", "result": "pass", "detail": "The output parses as JSON."}
    except json.JSONDecodeError:
        return {"check_id": "json_valid", "result": "fail", "detail": "The output is not valid JSON."}


def review(reviewer, findings):
    return [{"reviewer": reviewer, "reviewed_at": "2026-11-02", "findings": findings}]


def baseline_a(task_version="2026.10", run_id="baseline-A-001"):
    items = []
    reviewer = "Reviewer One (sample)"
    for qid, question, fact, sref in QUESTIONS:
        raw = ANSWERS_A[qid]
        fid = f"{qid}-fact"
        checks = [json_check(raw)]
        if qid == "Q03":
            f = [fact_finding(1, fid, "rejected", fact, "Gave the value after three repetitions (line 6) as the "
                              "initial range; the initial range is on line 4.", raw, "0 to 100 degrees"),
                 ref_finding(1, "incorrect", ref(1, 6), "Cites line 6; the initial range is on line 4.", raw,
                             '"source": "p1 L6"')]
        elif qid == "Q05":
            f = [fact_finding(1, fid, "omitted", fact, "The answer does not report the post-repetition range at all.",
                              actual=None)]
        elif qid == "Q07":
            f = [fact_finding(1, fid, "rejected", fact, "The output stops before the dosing frequency; an incomplete "
                              "answer is not accepted.", raw, "naproxen 500 mg tw")]
        elif qid == "Q08":
            checks.append({"check_id": "quote_exact", "result": "pass",
                           "detail": "'MRI of the right shoulder' appears verbatim in the source."})
            f = [fact_finding(1, fid, "rejected", fact, "Valid JSON and an exact quote, but the record says the MRI "
                              "is recommended only if there is no improvement, not that it was done.", raw,
                              "MRI of the right shoulder was completed")]
        elif qid == "Q09":
            f = None  # never reviewed
        elif qid == "Q12":
            checks.append({"check_id": "quote_exact", "result": "pass",
                           "detail": "'normal range of motion' appears verbatim in the source."})
            f = [fact_finding(1, fid, "rejected", fact, "The record says the LEFT shoulder is normal; the answer "
                              "assigns it to the right shoulder.", raw,
                              "The right shoulder has normal range of motion")]
        elif qid == "Q13":
            f = [fact_finding(1, fid, "accepted", fact, "Correct answer.", raw, "Return in six weeks"),
                 ref_finding(1, "incorrect", ref(1, 4), "Cites page 1 line 4; the follow-up is on page 2 line 4.",
                             raw, '"source": "p1 L4"')]
        elif qid == "Q14":
            f = [fact_finding(1, fid, "accepted", fact, "The name is correct. The output also contains markup and "
                              "script-like text, which the viewer shows as text.", raw, "Clinician Example, NP")]
        elif qid == "Q16":
            f = [ref_finding(1, "correct", ref(1, 7), "Correct line.", raw, '"source": "p1 L7"')]  # fact undecided
        else:
            quote = json.loads(raw)["answer"]
            f = [fact_finding(1, fid, "accepted", fact, "Matches the record.", raw, quote)]
            src = json.loads(raw)["source"]
            f.append(ref_finding(1, "correct", sref, "Correct line.", raw, f'"source": "{src}"'))
        derived = []
        if qid == "Q06":
            derived = [{"observation": "Normalized frequency: 2 per month (derived, not model text).",
                        "derived_from": span(raw, "Twice a month")}]
        items.append(item(qid, question, fact, sref, raw, "truncated" if qid == "Q07" else "complete",
                          review(reviewer, f) if f else None, checks, derived))
    return {"bundle_format": "benchmark-review-bundle/1.0", "bundle_id": run_id,
            "run": {"run_id": run_id, "model": {"name": "sample-model-alpha", "version": "1.0 (fictional)"},
                    "task": {"task_id": "shoulder-record-extraction", "task_version": task_version},
                    "settings": {"temperature": 0, "max_output_tokens": 256, "prompt_version": "p3"},
                    "scope": {"kind": "baseline_16q", "label": "Sixteen-question baseline (sample)"},
                    "completion": {"status": "complete", "started_at": "2026-11-01T10:00:00Z",
                                   "finished_at": "2026-11-01T10:00:21Z", "duration_seconds": 21.0}},
            "sources": [RECORD_A], "items": items}


def baseline_b():
    b = baseline_a(run_id="baseline-B-001")
    b["run"]["model"] = {"name": "sample-model-beta", "version": "2.1 (fictional)"}
    b["run"]["completion"].update({"finished_at": "2026-11-01T11:00:34Z", "duration_seconds": 34.0})
    fixes = {"Q03": '{"answer": "0 to 120 degrees", "source": "p1 L4"}',
             "Q05": '{"answer": "0 to 100 degrees after three repetitions", "source": "p1 L6"}',
             "Q07": '{"answer": "Naproxen 500 mg twice daily", "source": "p1 L8"}',
             "Q08": '{"answer": "MRI recommended only if no improvement", "source": "p1 L9"}',
             "Q10": '{"answer": "Five days in February 2025", "source": "p2 L1"}',
             "Q12": '{"answer": "Left shoulder normal range of motion", "source": "p2 L3"}',
             "Q14": '{"answer": "Clinician Example, NP", "source": "p2 L5"}'}
    for it in b["items"]:
        qid = it["item_id"]
        raw = fixes.get(qid, it["response"]["raw_output"])
        it["response"].update({"raw_output": raw, "raw_sha256": text_hash(raw), "completion": "complete",
                               "duration_seconds": 2.1})
        it["auto_validation"]["checks"] = [json_check(raw)]
        it["derived"] = []
        fid, fact = f"{qid}-fact", it["expected"]["facts"][0]["statement"]
        sref = it["expected"]["facts"][0]["source_ref"]
        if qid == "Q16":
            it["reviews"] = []  # not reviewed
            continue
        answer = json.loads(raw)["answer"]
        src = json.loads(raw)["source"]
        status = "rejected" if qid == "Q10" else "accepted"
        expl = "The record says four days." if qid == "Q10" else "Matches the record."
        it["reviews"] = review("Reviewer Two (sample)", [
            fact_finding(1, fid, status, fact, expl, raw, answer),
            ref_finding(1, "correct", sref, "Correct line.", raw, f'"source": "{src}"')])
    return b


def diagnostic():
    rec_b = (SOURCES / "fictional_record_B.txt").read_bytes()
    rec_c = {"source_id": "REC-C", "document": "Fictional record C (sample)",
             "pages": [{"page": 1, "lines": ["SAMPLE - fictional record C.", "Diagnosis: tinnitus, bilateral.",
                                             "Onset reported in 2019."]}]}
    rec_c["sha256"] = text_hash("\n".join(rec_c["pages"][0]["lines"]))
    raw1 = '{"diagnosis": "right rotator cuff tendinopathy"}'
    raw2 = '{"diagnosis": "lumbar strain"}'
    raw3 = '{"diagnosis": "tinnitus", "onset": "20'
    items = [
        item("R1", "Record A: diagnosis?", "Right rotator cuff tendinopathy.", ref(1, 10), raw1,
             reviews=review("Reviewer One (sample)", [fact_finding(1, "R1-fact", "accepted", "Right rotator cuff "
                                                                   "tendinopathy.", "Correct.", raw1,
                                                                   "right rotator cuff tendinopathy")]),
             checks=[json_check(raw1)]),
        item("R2", "Record B: diagnosis and side?", "Lumbar strain with left-sided radiating pain.",
             {"source_id": "REC-B", "page": 1, "line_start": 3}, raw2,
             reviews=review("Reviewer One (sample)", [
                 fact_finding(1, "R2-fact", "omitted", "Lumbar strain with left-sided radiating pain.",
                              "The diagnosis is given but the left-sided radiating pain is left out.")]),
             checks=[json_check(raw2)]),
        item("R3", "Record C: diagnosis and onset?", "Tinnitus, bilateral, onset 2019.",
             {"source_id": "REC-C", "page": 1, "line_start": 2, "line_end": 3}, raw3, completion="timeout",
             checks=[json_check(raw3)]),
    ]
    return {"bundle_format": "benchmark-review-bundle/1.0", "bundle_id": "diagnostic-001",
            "run": {"run_id": "diagnostic-001", "model": {"name": "sample-model-alpha", "version": "1.0 (fictional)"},
                    "task": {"task_id": "diagnosis-extraction", "task_version": "2026.10"},
                    "settings": {"temperature": 0, "max_output_tokens": 64},
                    "scope": {"kind": "diagnostic_3record", "label": "Three-record diagnostic (sample)"},
                    "completion": {"status": "partial", "started_at": "2026-11-01T12:00:00Z",
                                   "finished_at": "2026-11-01T12:01:30Z", "duration_seconds": 90.0}},
            "sources": [RECORD_A, {"source_id": "REC-B", "document": "Fictional record B (sample)",
                                   "path": "../sources/fictional_record_B.txt",
                                   "sha256": hashlib.sha256(rec_b).hexdigest()}, rec_c],
            "items": items}


def software_tests():
    tests = [("T1", "test_parser_reads_pages", "pass", None), ("T2", "test_quote_exact", "pass", None),
             ("T3", "test_side_mismatch", "fail", "AssertionError: expected side_mismatch, got []"),
             ("T4", "test_dates", "pass", None), ("T5", "test_unicode_quotes", "skip", "Skipped: locale missing"),
             ("T6", "test_truncated_json", "error", "Traceback (most recent call last): ValueError: <unterminated>")]
    return {"bundle_format": "benchmark-review-bundle/1.0", "bundle_id": "software-tests-001",
            "run": {"run_id": "software-tests-001", "model": None,
                    "task": {"task_id": "reader-unit-tests", "task_version": "2026.10"}, "settings": {"offline": True},
                    "scope": {"kind": "offline_software_test", "label": "Offline software tests (sample)"},
                    "completion": {"status": "complete", "duration_seconds": 3.4}},
            "sources": [],
            "items": [{"item_id": i, "test_name": n, "outcome": o, "message": m, "log": m or "ok",
                       "duration_seconds": 0.5} for i, n, o, m in tests]}


def broken():
    b = baseline_a(run_id="broken-001")
    b["items"] = copy.deepcopy(b["items"][:3])
    b["sources"] = [RECORD_A,
                    {"source_id": "REC-MISSING", "document": "A file that is not there (sample)",
                     "path": "../sources/does_not_exist.txt", "sha256": "0" * 64},
                    {"source_id": "REC-B", "document": "Fictional record B, edited after the run (sample)",
                     "path": "../sources/fictional_record_B.txt", "sha256": text_hash("an earlier version")}]
    q1, q2, q3 = b["items"]
    q1["expected"]["facts"][0]["source_ref"] = {"source_id": "REC-A", "page": 1, "line_start": 40}
    q2["reviews"][0]["findings"][0]["fact_id"] = "no-such-fact"
    q2["response"]["raw_output"] += " (edited after the run)"
    q3["reviews"][0]["findings"].append({"finding_id": "F9", "kind": "fact", "fact_id": "Q03-fact",
                                         "status": "omitted", "expected": "x", "actual_quote": "invented quote",
                                         "explanation": "An omission that wrongly quotes the output."})
    return b


def main() -> None:
    BUNDLES.mkdir(exist_ok=True)
    written = {"baseline_model_a.json": baseline_a(), "baseline_model_b.json": baseline_b(),
               "baseline_model_a_old_task.json": baseline_a(task_version="2026.09", run_id="baseline-A-000"),
               "diagnostic_three_records.json": diagnostic(), "software_tests.json": software_tests(),
               "broken_references.json": broken()}
    for name, data in written.items():
        (BUNDLES / name).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    paths = [BUNDLES / n for n in written]
    (HERE / "demo_report.html").write_text(render([load(p) for p in paths], NOW), encoding="utf-8")
    print(f"Wrote {len(written)} bundles and demo_report.html")


if __name__ == "__main__":
    main()
