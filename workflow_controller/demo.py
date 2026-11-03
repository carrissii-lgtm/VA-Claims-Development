"""The fictional end-to-end demonstration: decision-letter mapping -> factual extraction -> mock validation ->
independent review -> accepted handoff, with false approvals, a truncated response, a simulated crash and recovery,
a wrong-field extraction despite an exact quote, a proposed exclusion, a missing record, a changed source, pause,
and cancellation. It works on a copy of fixtures/demo, so the fixtures themselves never change.
"""

import json
import shutil
from pathlib import Path

from .controller import Controller
from .executor import MockExecutor, SimulatedCrash
from .review import FictionalReviewAuthority, draft

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "demo"


class Narrator:
    def __init__(self, echo=print):
        self.echo = echo
        self.log = []

    def say(self, text: str) -> None:
        self.log.append(text)
        self.echo(text)


def setup(workdir: Path) -> tuple[Path, Controller]:
    case = workdir / "case"
    if case.exists():
        shutil.rmtree(case)
    shutil.copytree(FIXTURES, case)
    ctl = Controller(case / "workflow.json", workdir / "store", MockExecutor(case / "mock_responses.json"),
                     FictionalReviewAuthority.from_file(case / "reviewers.fictional.json"), owner="demo")
    return case, ctl


def signed_review(ctl: Controller, step_id: str, review_id: str, decisions: dict[str, tuple[str, str]],
                  reviewer: str = "reviewer-a (sample)", role: str = "claims_reviewer") -> dict:
    t = ctl.review_template(step_id)
    event = draft(review_id, step_id, t["attempt_id"], reviewer, role, "2026-11-03",
                  t["bindings"], [{"item_id": k, "decision": d, "reason": r} for k, (d, r) in decisions.items()])
    event["signature"] = ctl.authority.sign(event)
    return event


def line(st: dict, sid: str) -> str:
    s = st["steps"][sid]
    rv = s["review"].get("state")
    extra = f"; needs {s['needs']}" if s["needs"] else ""
    return f"  {sid:15} execution={s['execution']:12} review={rv}{extra}"


def run(workdir: str | Path, echo=print) -> dict:
    workdir = Path(workdir)
    n = Narrator(echo)
    case, ctl = setup(workdir)
    say = n.say
    say("1. Run: only work that is ready happens.")
    st = ctl.run()
    for sid in ctl.steps:
        say(line(st, sid))
    say("   map_letter's output contains \"approved\": true. Ignored: " + st["steps"]["map_letter"]["ignored_claims"][0])

    say("2. False approvals are refused and recorded:")
    t = ctl.review_template("map_letter")
    flag_only = {"step_id": "map_letter", "attempt_id": t["attempt_id"], "approved": True}
    ok, why = ctl.review(flag_only)
    say(f"   approved:true file -> accepted={ok}: {why[0]}")
    model_review = signed_review(ctl, "map_letter", "R-model", {"I1": ("accept", "looks right")})
    model_review["reviewer_id"] = "model"
    ok, why = ctl.review(model_review)
    say(f"   review signed as 'model' -> accepted={ok}: {why[0]}")
    wrong_role = signed_review(ctl, "map_letter", "R-audit", {"I1": ("accept", "ok")}, "auditor-b (sample)", "audit")
    ok, why = ctl.review(wrong_role)
    say(f"   reviewer without the claims_reviewer role -> accepted={ok}: {'; '.join(why)}")

    say("3. Independent review of the letter mapping (fictional review authority):")
    ok, why = ctl.review(signed_review(ctl, "map_letter", "R1", {
        "I1": ("accept", "Matches page 1 line 4."), "I2": ("accept", "Matches page 1 line 5."),
        "I3": ("accept", "The letter lists service treatment records; they were not supplied.")}))
    say(f"   accepted={ok}")

    say("4. Run again: extraction attempt 1 is truncated. It is kept as received and not retried automatically.")
    st = ctl.run()
    say(line(st, "extract_facts") + f"; parse: {st['steps']['extract_facts']['parse'][:60]}...")

    say("5. Explicit retry; attempt 2 crashes mid-run (simulated).")
    ctl.retry("extract_facts", "Attempt 1 stopped at the length limit.")
    try:
        ctl.run()
    except SimulatedCrash as e:
        say(f"   {e}")
    st = ctl.run()
    say(line(st, "extract_facts"))
    say("   Running again does nothing for this step until the uncertain attempt is reconciled.")
    ctl.reconcile("extract_facts#2", "abandoned", "The process died after the claim; no result was recorded.")
    ctl.retry("extract_facts", "Attempt 2 was abandoned after a crash.")
    st = ctl.run()
    say("   After reconciling and an explicit retry, attempt 3 completes; map_letter was not run again.")
    say(line(st, "extract_facts"))
    say(line(st, "validate_facts"))
    report = ctl.store.get_json(ctl.latest("validate_facts")["parsed"]["parsed_artifact"])["data"]
    f2 = next(r for r in report["results"] if r["finding_id"] == "F2")
    say(f"   Validator on F2 (repetition value filed as initial flexion): {f2['result']} "
        f"({', '.join(c['check'] + '=' + c['result'] for c in f2['checks'])}). Valid is not accepted.")
    say(f"   Validator unresolved: {[u['issue'] + ' (' + u['finding_id'] + ')' for u in report['unresolved']]}")

    say("6. Independent reviews, item by item:")
    ok, why = ctl.review(signed_review(ctl, "extract_facts", "R2a", {
        "F4": ("accept", "Trying to accept a finding whose record was never supplied.")}))
    say(f"   accepting F4 while its validation fails -> accepted={ok}: {why[0]}")
    ok, _ = ctl.review(signed_review(ctl, "extract_facts", "R2b", {
        "F1": ("accept", "Initial flexion 40 degrees, page 1 line 4."),
        "F2": ("reject", "Exact quote, wrong field: 30 degrees is after three repetitions, not initial flexion."),
        "F3": ("accept", "Pain report, treatment note line 3."),
        "F5": ("accept", "Flare-up estimate continues across the page break; whole encounter checked.")}))
    rs = ctl.review_state("extract_facts")
    say(f"   partial review recorded={ok}: state {rs['state']}, undecided {rs['undecided']}")
    blanket = signed_review(ctl, "extract_facts", "R2c", {"F1": ("accept", "ok")})
    blanket["verified"] = True
    ok, why = ctl.review(blanket)
    say(f"   review with a blanket \"verified\": true -> accepted={ok}: {why[0]}")
    t = ctl.review_template("checklist")
    exam_instability = "exam-2025::instability"
    item = t["items"][exam_instability]
    say(f"   catalogue labels {exam_instability} out of scope -> status {item['status']}; the catalogue's own "
        f"decision is kept as evidence: {item['catalog_decision_evidence']['state']} by "
        f"{item['catalog_decision_evidence']['reviewer']}")
    note_items = sorted(e["item_id"] for e in t["items"].values() if e["document_id"] == "treatment-2025"
                        and e["status"] != "not_applicable_by_definition")
    say(f"   items applied to the treatment note: {note_items} (examination requirements are not imposed on it)")
    ok, _ = ctl.review(signed_review(ctl, "checklist", "R3", {
        exam_instability: ("approve_exclusion", "No instability complaint or finding in this file (sample).")}))
    say(f"   checklist review accepted={ok}")
    st = ctl.run()
    say(f"   run: handoff {st['steps']['handoff']['execution']}: "
        f"{[w for w in st['steps']['handoff']['blockers_or_waiting'] if w.startswith('extract_facts')][0]}")
    ok, _ = ctl.review(signed_review(ctl, "extract_facts", "R2d", {
        "F4": ("reject", "Cites service treatment records that were not supplied; cannot be verified.")}))
    say(f"   F4 decided (rejected) -> extraction review state {ctl.review_state('extract_facts')['state']}")

    say("7. Run: the accepted handoff is written.")
    st = ctl.run()
    say(line(st, "handoff"))
    handoff = ctl.store.get_json(ctl._events("handoff_written")[-1]["artifact"])
    say(f"   accepted findings: {[f['finding_id'] for f in handoff['accepted_findings']]}; "
        f"rejected: {[r['item_id'] for r in handoff['rejected']]}")
    f1 = handoff["accepted_findings"][0]
    say(f"   F1 carries its source version: {f1['source_version']['document_id']} version "
        f"{f1['source_version']['version']}, case {f1['case_id']}")
    say(f"   unresolved carried forward: {sorted({u.get('issue') for u in handoff['unresolved']})}")

    say("8. A source changes after review (the copy of the exam is edited):")
    exam = case / "sources" / "va_exam.txt"
    exam.write_text(exam.read_text(encoding="utf-8").replace("0 to 40", "0 to 45"), encoding="utf-8")
    st = ctl.status()
    for sid in ("map_letter", "extract_facts", "validate_facts", "checklist", "handoff"):
        say(line(st, sid) + (f" ({st['steps'][sid]['stale_reasons'][0]})" if st["steps"][sid]["stale_reasons"]
                             else ""))
    ctl.retry("extract_facts", "The examination record changed.")
    st = ctl.run()
    blocked = st["steps"]["extract_facts"]["blockers_or_waiting"]
    say(f"   explicit retry before re-registration -> {blocked[0]['code']}: nothing runs on an unregistered change")
    calls_before = list(ctl.executor.calls)
    reg = ctl.register_source("exam-2025", "Records clerk (sample)", "Corrected examination report received.")
    say(f"   explicit re-registration: exam-2025 version {reg['previous_version']} -> {reg['version']}; the earlier "
        f"version stays in the history and in the run store")
    st = ctl.status()
    say(f"   after registration: no model call ({ctl.executor.calls == calls_before}); extraction review "
        f"{st['steps']['extract_facts']['review']['state']}; map_letter review "
        f"{st['steps']['map_letter']['review']['state']} (unaffected work stays usable)")
    ctl.retry("extract_facts", "Re-run on registered exam version 2.")
    st = ctl.run()
    say(f"   explicit retry -> attempt {ctl.latest('extract_facts')['attempt']} {st['steps']['extract_facts']['execution']}"
        f", validated automatically ({st['steps']['validate_facts']['execution']}), review "
        f"{st['steps']['extract_facts']['review']['state']}; handoff {st['steps']['handoff']['execution']}")
    say(f"   history kept: {st['events']} events, hash chain intact={st['chain_intact']}")

    say("9. Pause and cancel:")
    ctl.pause("demo pause")
    say(f"   paused={ctl.status()['paused']}; a run does nothing while paused")
    ctl.resume("demo resume")
    ctl.cancel("demo cancel")
    say(f"   cancelled={ctl.status()['cancelled']}; the history stays; nothing more runs")
    calls = ctl.executor.calls
    say(f"Mock executor calls: {calls} (no network or model calls were possible: sockets are disabled).")
    final = ctl.status()
    (workdir / "demo_transcript.txt").write_text("\n".join(n.log) + "\n", encoding="utf-8")
    (workdir / "final_status.json").write_text(json.dumps(final, indent=1) + "\n", encoding="utf-8")
    return {"status": final, "handoff": handoff, "executor_calls": calls, "transcript": n.log}
