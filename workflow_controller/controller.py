"""The workflow controller. All state is derived from the append-only event log; nothing is kept only in memory.

Per step, three states are tracked separately:
- execution: not_started, waiting, blocked, complete, incomplete, failed, abandoned, cancelled, uncertain;
- validation: the parse result and any validator report, which never imply acceptance;
- review: not_reviewed, accepted, rejected, stale (or not_required).
Accepted findings move onward only through a current, verified, independent review.

No hidden retries: a run never repeats an attempt. A failed or incomplete attempt waits for an explicit retry, which
creates a new numbered attempt. An attempt that was claimed but never finished (a crash) is "uncertain" and must be
reconciled before anything else happens to that step.
"""

import json
import os
from pathlib import Path

from . import CONTROLLER_VERSION
from . import adapters, assembly, manifest as manifest_mod
from .contracts import HANDOFF_FORMAT, ControllerError, read_json, safe_join, sha256
from .executor import no_network
from .review import SIGNED_FIELDS
from .skills import Registry
from .sources import Sources
from .store import Store

TERMINAL = {"attempt_completed", "attempt_failed", "attempt_reconciled", "attempt_cancelled"}


class Controller:
    def __init__(self, manifest_path, store_dir, executor=None, authority=None, owner: str | None = None):
        self.manifest_path = Path(manifest_path)
        self.manifest = read_json(self.manifest_path)
        self.base = self.manifest_path.parent
        paths = self.manifest.get("paths") or {}
        self.sources = Sources(safe_join(self.base, paths["sources"]))
        self.registry = Registry(safe_join(self.base, paths["registry"]), safe_join(self.base, paths["skills_root"]))
        self.catalog_path = safe_join(self.base, paths["catalog"]) if paths.get("catalog") else None
        self.store = Store(store_dir)
        self.executor = executor
        self.authority = authority
        self.owner = owner or f"controller-{os.getpid()}"
        self.mode = self.manifest.get("mode", "production")
        self.steps = {s["step_id"]: s for s in manifest_mod.order(self.manifest)}
        self.case_id = self.manifest.get("case_id")
        cases = {e.get("case_id") for e in self.store.events() if e["type"] == "run_started"}
        if cases and cases != {self.case_id}:
            raise ControllerError(f"This run store belongs to case {sorted(map(str, cases))}; the manifest is for "
                                  f"{self.case_id!r}. Findings from different cases are never mixed.")

    # ----- event-derived views -----------------------------------------------------------------------------------
    def _events(self, etype=None, **match):
        return [e for e in self.store.events() if (etype is None or e["type"] == etype)
                and all(e.get(k) == v for k, v in match.items())]

    def attempts(self, step_id: str) -> list[dict]:
        events = self.store.events()
        out = []
        for c in [e for e in events if e["type"] == "attempt_claimed" and e["step_id"] == step_id]:
            aid = c["attempt_id"]
            term = next((e for e in events if e["type"] in TERMINAL and e.get("attempt_id") == aid), None)
            parsed = next((e for e in events if e["type"] == "parsed_recorded" and e.get("attempt_id") == aid), None)
            if term is None:
                state = "uncertain"
            elif term["type"] == "attempt_completed":
                state = "complete" if term["completion_reason"] == "stop" else "incomplete"
            elif term["type"] == "attempt_reconciled":
                state = "abandoned" if term["resolution"] == "abandoned" else "failed"
            else:
                state = {"attempt_failed": "failed", "attempt_cancelled": "cancelled"}[term["type"]]
            out.append({"attempt_id": aid, "attempt": c["attempt"], "claim": c, "terminal": term, "parsed": parsed,
                        "state": state})
        return out

    def latest(self, step_id: str) -> dict | None:
        a = self.attempts(step_id)
        return a[-1] if a else None

    def _flag(self, etype: str) -> bool:
        flags = [e for e in self.store.events() if e["type"] in ("paused", "resumed", "cancelled")]
        if etype == "cancelled":
            return any(e["type"] == "cancelled" for e in flags)
        return bool(flags) and flags[-1]["type"] == "paused"

    # ----- inputs and staleness ----------------------------------------------------------------------------------
    def _refresh_registrations(self) -> None:
        self.sources.registered = {e["document_id"]: (e["version"], e["sha256"])
                                   for e in self.store.events() if e["type"] == "source_registered"}

    def _load_docs(self, step: dict) -> tuple[dict, list[dict], list[dict]]:
        self._refresh_registrations()
        docs, blockers, missing = {}, [], []
        inputs = step.get("inputs") or {}
        for ref in inputs.get("sources") or []:
            doc, b = self.sources.load(ref["document_id"])
            if b:
                blockers += b
                continue
            wanted = ref.get("units")
            if wanted:
                unknown = [u for u in wanted if u not in doc["units"]]
                if unknown:
                    blockers.append({"code": "unit_unknown", "detail": f"{doc['document_id']} has no unit(s) "
                                     f"{unknown}; steps receive whole defined units only."})
                    continue
                doc = {**doc, "units": {u: doc["units"][u] for u in wanted}}
            docs[doc["document_id"]] = doc
        for ref in inputs.get("optional_sources") or []:
            doc, b = self.sources.load(ref["document_id"])
            if b:
                missing.append({"document_id": ref["document_id"], "issue": b[0]["code"], "detail": b[0]["detail"]})
            else:
                docs[doc["document_id"]] = doc
        return docs, blockers, missing

    def accepted_items(self, step_id: str) -> list[dict] | None:
        """The accepted items of a step's latest attempt under its latest current review, or None."""
        st = self.review_state(step_id)
        if st["state"] not in ("accepted", "partially_reviewed") or not st["accepted_items"]:
            return None
        return st["accepted_items"]

    def _upstream(self, step: dict) -> tuple[list[dict], list[str]]:
        data, waiting = [], []
        for up in (step.get("inputs") or {}).get("upstream") or []:
            sid = up["step_id"]
            if up["use"] == "accepted":
                items = self.accepted_items(sid)
                if items is None:
                    waiting.append(f"{sid} has no current accepted review ({self.review_state(sid)['state']}).")
                else:
                    data.append({"step_id": sid, "accepted": items})
            else:
                a = self.latest(sid)
                if not a or a["state"] != "complete" or not (a["parsed"] or {}).get("ok"):
                    waiting.append(f"{sid} has no complete, parsed result yet.")
                elif self.stale_reasons(sid, a):
                    waiting.append(f"{sid}'s latest result is stale.")
                else:
                    data.append({"step_id": sid, "parsed_sha256": a["parsed"]["parsed_sha256"],
                                 "attempt_id": a["attempt_id"]})
        return data, waiting

    def _current_bindings(self, step: dict, docs: dict, skill: dict | None, upstream: list[dict]) -> dict:
        b = {"sources": {d: docs[d]["sha256"] for d in sorted(docs)},
             "source_versions": {d: docs[d]["version"] for d in sorted(docs)},
             "units": {d: sorted(docs[d]["units"]) for d in sorted(docs)},
             "skill": {k: skill[k] for k in ("skill_id", "version", "fingerprint", "status")} if skill else None,
             "catalog_version": None, "upstream": {}}
        if step["kind"] == "catalog":
            b["catalog_version"] = read_json(self.catalog_path).get("catalog_version")
        for u in upstream:
            b["upstream"][u["step_id"]] = sha256(u["accepted"]) if "accepted" in u else u["parsed_sha256"]
        return b

    def stale_reasons(self, step_id: str, attempt: dict) -> list[str]:
        """Why an attempt's inputs no longer match what is current. History is kept; the result is marked stale."""
        bind = attempt["claim"]["bindings"]
        reasons = []
        for doc_id, sha in bind["sources"].items():
            if self.sources.current_fingerprint(doc_id) != sha:
                reasons.append(f"source {doc_id} changed")
        if bind.get("skill"):
            sk = bind["skill"]
            current, blockers = self.registry.load(sk["skill_id"], sk["version"], self.mode)
            if blockers:
                reasons.append(f"skill {sk['skill_id']}@{sk['version']}: {blockers[0]['code']}")
            elif current["fingerprint"] != sk["fingerprint"]:
                reasons.append(f"skill {sk['skill_id']}@{sk['version']} changed")
        if bind.get("catalog_version") is not None:
            current = read_json(self.catalog_path).get("catalog_version")
            if current != bind["catalog_version"]:
                reasons.append(f"catalogue version changed ({bind['catalog_version']} -> {current})")
        step = self.steps[step_id]
        for sid, sha in bind.get("upstream", {}).items():
            use = next(u["use"] for u in step["inputs"]["upstream"] if u["step_id"] == sid)
            if use == "accepted":
                items = self.accepted_items(sid)
                if items is None:
                    reasons.append(f"upstream {sid} is no longer accepted")
                elif sha256(items) != sha:
                    reasons.append(f"upstream {sid}'s accepted findings changed")
            else:
                a = self.latest(sid)
                if not a or not a["parsed"] or a["parsed"].get("parsed_sha256") != sha:
                    reasons.append(f"upstream {sid}'s result changed")
                elif self.stale_reasons(sid, a):
                    reasons.append(f"upstream {sid} is stale")
        return reasons

    # ----- review state ------------------------------------------------------------------------------------------
    def expected_bindings(self, step_id: str, attempt: dict) -> dict:
        """What a review of this attempt must be bound to."""
        validations = []
        for s in self.steps.values():
            if s["kind"] == "validation" and s.get("validates") == step_id:
                v = next((a for a in reversed(self.attempts(s["step_id"]))
                          if a["claim"]["bindings"].get("target_attempt") == attempt["attempt_id"]
                          and a["state"] == "complete"), None)
                validations.append({"step_id": s["step_id"],
                                    "report_sha256": v["terminal"]["output_sha256"] if v else None})
        return {"attempt_bindings_sha256": sha256(attempt["claim"]["bindings"]),
                "request_sha256": attempt["claim"].get("request_sha256"),
                "response_sha256": (attempt["terminal"] or {}).get("output_sha256"),
                "parsed_sha256": (attempt["parsed"] or {}).get("parsed_sha256"),
                "validation_reports": validations}

    def review_state(self, step_id: str) -> dict:
        """Decisions accumulate item by item across verified reviews of the latest attempt; a later decision on an
        item replaces an earlier one. Undecided required items stay unresolved. Any change to the attempt's inputs or
        validation reports makes every decision on it stale."""
        step = self.steps[step_id]
        a = self.latest(step_id)
        if not (step.get("review") or {}).get("required"):
            return {"state": "not_required"}
        if a is None or a["state"] != "complete" or not (a["parsed"] or {}).get("ok"):
            return {"state": "not_reviewed", "detail": "no reviewable result yet",
                    "attempt_id": a["attempt_id"] if a else None}
        reviews = [e["review"] for e in self.store.events() if e["type"] == "review_recorded"
                   and e["attempt_id"] == a["attempt_id"]]
        items = self._items(step_id, a)
        required = self._required_items(step_id, items)
        if not reviews:
            return {"state": "not_reviewed", "attempt_id": a["attempt_id"], "undecided": sorted(required)}
        latest = {}
        for r in reviews:
            for d in r["decisions"]:
                latest[d["item_id"]] = {**d, "review_id": r["review_id"], "reviewer_id": r["reviewer_id"]}
        decisions = [latest[k] for k in sorted(latest)]
        stale = self.stale_reasons(step_id, a)
        if any(r["bindings"] != self.expected_bindings(step_id, a) for r in reviews):
            stale.append("the attempt's validation reports changed after a review")
        bind = a["claim"]["bindings"]
        accepted = []
        for d in decisions:
            if d["decision"] in ("accept", "approve_exclusion"):
                item = dict(items[d["item_id"]])
                doc = item.get("document_id")
                if doc in bind["sources"]:
                    item["source_version"] = {"document_id": doc, "version": bind["source_versions"].get(doc),
                                              "sha256": bind["sources"][doc]}
                item.update(accepted_by_review=d["review_id"], case_id=self.case_id)
                accepted.append(item)
        undecided = sorted(set(required) - set(latest))
        out = {"attempt_id": a["attempt_id"], "review_ids": [r["review_id"] for r in reviews],
               "review_id": reviews[-1]["review_id"], "decisions": decisions, "undecided": undecided,
               "accepted_items": accepted}
        if stale:
            return {**out, "state": "stale", "stale_reasons": stale}
        if undecided:
            return {**out, "state": "partially_reviewed"}
        return {**out, "state": "accepted" if accepted else "rejected"}

    def _required_items(self, step_id: str, items: dict) -> list[str]:
        """Items that need a decision before a final handoff: every finding of a model step; every proposed
        exclusion of a checklist. Open checklist items are carried forward as open, not decided here."""
        if self.steps[step_id]["kind"] == "catalog":
            return [k for k, e in items.items() if e.get("status") == "proposed_exclusion_pending_review"]
        return list(items)

    def _items(self, step_id: str, attempt: dict) -> dict:
        parsed = self.store.get_json(attempt["parsed"]["parsed_artifact"])["data"]
        if self.steps[step_id]["kind"] == "catalog":
            return {e["entry_id"]: e for e in parsed["entries"]}
        key = "findings" if "findings" in parsed else "issues"
        return {i.get("finding_id") or i.get("issue_id"): i for i in parsed.get(key) or []}

    # ----- commands ----------------------------------------------------------------------------------------------
    def start(self) -> None:
        self.store.init()
        mhash = sha256(self.manifest)
        starts = self._events("run_started")
        if not starts or starts[-1]["manifest_sha256"] != mhash:
            self.store.append("run_started", manifest_sha256=mhash, case_id=self.case_id,
                              workflow_id=self.manifest["workflow_id"],
                              workflow_version=self.manifest["workflow_version"], mode=self.mode,
                              controller_version=CONTROLLER_VERSION, owner=self.owner)

    def run(self) -> dict:
        """Do every piece of work that is ready, then stop. Never retries, never repeats a finished attempt."""
        self.start()
        progress = True
        while progress:
            progress = False
            for sid, step in self.steps.items():
                if self._flag("cancelled") or self._flag("paused"):
                    return self.status()
                if self._next_attempt_number(sid) is not None and self._try(step):
                    progress = True
        return self.status()

    def _next_attempt_number(self, step_id: str) -> int | None:
        """The attempt number to run now, or None when nothing should run for this step."""
        step = self.steps[step_id]
        a = self.latest(step_id)
        if step["kind"] == "handoff":
            return None if self._events("handoff_written", step_id=step_id) and not self.handoff_stale(step_id) \
                else 1
        retries = [e for e in self.store.events() if e["type"] == "retry_requested" and e["step_id"] == step_id]
        if a is None:
            return 1
        if a["state"] == "uncertain":
            return None
        # A retry counts only if it was requested after the attempt and after any re-registration of a source this
        # step reads: registering a source never starts work by itself, even if a retry was requested earlier.
        used = {r["document_id"] for key in ("sources", "optional_sources")
                for r in (step.get("inputs") or {}).get(key) or []}
        registered = [e["seq"] for e in self.store.events()
                      if e["type"] == "source_registered" and e["document_id"] in used]
        if retries and retries[-1]["seq"] > max([a["claim"]["seq"], *registered]):
            return a["attempt"] + 1
        if step["kind"] == "validation" and a["state"] == "complete":
            target = self.latest(step["validates"])
            if target and target["attempt_id"] != a["claim"]["bindings"].get("target_attempt") \
                    and target["state"] == "complete" and (target["parsed"] or {}).get("ok"):
                return a["attempt"] + 1  # a new result to validate is new work, not a retry
        return None

    def _block(self, step_id: str, blockers: list[dict], waiting: list[str] | None = None) -> None:
        last = [e for e in self.store.events() if e["type"] in ("step_blocked", "step_waiting")
                and e["step_id"] == step_id]
        etype = "step_blocked" if blockers else "step_waiting"
        payload = blockers if blockers else waiting
        if not last or last[-1]["type"] != etype or last[-1]["items"] != payload:
            self.store.append(etype, step_id=step_id, items=payload)

    def _try(self, step: dict) -> bool:
        sid = step["step_id"]
        if step["kind"] == "handoff":
            return self._handoff(step)
        upstream, waiting = self._upstream(step)
        if waiting:
            self._block(sid, [], waiting)
            return False
        docs, blockers, missing = self._load_docs(step)
        skill = None
        if step["kind"] == "model":
            skill, b = self.registry.load(step["skill"]["skill_id"], step["skill"]["version"], self.mode)
            blockers += b
        if blockers:
            self._block(sid, blockers)
            return False
        n = self._next_attempt_number(sid)
        if n is None:  # another process finished or claimed this work after the run loop looked
            return False
        bindings = self._current_bindings(step, docs, skill, upstream)
        bindings["missing_optional_records"] = missing
        # Keep a copy of every source version used, so earlier versions survive later edits of the files.
        bindings["source_copies"] = {d: self.store.put(f"source-{d}", docs[d]["text"])[0] for d in sorted(docs)}
        request = None
        if step["kind"] == "model":
            forbidden = self._forbidden_texts(sid)
            request, b = assembly.build(step, n, skill, list(docs.values()),
                                        [u for u in upstream if "accepted" in u], forbidden)
            if b:
                self._block(sid, b)
                return False
        if step["kind"] == "validation":
            target = self.latest(step["validates"])
            bindings["target_attempt"] = target["attempt_id"]
            bindings["target_parsed_sha256"] = target["parsed"]["parsed_sha256"]
        attempt_id = f"{sid}#{n}"
        if not self.store.claim(attempt_id, self.owner):
            return False  # another process holds this attempt; never run it twice
        req_rel, req_sha = self.store.put(f"request-{sid}-{n}", request) if request else (None, None)
        self.store.append("attempt_claimed", step_id=sid, attempt_id=attempt_id, attempt=n, owner=self.owner,
                          executor=getattr(self.executor, "name", None) if step["kind"] == "model" else step["kind"],
                          bindings=bindings, request_artifact=req_rel, request_sha256=req_sha)
        if step["kind"] == "model":
            with no_network():
                resp = self.executor.execute(request)  # a SimulatedCrash propagates: no terminal event is written
            out_rel, out_sha = self.store.put(f"response-{sid}-{n}", resp["text"])
            self.store.append("attempt_completed", step_id=sid, attempt_id=attempt_id, output_artifact=out_rel,
                              output_sha256=out_sha, completion_reason=resp["completion_reason"],
                              started_at=resp["started_at"], finished_at=resp["finished_at"],
                              seconds=resp["seconds"])
            self._parse(sid, attempt_id, resp["text"], resp["completion_reason"], out_sha)
        else:
            if step["kind"] == "validation":
                parsed = self.store.get_json(self.latest(step["validates"])["parsed"]["parsed_artifact"])["data"]
                report = adapters.validate_findings(parsed, docs)
            else:
                report = adapters.checklist(self.catalog_path, docs)
            report["missing_optional_records"] = missing
            out_rel, out_sha = self.store.put(f"report-{sid}-{n}", report)
            self.store.append("attempt_completed", step_id=sid, attempt_id=attempt_id, output_artifact=out_rel,
                              output_sha256=out_sha, completion_reason="stop", started_at=None, finished_at=None,
                              seconds=0.0)
            self._parse(sid, attempt_id, self.store.get_text(out_rel), "stop", out_sha)
        return True

    def _forbidden_texts(self, step_id: str) -> list[str]:
        """Content that must never reach a model: non-evidence documents, this step's earlier answers, and review
        records. Fragments that also occur in permitted evidence are not counted (they are legitimately present)."""
        texts = []
        for doc_id, d in self.sources.docs.items():
            if d.get("role") != "evidence":
                try:
                    p = safe_join(self.sources.root, d["path"])
                    if p.is_file():
                        texts.append(p.read_text(encoding="utf-8"))
                except ControllerError:
                    pass
        for a in self.attempts(step_id):
            if a["terminal"] and a["terminal"].get("output_artifact"):
                texts.append(self.store.get_text(a["terminal"]["output_artifact"]))
        for e in self.store.events():
            if e["type"] in ("review_recorded", "review_refused"):
                texts += [d.get("reason", "") for d in (e.get("review") or {}).get("decisions", [])]
        permitted = []
        for doc_id, d in self.sources.docs.items():
            if d.get("role") == "evidence":
                try:
                    p = safe_join(self.sources.root, d["path"])
                    if p.is_file():
                        permitted.append(p.read_text(encoding="utf-8"))
                except ControllerError:
                    pass
        allowed = "\n".join(permitted)
        return ["\n".join(ln for ln in t.splitlines() if ln.strip() and ln.strip() not in allowed) for t in texts]

    def _parse(self, step_id, attempt_id, text, completion_reason, out_sha) -> None:
        if completion_reason != "stop":
            self.store.append("parsed_recorded", step_id=step_id, attempt_id=attempt_id, ok=False,
                              problem=f"Incomplete output (completion_reason={completion_reason}); kept as received, "
                                      "not parsed or repaired.", derived_from_sha256=out_sha)
            return
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            self.store.append("parsed_recorded", step_id=step_id, attempt_id=attempt_id, ok=False,
                              problem=f"Not valid JSON ({e.msg} at character {e.pos}); kept as received, not repaired.",
                              derived_from_sha256=out_sha)
            return
        ignored = []
        if isinstance(data, dict) and any(k in data for k in ("approved", "accepted", "review")):
            ignored.append("The output contains an approval or review field; it is ignored. Only an independent "
                           "review accepts findings.")
        rel, psha = self.store.put(f"parsed-{step_id}", {"parsed_format": "parsed-output/1.0",
                                                         "derived_from_sha256": out_sha, "data": data})
        self.store.append("parsed_recorded", step_id=step_id, attempt_id=attempt_id, ok=True, parsed_artifact=rel,
                          parsed_sha256=psha, derived_from_sha256=out_sha, ignored_claims=ignored)

    def retry(self, step_id: str, reason: str) -> dict:
        a = self.latest(step_id)
        if a is None:
            raise ControllerError(f"{step_id} has no attempt to retry.")
        if a["state"] == "uncertain":
            raise ControllerError(f"{a['attempt_id']} is uncertain; reconcile it first.")
        if not reason:
            raise ControllerError("A retry needs a reason.")
        return self.store.append("retry_requested", step_id=step_id, after_attempt=a["attempt_id"], reason=reason)

    def reconcile(self, attempt_id: str, resolution: str, note: str) -> dict:
        step_id = attempt_id.split("#")[0]
        a = next((x for x in self.attempts(step_id) if x["attempt_id"] == attempt_id), None)
        if a is None or a["state"] != "uncertain":
            raise ControllerError(f"{attempt_id} is not an uncertain attempt.")
        if resolution not in ("abandoned", "failed"):
            raise ControllerError("resolution must be abandoned or failed.")
        return self.store.append("attempt_reconciled", step_id=step_id, attempt_id=attempt_id, resolution=resolution,
                                 note=note)

    def pause(self, note=""):
        return self.store.append("paused", note=note)

    def resume(self, note=""):
        if self._flag("cancelled"):
            raise ControllerError("The run was cancelled; it cannot be resumed.")
        return self.store.append("resumed", note=note)

    def cancel(self, note=""):
        return self.store.append("cancelled", note=note)

    def review(self, event: dict) -> tuple[bool, list[str]]:
        problems = self._check_review(event)
        if problems:
            self.store.append("review_refused", step_id=event.get("step_id"), attempt_id=event.get("attempt_id"),
                              review=event, problems=problems)
            return False, problems
        self.store.append("review_recorded", step_id=event["step_id"], attempt_id=event["attempt_id"], review=event,
                          authority=self.authority.label)
        return True, []

    def _check_review(self, event: dict) -> list[str]:
        if self.authority is None:
            return ["No review authority is configured."]
        problems = []
        extra = sorted(set(event) - {*SIGNED_FIELDS, "signature"})
        if extra:
            problems.append(f"Unexpected fields {extra}: a blanket label such as 'verified' or 'approved' decides "
                            "nothing; record a decision for each item.")
        if "signature" not in event:
            problems.append("Unsigned: an approval flag or an unsigned file is not a review.")
        if event.get("reviewer_id") in ("model", getattr(self.executor, "name", None)) or \
                str(event.get("reviewer_id", "")).startswith("model"):
            problems.append("A model or executor cannot review its own output.")
        problems += list(self.authority.verify(event))
        sid = event.get("step_id")
        step = self.steps.get(sid)
        if step is None:
            return problems + [f"Unknown step {sid!r}."]
        if not (step.get("review") or {}).get("required"):
            problems.append(f"{sid} does not take reviews.")
        if event.get("role") != (step.get("review") or {}).get("role"):
            problems.append(f"{sid} needs a reviewer in role {(step.get('review') or {}).get('role')!r}.")
        a = next((x for x in self.attempts(sid) if x["attempt_id"] == event.get("attempt_id")), None)
        if a is None:
            return problems + [f"No attempt {event.get('attempt_id')!r}."]
        if a["attempt_id"] != self.latest(sid)["attempt_id"]:
            problems.append("Only the latest attempt can be reviewed.")
        if a["state"] != "complete" or not (a["parsed"] or {}).get("ok"):
            problems.append(f"{a['attempt_id']} is {a['state']} with no valid parsed output; it cannot be accepted.")
            return problems
        expected = self.expected_bindings(sid, a)
        if any(v["report_sha256"] is None for v in expected["validation_reports"]):
            problems.append("Validation has not run on this attempt yet.")
        if event.get("bindings") != expected:
            problems.append("The review is not bound to this attempt's exact sources, skill, request, output, and "
                            "validation reports.")
        stale = self.stale_reasons(sid, a)
        if stale:
            problems.append("The attempt is stale: " + "; ".join(stale))
        items = self._items(sid, a)
        failing = self._failing_checks(sid, a)
        for d in event.get("decisions") or []:
            if d.get("decision") == "accept" and failing.get(d.get("item_id")):
                problems.append(f"{d['item_id']} has failing or pending validation checks "
                                f"({', '.join(failing[d['item_id']])}); it cannot be accepted until they pass.")
            if d.get("item_id") not in items:
                problems.append(f"Decision names unknown item {d.get('item_id')!r}.")
            elif d.get("decision") not in ("accept", "reject", "approve_exclusion", "reject_exclusion"):
                problems.append(f"Decision on {d['item_id']} is not a valid decision.")
            elif not d.get("reason"):
                problems.append(f"Decision on {d['item_id']} gives no reason.")
            elif d["decision"] in ("approve_exclusion", "reject_exclusion") and \
                    items[d["item_id"]].get("status") != "proposed_exclusion_pending_review":
                problems.append(f"{d['item_id']} is not a proposed exclusion.")
        if not event.get("decisions"):
            problems.append("A review must record at least one decision.")
        return problems

    def _failing_checks(self, step_id: str, attempt: dict) -> dict[str, list[str]]:
        """Item -> validator checks that failed for this attempt (from every validation step that checks it)."""
        out = {}
        for s in self.steps.values():
            if s["kind"] == "validation" and s.get("validates") == step_id:
                v = next((x for x in reversed(self.attempts(s["step_id"]))
                          if x["claim"]["bindings"].get("target_attempt") == attempt["attempt_id"]
                          and x["state"] == "complete"), None)
                if v is None:
                    continue
                report = self.store.get_json(v["parsed"]["parsed_artifact"])["data"]
                for r in report.get("results", []):
                    bad = [c["check"] for c in r["checks"] if c["result"] != "pass"]
                    if bad:
                        out.setdefault(r["finding_id"], []).extend(bad)
        return out

    def register_source(self, document_id: str, registered_by: str, note: str) -> dict:
        """Explicitly register the current content of a changed source as a new version. The earlier version stays
        preserved (the run store holds a copy of every version it used or registered) and its history stays in the
        log. Registration approves nothing and runs nothing; affected results stay stale until explicitly retried
        and reviewed."""
        self.store.init()
        self._refresh_registrations()
        d = self.sources.docs.get(document_id)
        if d is None:
            raise ControllerError(f"{document_id!r} is not in the source manifest.")
        if not registered_by or not note:
            raise ControllerError("Registration needs the registering person and a note.")
        path = safe_join(self.sources.root, d["path"])
        if not path.is_file():
            raise ControllerError(f"{document_id}: {d['path']} was not found.")
        version, expected = self.sources.expected(document_id)
        data = path.read_bytes()
        if sha256(data) == expected:
            raise ControllerError(f"{document_id} is unchanged from registered version {version}.")
        copy_rel, copy_sha = self.store.put(f"source-{document_id}", data.decode("utf-8"))
        return self.store.append("source_registered", document_id=document_id, version=version + 1,
                                 previous_version=version, previous_sha256=expected, sha256=copy_sha,
                                 copy_artifact=copy_rel, registered_by=registered_by, note=note)

    # ----- handoff -----------------------------------------------------------------------------------------------
    def _ancestors(self, step_id: str) -> list[str]:
        seen, todo = [], list(self.steps[step_id].get("depends_on") or [])
        while todo:
            s = todo.pop(0)
            if s not in seen:
                seen.append(s)
                todo += self.steps[s].get("depends_on") or []
        return seen

    def handoff_problems(self, step: dict) -> list[str]:
        out = []
        for anc in self._ancestors(step["step_id"]):
            a = self.latest(anc)
            if a and (a["claim"]["bindings"].get("skill") or {}).get("status") == "development_only":
                out.append(f"{anc}: used a development-only skill; its results cannot be handed off")
        for dep in step.get("depends_on") or []:
            d = self.steps[dep]
            if (d.get("review") or {}).get("required"):
                st = self.review_state(dep)
                if st["state"] not in ("accepted", "rejected"):
                    why = "; ".join(st.get("stale_reasons") or []) or \
                        (f"undecided required items: {', '.join(st['undecided'])}" if st.get("undecided") else "")
                    out.append(f"{dep}: review is {st['state']}" + (f" ({why})" if why else ""))
            else:
                a = self.latest(dep)
                if not a or a["state"] != "complete":
                    out.append(f"{dep}: no complete result")
                elif self.stale_reasons(dep, a):
                    out.append(f"{dep}: stale")
        return out

    def handoff_stale(self, step_id: str) -> bool:
        """A written handoff is stale when the reviews or results it was built from changed or became stale."""
        written = self._events("handoff_written", step_id=step_id)
        if not written:
            return False
        step = self.steps[step_id]
        return written[-1]["inputs_sha256"] != sha256(self._handoff_inputs(step)) or bool(self.handoff_problems(step))

    def _handoff_inputs(self, step: dict) -> dict:
        return {dep: (self.review_state(dep).get("review_id"), (self.latest(dep) or {}).get("attempt_id"))
                for dep in step.get("depends_on") or []}

    def _handoff(self, step: dict) -> bool:
        problems = self.handoff_problems(step)
        if problems:
            self._block(step["step_id"], [], problems)
            return False
        doc = {"handoff_format": HANDOFF_FORMAT, "workflow_id": self.manifest["workflow_id"],
               "workflow_version": self.manifest["workflow_version"], "accepted_findings": [], "rejected": [],
               "checklist": {}, "unresolved": [], "notice": "Only findings accepted by a current independent review "
               "are listed as accepted. Open, pending, and unresolved items are carried forward, not dropped."}
        for dep in step.get("depends_on") or []:
            d, a = self.steps[dep], self.latest(dep)
            st = self.review_state(dep)
            prov = {"step_id": dep, "attempt_id": a["attempt_id"],
                    "response_sha256": a["terminal"]["output_sha256"], "parsed_sha256": a["parsed"]["parsed_sha256"],
                    "review_id": st.get("review_id")}
            if d["kind"] == "model":
                decided = {x["item_id"]: x for x in st.get("decisions", [])}
                accepted = {i.get("finding_id") or i.get("issue_id"): i for i in st.get("accepted_items", [])}
                for item_id, item in self._items(dep, a).items():
                    dec = decided.get(item_id)
                    if dec and dec["decision"] == "accept":
                        # with its source version, case, and the review that accepted it
                        doc["accepted_findings"].append({**accepted[item_id], "provenance": prov})
                    else:
                        doc["rejected" if dec else "unresolved"].append(
                            {"step_id": dep, "item_id": item_id,
                             "status": dec["decision"] if dec else "not_reviewed",
                             "reason": dec["reason"] if dec else "No review decision."})
            elif d["kind"] == "catalog":
                decided = {x["item_id"]: x["decision"] for x in st.get("decisions", [])}
                groups = {}
                for e in self._items(dep, a).values():
                    status = e["status"]
                    if status == "proposed_exclusion_pending_review":
                        status = {"approve_exclusion": "excluded_by_review",
                                  "reject_exclusion": "open"}.get(decided.get(e["entry_id"]), status)
                    groups.setdefault(status, []).append({**e, "status": status, "provenance": prov})
                doc["checklist"] = groups
                rep = self.store.get_json(a["parsed"]["parsed_artifact"])["data"]
                doc["unresolved"] += [{"step_id": dep, **u} for u in rep.get("catalog_unresolved", [])]
            elif d["kind"] == "validation":
                rep = self.store.get_json(a["parsed"]["parsed_artifact"])["data"]
                doc["unresolved"] += [{"step_id": dep, **u} for u in rep.get("unresolved", [])]
            doc["unresolved"] += [{"step_id": dep, **m} for m in a["claim"]["bindings"].get(
                "missing_optional_records", [])]
        doc["unresolved"] += [{"step_id": None, "issue": "record_not_supplied", **r}
                              for r in self.sources.data.get("referenced_not_supplied", [])]
        rel, dsha = self.store.put("handoff", doc)
        self.store.append("handoff_written", step_id=step["step_id"], artifact=rel, sha256=dsha,
                          inputs_sha256=sha256(self._handoff_inputs(step)))
        return True

    # ----- status ------------------------------------------------------------------------------------------------
    def status(self) -> dict:
        events = self.store.events()
        steps = {}
        for sid, step in self.steps.items():
            last_wait = next((e for e in reversed(events) if e["type"] in ("step_blocked", "step_waiting")
                              and e["step_id"] == sid), None)
            atts = self.attempts(sid)
            a = atts[-1] if atts else None
            if step["kind"] == "handoff":
                written = [e for e in events if e["type"] == "handoff_written" and e["step_id"] == sid]
                execution = ("stale" if self.handoff_stale(sid) else "written") if written else \
                    ("waiting" if last_wait else "not_started")
            elif a is None:
                execution = {"step_blocked": "blocked", "step_waiting": "waiting"}.get(
                    (last_wait or {}).get("type"), "not_started")
            else:
                execution = a["state"]
                if last_wait and last_wait["seq"] > a["claim"]["seq"] and last_wait["type"] == "step_blocked":
                    execution = f"{a['state']} (new attempt blocked)"
            needs = None
            if a and a["state"] == "uncertain":
                needs = "reconcile (claimed but never finished; possibly interrupted)"
            elif a and a["state"] in ("incomplete", "failed", "abandoned", "cancelled") \
                    and self._next_attempt_number(sid) is None:
                needs = "explicit retry"
            stale = self.stale_reasons(sid, a) if a else []
            if stale and needs is None and self._next_attempt_number(sid) is None:
                needs = "explicit retry (inputs changed; the earlier result and its review stay in the history)"
            steps[sid] = {"kind": step["kind"], "execution": execution,
                          "attempts": [{"attempt_id": x["attempt_id"], "state": x["state"],
                                        "completion_reason": (x["terminal"] or {}).get("completion_reason")}
                                       for x in atts],
                          "parse": None if not a or not a["parsed"] else
                          ("valid" if a["parsed"]["ok"] else "invalid: " + a["parsed"]["problem"]),
                          "ignored_claims": (a["parsed"] or {}).get("ignored_claims", []) if a else [],
                          "review": {k: v for k, v in self.review_state(sid).items() if k != "accepted_items"},
                          "stale_reasons": stale, "needs": needs,
                          "blockers_or_waiting": (last_wait or {}).get("items") if execution in (
                              "blocked", "waiting") or "blocked" in execution else None}
        return {"workflow_id": self.manifest["workflow_id"], "mode": self.mode, "paused": self._flag("paused"),
                "cancelled": self._flag("cancelled"), "events": len(events), "chain_intact": self.store.chain_intact(),
                "steps": steps,
                "referenced_records_not_supplied": self.sources.data.get("referenced_not_supplied", []),
                "source_registrations": [{k: e[k] for k in ("document_id", "version", "previous_version", "sha256",
                                                            "registered_by", "note")}
                                         for e in events if e["type"] == "source_registered"]}

    def review_template(self, step_id: str) -> dict:
        """The exact bindings a reviewer must sign for the latest attempt, plus the items to decide."""
        a = self.latest(step_id)
        if a is None or a["state"] != "complete" or not (a["parsed"] or {}).get("ok"):
            raise ControllerError(f"{step_id} has no complete, parsed attempt to review.")
        return {"step_id": step_id, "attempt_id": a["attempt_id"], "bindings": self.expected_bindings(step_id, a),
                "items": self._items(step_id, a)}

