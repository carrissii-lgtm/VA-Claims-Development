# Ready for Atlas review: approved-skill workflow controller

**Status:** built, tested offline, and not integrated. The exact tested commit and the test output are in the pull
request description, because a commit cannot contain its own hash.

**Scope:** `workflow_controller/` only. It has no dashboard integration, no deployment, no real records, and makes no
model or network calls. It does not include a replacement validator, catalogue, or viewer, document ingestion, OCR,
legal conclusions, claim scoring, or automatic CUE decisions. Its review authority is fictional.

## How to check it

```
python -m unittest discover -s workflow_controller/tests -t .       # 45 tests, offline
python -m workflow_controller demo --out /tmp/wc-demo               # the end-to-end demonstration
```

## Requirement to evidence

| # | Requirement | Where | Tests |
| --- | --- | --- | --- |
| 1 | Versioned workflow; invalid dependencies and cycles are clear errors | `manifest.py`, `workflow-manifest/1.0` | `ManifestTests` |
| 2 | Exact approved skill version; draft, revoked, unlisted, and changed skills blocked; development-only stays development | `skills.py`, `skill-registry/1.0` | `SkillTests` |
| 3 | Explicit sources; complete units across pages; originals unchanged; missing, changed, and oversized inputs blocked; no truncation | `sources.py`, `assembly.py` | `SourceTests` |
| 4 | Only approved instructions and permitted evidence; no answer keys, earlier answers, reviews, or secrets; content is evidence | `assembly.py`, `controller._forbidden_texts` | `RequestTests` |
| 5 | Exact request, raw response, timing, attempt, and completion reason saved; parsed data separate; never repaired | `store.py`, `controller._parse` | `ResultTests` |
| 6 | Execution, validation, and review tracked separately; valid is not accepted; missing records explicit | `controller.status`, `review_state` | `StateTests` |
| 7 | Acceptance only by a verified, bound, independent reviewer event | `review.py`, `controller._check_review` | `ReviewTests`, `Answer6ReviewerVerificationTests` |
| 8 | Append-only history; pause, cancel, restart without repeated work; explicit retries; no double execution; crash reconciliation | `store.py`, `controller` | `ResumptionTests`, `ConcurrencyTests` (run 20 to 25 times in a row without a failure) |
| 9 | Changes invalidate affected reviews and downstream acceptance without deleting history | `controller.stale_reasons`, `handoff_stale` | `StaleTests`, `Answer5ReRegistrationTests` |
| 10 | Versioned mock adapters; unresolved items and unsupported mappings kept; "out of scope" only a proposal; exam items not imposed on treatment notes | `adapters.py`, `COMPATIBILITY.md` | `ReviewTests`, `Answer4CatalogueExclusionTests` |

Also tested:
- zero network or model calls;
- event-log tampering is detected;
- the CLI;
- fixtures, schemas, and the transcript regenerate identically;
- committed files contain no local paths or credentials.

## Interface decisions: resolved by the owner and implemented

Each answer below applies to this offline mock build. Acceptance and integration remain separate steps.

### 1. Automatic validation: yes, once

Each new completed, parseable extraction attempt is validated once, deterministically and offline.
- The raw output is preserved.
- Truncated or invalid responses stay incomplete and are not validated.
- A restart repeats nothing, and retries stay explicit.
- Validation never grants acceptance.

Tests: `Answer1AutomaticValidationTests`.

### 2. Upstream findings: yes, with limits

Only steps that declare `use: accepted` receive upstream findings, and only the findings an independent reviewer
accepted.
- **Carried with each finding:** its source document, version, and hash; the case ID; and the accepting review.
- **Never carried:** reviewer notes, rejected or undecided items, answer keys, secrets, or wholesale earlier
  responses.
- A run store holds one case. A manifest for another case is refused.
- The existing benchmark inputs are not touched.

Tests: `Answer2UpstreamFindingsTests`.

### 3. Partial reviews: yes, per item

- Decisions accumulate across reviews of an attempt, and a later decision replaces an earlier one.
- Undecided required items stay unresolved and block the final handoff. Required items are every finding and every
  proposed catalogue exclusion.
- A blanket field such as `"verified": true` is refused.
- An item with failing or pending validation checks cannot be accepted.

Tests: `Answer3PartialReviewTests`.

### 4. Catalogue exclusions: controller review required

- "Out of scope" stays a visible `proposed_exclusion_pending_review` until reviewed for the specific item in the
  specific document. The entry ID is `document::item`.
- The catalogue's own decision is preserved as `catalog_decision_evidence`. It is not applied as approval.
- Examination items are `not_applicable_by_definition` for treatment notes.

Tests: `Answer4CatalogueExclusionTests`.

### 5. Changed sources: explicit re-registration

- `register-source` records a new version and hash in the event log. The input manifest is not edited.
- The run store keeps copies of every source version used or registered, so the old version is preserved.
- Affected reviews and downstream results become stale, and unaffected work keeps its acceptance.
- Registration runs nothing and approves nothing. Even a retry requested before registration does not start work
  afterward; a new explicit retry is required.

Tests: `Answer5ReRegistrationTests`.

### 6. Reviewer verification: an interface for later production authentication

- `ReviewAuthority.verify(event)` is the integration point. Only fictional test identities exist.
- Missing, unauthorized, invalid, and stale approvals fail. A review signed for content that then changed is refused.

Tests: `Answer6ReviewerVerificationTests`.

## The demonstration

This is what happens in `docs/demo_transcript.txt`:

1. The letter mapping runs. Its `"approved": true` is ignored.
2. Three false approvals are refused: an unsigned flag, a "model" reviewer, and the wrong role.
3. The mapping is accepted by an independent review.
4. Extraction attempt 1 is truncated.
5. An explicit retry starts attempt 2, which crashes. It is reconciled, and an explicit retry completes attempt 3.
   Validation runs once.
6. Reviews, item by item:
   - Accepting F4 is refused while its validation fails.
   - A partial review leaves F4 undecided, so the handoff waits.
   - A blanket "verified" review is refused.
   - The catalogue's exclusion is kept as evidence and approved only by review.
   - Rejecting F4 completes the review.
7. The handoff is written. F1 carries exam-2025 version 1 and the case ID.
8. The exam changes:
   - The affected reviews and the handoff become stale; the letter mapping stays accepted.
   - A retry before re-registration is blocked.
   - Re-registration creates version 2, runs nothing, and approves nothing.
   - An explicit retry runs attempt 4, which is validated and not reviewed; the handoff stays stale.
9. Pause and cancel work.

## Known limitations

- **Mocks only.** The executor and both adapters are mocks. There is no production executor and no production
  authentication.
- **Single-machine locking.** File locking is for one machine. It is not designed for network file systems or
  multiple hosts.
- **Short secrets.** The forbidden-content check works on lines of 16 or more characters.
- **Text sources only.** Sources must be text, and unit boundaries come from the manifest.
- **Which checklist items need a decision.** Only proposed exclusions do. Open checklist items are carried forward as
  open, because this mock build does not link checklist items to evidence.
- **No viewer export.** There is no exporter to the benchmark review viewer's bundle format.
