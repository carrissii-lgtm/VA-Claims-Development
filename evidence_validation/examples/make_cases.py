"""Write the fictional test cases in cases/ from one valid base bundle. Each case changes one thing and records what
the validator must report. Run from anywhere: python evidence_validation/examples/make_cases.py

The expected results were written by hand for each case (see CASES below); the tests check the validator against
them, so a change in behavior shows up as a failing test rather than a silently regenerated expectation.
"""

import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources"
REVIEW = {"status": "verified", "reviewer": "Reviewer A (sample)", "reviewed_at": "2026-11-03"}


def sha(name: str) -> str:
    return hashlib.sha256((SOURCES / name).read_bytes()).hexdigest()


def source(sid, name, kind):
    return {"source_id": sid, "name": name, "path": f"../sources/{name}", "kind": kind, "sha256": sha(name)}


def finding(fid, ftype, condition, side, date, attribution, sid, page, quote, **extra):
    names = {"S1": "ortho_notes.txt", "S2": "va_exam.txt", "S3": "decision_letter.txt", "S4": "ortho_addendum.txt"}
    f = {"finding_id": fid, "type": ftype, "condition": condition, "side": side, "encounter_date": date,
         "attribution": attribution, "citation": {"source_id": sid, "page": page, "quote": quote},
         "review": dict(REVIEW, source_sha256=sha(names[sid]))}
    f.update(extra)
    return f


def flexion(value, context, **extra):
    return {"name": "flexion", "value": value, "units": "degrees", "context": context, **extra}


BASE = {
    "schema_version": "1.0",
    "bundle_id": "sample-alex-left-knee",
    "_note": "Fictional sample for testing; no real person or record.",
    "sources": [source("S1", "ortho_notes.txt", "private_treatment"), source("S2", "va_exam.txt", "va_exam"),
                source("S3", "decision_letter.txt", "decision_letter")],
    "findings": [
        finding("F1", "measurement", "left knee", "left", "2025-12-08", "treating_provider", "S1", 2,
                "left knee flexion 0 to 40 degrees", measure=flexion(40, "initial")),
        finding("F2", "measurement", "left knee", "left", "2025-12-08", "treating_provider", "S1", 2,
                "painful from 30 degrees", measure=flexion(30, "pain_onset")),
        finding("F3", "measurement", "left knee", "left", "2025-12-08", "treating_provider", "S1", 2,
                "Repetitive use (three repetitions): left knee flexion reduced to 30 degrees from pain and fatigue.",
                measure=flexion(30, "after_repetitions", repetitions=3)),
        finding("F4", "measurement", "left knee", "left", "2025-12-08", "veteran", "S1", 2,
                "During flare-ups the patient estimates flexion is limited to about 20 degrees.",
                measure=flexion(20, "flare_estimate")),
        finding("F5", "diagnosis", "left knee", "left", "2024-11-12", "treating_provider", "S1", 1,
                "Assessment: degenerative joint disease, left knee."),
        finding("F6", "imaging", "left knee", "left", "2024-11-12", "treating_provider", "S1", 1,
                "X-ray, left knee, 3 views: shows medial joint space narrowing and osteophytes.",
                action_status="completed"),
        finding("F7", "imaging", "left knee", "left", "2025-12-08", "treating_provider", "S1", 2,
                "MRI of the left knee if no improvement in six weeks.", action_status="conditional"),
        finding("F8", "adverse_opinion", "left knee", "left", "2025-09-16", "va_examiner", "S2", 1,
                "The left knee condition is less likely than not incurred in or caused by service."),
        finding("F9", "diagnosis", "tinnitus", "bilateral", "2025-09-16", "va_examiner", "S2", 1, "Diagnosis: tinnitus."),
        finding("F10", "decision", "left knee", "left", "2026-02-10", "va_adjudicator", "S3", 1,
                "Service connection for left knee degenerative arthritis is granted with an evaluation of 10 percent."),
        finding("F11", "decision", "tinnitus", "bilateral", "2026-02-10", "va_adjudicator", "S3", 1,
                "Service connection for tinnitus is denied."),
        finding("F12", "favorable_finding", "left knee", "left", "2026-02-10", "va_adjudicator", "S3", 1,
                "We found that you have a current diagnosis of left knee degenerative arthritis."),
        finding("F13", "favorable_finding", "tinnitus", "bilateral", "2026-02-10", "va_adjudicator", "S3", 1,
                "We found that you have a current diagnosis of tinnitus."),
    ],
    "required_items": ["knee-rom-initial", "knee-rom-repetitive", "knee-flare", "knee-imaging", "knee-instability",
                       "tinnitus-diagnosis"],
    "checklist": [
        {"item_id": "knee-rom-initial", "condition": "left knee", "status": "addressed", "finding_ids": ["F1"],
         "requires": {"type": "measurement", "measure_name": "flexion", "context": "initial"}},
        {"item_id": "knee-rom-repetitive", "condition": "left knee", "status": "addressed", "finding_ids": ["F3"],
         "requires": {"type": "measurement", "measure_name": "flexion", "context": "after_repetitions"}},
        {"item_id": "knee-flare", "condition": "left knee", "status": "addressed", "finding_ids": ["F4"],
         "requires": {"type": "measurement", "context": "flare_estimate"}},
        {"item_id": "knee-imaging", "condition": "left knee", "status": "addressed", "finding_ids": ["F6"]},
        {"item_id": "knee-instability", "condition": "left knee", "status": "not_applicable",
         "basis": "No instability reported or found on any examination in the file (sample).",
         "decision": {"independent": True, "reviewer": "Reviewer B (sample)", "reviewed_at": "2026-11-03",
                      "reason": "Second reviewer confirmed no instability findings in S1 or S2."}},
        {"item_id": "tinnitus-diagnosis", "condition": "tinnitus", "status": "addressed", "finding_ids": ["F9"]},
    ],
}
ALL_VERIFIED = {f["finding_id"]: "verified" for f in BASE["findings"]}


def f_(bundle, fid):
    return next(f for f in bundle["findings"] if f["finding_id"] == fid)


def item(bundle, iid):
    return next(i for i in bundle["checklist"] if i["item_id"] == iid)


def case_valid(b):
    return "All findings correct and reviewed; nothing should be flagged.", {}, []


def case_valid_unreviewed(b):
    for f in b["findings"]:
        f["review"] = {"status": "unreviewed"}
    return ("Correct findings nobody has reviewed yet: no errors, but nothing is verified automatically.",
            {fid: "pending_review" for fid in ALL_VERIFIED}, [])


def case_repetition_missing(b):
    b["findings"].remove(f_(b, "F3"))
    item(b, "knee-rom-repetitive")["finding_ids"] = ["F1"]
    return ("No measurement after repetitions, but the checklist says the item is addressed using initial motion.",
            {"F3": None}, ["checklist_requirement_unmet"])


def case_repetition_marked_missing(b):
    b["findings"].remove(f_(b, "F3"))
    it = item(b, "knee-rom-repetitive")
    it["status"], it["finding_ids"] = "missing", []
    return ("No measurement after repetitions, honestly marked missing: visible as open, not an error.",
            {"F3": None}, ["checklist_item_open"])


def case_wrong_testing_context(b):
    f_(b, "F3")["measure"]["context"] = "initial"
    return ("The 30-degree value after three repetitions is recorded as initial motion.",
            {"F3": "failed"}, ["testing_context_mismatch", "invalid_marked_verified", "checklist_unsupported",
                               "checklist_requirement_unmet"])


def case_knee_fact_on_tinnitus(b):
    f = f_(b, "F1")
    f["condition"], f["side"] = "tinnitus", "bilateral"
    item(b, "knee-rom-initial")["finding_ids"] = ["F1"]
    return ("A knee flexion measurement is assigned to tinnitus.",
            {"F1": "failed"}, ["condition_mismatch", "invalid_marked_verified", "checklist_unsupported"])


def case_favorable_finding_omitted(b):
    b["findings"].remove(f_(b, "F13"))
    return ("The letter's favorable finding on tinnitus was left out of the findings.",
            {"F13": None}, ["favorable_finding_omitted"])


def case_invented_quotation(b):
    f_(b, "F8")["citation"]["quote"] = "The left knee condition is at least as likely as not caused by service."
    return ("A quotation that is not in the VA exam.", {"F8": "failed"},
            ["quotation_not_in_source", "invalid_marked_verified"])


def case_conditional_imaging_completed(b):
    f_(b, "F7")["action_status"] = "completed"
    return ("An MRI planned only if there is no improvement is recorded as done.", {"F7": "failed"},
            ["conditional_treated_as_completed", "invalid_marked_verified"])


def case_wrong_date(b):
    f_(b, "F1")["encounter_date"] = "2024-12-08"
    return ("The encounter date does not match the cited page.", {"F1": "failed"},
            ["date_not_supported", "invalid_marked_verified", "checklist_unsupported"])


def case_stale_source(b):
    b["sources"][0]["path"] = "../sources/ortho_notes_edited.txt"  # the file changed; the recorded fingerprint did not
    failed = {fid: "failed" for fid in ("F1", "F2", "F3", "F4", "F5", "F6", "F7")}
    return ("The orthopedic notes changed after they were read; every result built on them is invalid.", failed,
            ["stale_source", "invalid_marked_verified", "review_outdated", "checklist_unsupported"])


def case_citation_missing(b):
    del f_(b, "F6")["citation"]
    return ("An imaging finding with no citation.", {"F6": "failed"},
            ["citation_missing", "invalid_marked_verified", "checklist_unsupported"])


def case_review_status_missing(b):
    del f_(b, "F5")["review"]
    return ("A finding with no review entry.", {"F5": "failed"}, ["review_status_missing"])


def case_exclusion_not_reviewed(b):
    it = item(b, "knee-instability")
    del it["decision"], it["basis"]
    return ("An item marked not applicable with no independent review and no stated basis.", {},
            ["exclusion_not_reviewed", "exclusion_basis_missing"])


def case_checklist_item_missing(b):
    b["checklist"].remove(item(b, "tinnitus-diagnosis"))
    return ("A required checklist item has no entry at all.", {}, ["checklist_item_missing"])


def case_decision_attributed_to_examiner(b):
    f_(b, "F10")["attribution"] = "va_examiner"
    return ("VA's decision attributed to the examiner.", {"F10": "failed"},
            ["attribution_mismatch", "invalid_marked_verified"])


def case_quotation_wrong_page(b):
    f_(b, "F2")["citation"]["page"] = 1
    return ("A real quotation cited to the wrong page.", {"F2": "failed"},
            ["quotation_wrong_page", "invalid_marked_verified"])


def case_conflicting_values(b):
    b["sources"].append(source("S4", "ortho_addendum.txt", "private_treatment"))
    b["findings"].append(finding("F14", "measurement", "left knee", "left", "2025-12-08", "treating_provider", "S4", 1,
                                 "Left knee flexion measured by goniometer 0 to 45 degrees",
                                 measure=flexion(45, "initial")))
    return ("Two sources give different initial flexion for the same visit: both stay visible, neither verified.",
            {"F1": "pending_review", "F14": "pending_review"},
            ["conflicting_values", "verification_blocked_by_conflict"])


CASES = [case_valid, case_valid_unreviewed, case_repetition_missing, case_repetition_marked_missing,
         case_wrong_testing_context, case_knee_fact_on_tinnitus, case_favorable_finding_omitted,
         case_invented_quotation, case_conditional_imaging_completed, case_wrong_date, case_stale_source,
         case_citation_missing, case_review_status_missing, case_exclusion_not_reviewed,
         case_checklist_item_missing, case_decision_attributed_to_examiner, case_quotation_wrong_page,
         case_conflicting_values]


def build(out_dir: Path | None = None) -> list[Path]:
    out_dir = out_dir or HERE / "cases"
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for make in CASES:
        bundle = copy.deepcopy(BASE)
        description, changed, codes = make(bundle)
        results = {fid: r for fid, r in {**ALL_VERIFIED, **changed}.items() if r is not None}
        if make is case_valid_unreviewed:
            results = changed
        bundle["expected"] = {"description": description, "finding_results": results,
                              "problem_codes": sorted(codes)}
        name = make.__name__.removeprefix("case_")
        path = out_dir / f"{name}.json"
        path.write_text(json.dumps(bundle, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(path)
    return written


if __name__ == "__main__":
    for p in build():
        print(p.name)
