# Ready for Atlas review: approved-skill workflow controller

**Status:** built, tested offline, and not integrated. The exact tested commit and the test output are in the pull
request description, because a commit cannot contain its own hash.

**Scope:** `workflow_controller/` only. It has no dashboard integration and makes no model calls. It does not include
a replacement validator, catalogue, or viewer, document ingestion, OCR, legal conclusions, claim scoring, or automatic
CUE decisions. Its review authority is fictional.

## How to check it

```
python -m unittest discover -s workflow_controller/tests -t .       # 36 tests, offline
python -m workflow_controller demo --out /tmp/wc-demo               # the end-to-end demonstration
```

## Requirement to evidence

| # | Requirement | Where | Tests |
| --- | --- | --- | --- |
| 1 | Versioned workflow; invalid dependencies and cycles are clear errors | `manifest.py`, `workflow-manifest/1.0` | `ManifestTests` |
| 2 | Exact approved skill version; draft, revoked, unlisted, and changed skills blocked; development-only stays development | `skills.py`, `skill-registry/1.0` | `SkillTests` (including the registry path escape and development results refused at handoff) |
| 3 | Explicit sources; complete units across pages; originals unchanged; missing, changed, and oversized inputs blocked; no truncation | `sources.py`, `assembly.py` | `SourceTests` (immutability, path escapes, symlink, whole units, oversize) |
| 4 | Only approved instructions and permitted evidence; no answer keys, earlier answers, reviews, or secrets; content is evidence | `assembly.py`, `controller._forbidden_texts` | `RequestTests` (unauthorized inputs, no leaks, injection inside the evidence block) |
| 5 | Exact request, raw response, timing, attempt, and completion reason saved; parsed data separate; incomplete or invalid output never repaired | `store.py`, `controller._parse` | `ResultTests` |
| 6 | Execution, validation, and review tracked separately; valid is not accepted; missing records explicit | `controller.status`, `review_state` | `StateTests` |
| 7 | Acceptance only by a verified, bound, independent reviewer event; flags and model approvals refused | `review.py`, `controller._check_review` | `ReviewTests` (unsigned flag, model reviewer, wrong role, tampered signature, wrong bindings, no reason, incomplete attempt) |
| 8 | Append-only history; pause, cancel, restart without repeating work; explicit retries only; no double execution; reconciliation after a crash | `store.py`, `controller` | `ResumptionTests`, `ConcurrencyTests` (16 threads; 4 concurrent processes; repeated 25 times without a failure) |
| 9 | Changes to sources, skills, the catalogue, or upstream acceptance invalidate reviews and downstream acceptance, without deleting history | `controller.stale_reasons`, `handoff_stale` | `StaleTests` |
| 10 | Versioned mock adapters; unresolved items and unsupported mappings kept; "out of scope" is only a proposal; exam requirements not applied to treatment notes | `adapters.py`, `COMPATIBILITY.md` | `ReviewTests.test_out_of_scope_label_is_only_a_proposal` |

Also tested:
- zero network or model calls (socket spy, the `no_network` guard, and a scan for banned imports);
- event-log tampering is detected;
- the CLI demo and validate commands;
- fixtures, schemas, and the demo transcript regenerate identically;
- committed files contain no local paths or credential patterns.

## The demonstration

This is what happens in `docs/demo_transcript.txt`:

1. The letter mapping runs. Its `"approved": true` is ignored.
2. Three false approvals are refused: an unsigned flag, a "model" reviewer, and the wrong role.
3. The mapping is accepted by an independent review.
4. Extraction attempt 1 is truncated, kept as received, and not retried automatically.
5. An explicit retry starts attempt 2, which crashes. The attempt is uncertain until reconciled. A further retry
   completes attempt 3, and the mapping is not re-run.
6. The mock validator passes F2: an exact quote, but a repetition value filed as initial flexion. It flags F4, which
   cites records that were not supplied.
7. Review accepts F1, F3, and F5 and rejects F2 and F4. The catalogue's "out of scope" item is approved for exclusion
   only by review. Exam items are not applied to the treatment note.
8. The handoff is written. Unresolved and missing records are carried forward.
9. The exam source changes. The extraction and checklist reviews and the handoff become stale. A retry is blocked
   with `source_changed`. The history is intact: 34 events, with an unbroken hash chain.
10. Pause and cancel work.

## Decisions for Atlas

1. **Validating a new attempt.** Validation of a new extraction attempt runs automatically, as new work rather than
   a retry. Everything else needs an explicit command.
2. **Upstream findings in later requests.** Accepted upstream findings (reviewed data, without reviewer notes) are
   included in later model requests. The raw answers of the step itself are never included.
3. **Review granularity.** One review event decides items of one attempt. Partial reviews are allowed; undecided
   items stay unresolved in the handoff.
4. **Catalogue exclusions.** Catalogue exclusions need this controller's review, even if the catalogue has its own
   reviewed decision. See `COMPATIBILITY.md`.
5. **Re-registering changed sources.** After a source changes, a person must update the source manifest. The
   controller never accepts a changed file on its own.
6. **The authentication seam.** `ReviewAuthority.verify(event)` is where production authentication would plug in.

## Known limitations

- **Mocks only.** The executor and both adapters are mocks. There is no production executor and no production
  authentication.
- **Single-machine locking.** File locking is for one machine. It is not designed for network file systems.
- **Short secrets.** The forbidden-content check works on lines of 16 or more characters.
- **Text sources only.** Sources must be text, and unit boundaries come from the manifest.
