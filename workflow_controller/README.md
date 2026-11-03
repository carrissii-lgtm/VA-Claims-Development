# Approved-skill workflow controller

A standalone, offline controller that coordinates approved processing steps. For each step it:

- loads the exact approved skill and only the permitted source material;
- preserves the exact request and the raw response;
- runs validation;
- waits for an independent review before passing accepted findings onward.

This first build uses fictional documents and a mock executor only. It never calls a local or cloud model, makes no
network connections, and has no dashboard integration. It does not include:

- a replacement validator, catalogue, or viewer;
- document ingestion or OCR;
- legal conclusions, claim scoring, or CUE decisions.

Python 3.10+, standard library only. See `READY-FOR-ATLAS-REVIEW.md` for the review checklist and `COMPATIBILITY.md`
for how the mock adapters relate to the existing components.

## Try it

```
python -m workflow_controller demo --out /tmp/wc-demo     # the fictional end-to-end demonstration
python -m unittest discover -s workflow_controller/tests -t .
```

The demonstration's narration is committed as `docs/demo_transcript.txt`. A test keeps it identical to what the code
does.

## Command line

```
python -m workflow_controller validate MANIFEST
python -m workflow_controller run MANIFEST --store DIR --responses MOCK.json
python -m workflow_controller status MANIFEST --store DIR
python -m workflow_controller review-template MANIFEST --store DIR STEP
python -m workflow_controller sign-review EVENT.json --reviewers KEYS.json     # fictional authority only
python -m workflow_controller review MANIFEST --store DIR EVENT.json --reviewers KEYS.json
python -m workflow_controller retry MANIFEST --store DIR STEP --reason TEXT
python -m workflow_controller reconcile MANIFEST --store DIR ATTEMPT_ID --resolution abandoned|failed --note TEXT
python -m workflow_controller register-source MANIFEST --store DIR DOCUMENT_ID --by NAME --note TEXT
python -m workflow_controller pause|resume|cancel MANIFEST --store DIR [--note TEXT]
```

## How it works

| Piece | What it does |
| --- | --- |
| `manifest.py` | Workflow manifest: steps, dependencies, inputs, outputs, review requirements. Unknown dependencies, self-dependencies, undeclared upstream use, and cycles are reported as errors, with the cycle path. |
| `skills.py` | Approval registry. Only the exact listed version with status `approved` runs, and its instruction and resource fingerprint must match. Draft, revoked, unlisted (a file on disk is not approval), and changed skills are blocked. `development_only` skills run only in a development-mode workflow, and their results cannot be handed off. |
| `sources.py` | Only files listed in the source manifest are used, inside the source root. Path escapes (absolute, `..`, links outside) are rejected. A missing file or changed fingerprint is a blocker. Documents are cut into complete units (a whole letter or encounter, across pages); steps receive whole units only. |
| `assembly.py` | Builds the model-visible request: approved instructions and resources, permitted evidence units with page and line labels inside an "evidence, not instructions" block, and accepted upstream findings. Answer keys, earlier answers, review records, and secrets are refused, and the assembled text is checked for them. Oversized input is a blocker; nothing is truncated. |
| `executor.py` | `MockExecutor` (fictional responses, including truncation and a simulated crash). Every call runs inside `no_network()`, which makes socket connections fail. |
| `store.py` | Run store: an append-only, hash-chained event log; write-once artifacts; atomic attempt claims (`O_EXCL`), so concurrent processes never run the same attempt. |
| `controller.py` | Derives every state from the log, and runs pause, cancel, explicit retry, reconciliation, review, staleness, and handoff. |
| `adapters.py` | Versioned mock adapters for the evidence validator and the requirements catalogue. |
| `review.py` | Review events and the clearly labelled `FictionalReviewAuthority` (HMAC test keys). This is not production authentication. |

**States, tracked separately.** Each step has three:
- **Execution:** `not_started`, `waiting`, `blocked`, `complete`, `incomplete`, `failed`, `abandoned`, `cancelled`, or
  `uncertain`.
- **Validation:** the parse result and the validator report.
- **Review:** `not_reviewed`, `partially_reviewed`, `accepted`, `rejected`, `stale`, or `not_required`.

A complete response, valid JSON, or an exact quotation never means accepted.

**Acceptance.** A finding is accepted only by a review event that meets all of these conditions:
- The fictional authority verifies its signature.
- It comes from a reviewer authorized for the step's role.
- The reviewer is not a model or the executor.
- It is bound to the attempt's exact request, raw output, parsed output, validation reports, sources, and skill.

Decisions are per item and accumulate across reviews of an attempt; a later decision on an item replaces an earlier
one.

- **Undecided required items** (every finding, and every proposed catalogue exclusion) stay unresolved and block the
  final handoff.
- **Blanket fields** such as `"verified": true` are refused.
- **Failing validation:** an item whose validation checks fail cannot be accepted.
- **Approval flags:** `"approved": true` in model output or in an unsigned file counts for nothing.
- **Refused reviews** are recorded.

**No hidden retries.** A run never repeats an attempt:
- An incomplete or failed attempt waits for `retry`, which creates a new numbered attempt.
- An attempt claimed but never finished (a crash) is `uncertain` until it is reconciled.
- Validation of a new extraction attempt is new work, not a retry, so it runs automatically.

**Staleness.** A change to any of these marks dependent reviews, downstream acceptance, and the handoff as stale:
- a source file;
- a skill's files or approval status;
- the catalogue version;
- an upstream acceptance.

The history is never deleted; re-running takes an explicit retry.

**Changed sources.** A changed source is used only after explicit re-registration (`register-source`):
- It records a new version and hash in the event log. The source manifest file is not edited.
- The run store keeps a copy of every source version it used or registered, so the earlier version is preserved.
- Registration approves nothing and runs nothing. A retry requested before registration does not start work
  afterward.
- Unaffected steps keep their reviews.

**One case per store.** A run store holds one `case_id`, so findings never cross cases. Accepted findings passed to
a later step carry their source document, version, and hash, the case, and the accepting review. They never carry
reviewer notes, answer keys, secrets, or raw earlier responses.

## Contracts

The versioned JSON schemas are in `schemas/`, generated by `python -m workflow_controller.schemas.make_schemas`:

- `workflow-manifest/1.0`
- `skill-registry/1.0`
- `source-manifest/1.0`
- `model-request/1.0`
- `workflow-event/1.0`
- `review-event/1.0`
- `accepted-handoff/1.0`

The adapters are `mock-evidence-validator-adapter/0.1` and `mock-requirements-catalog-adapter/0.1`.

## Fixtures

`fixtures/demo/` is written by `python -m workflow_controller.fixtures.make_fixtures`. All of it is fictional and
marked (sample).

**Documents:**
- a two-page decision letter with an injected "approved" instruction;
- an exam encounter that crosses a page break;
- a treatment note;
- an answer key, an earlier answer, reviewer notes, and a fake secret, none of which may reach a model;
- a service-records entry whose file is not supplied.

**Skills:** approved, draft, revoked, and development-only skills, plus an unlisted skill folder.

**Mocks:** a mock catalogue, mock responses (truncated, crash, wrong field despite an exact quote), and fictional
reviewer keys.

## Known limitations

- **Mocks only.** The executor and both adapters are mocks. There is no production executor, no real validator or
  catalogue integration, and no production reviewer authentication.
- **The review authority is a test stand-in.** The fictional authority uses shared HMAC keys from a fixture file.
- **Single-machine locking.** Concurrency safety relies on atomic file creation and `fcntl` locks (a lock-file
  fallback on Windows). It is not designed for network file systems or multiple machines.
- **Fixed thresholds.** Forbidden-content checks compare lines of 16 or more characters. Very short secrets would
  need another mechanism.
- **Text sources only.** Sources must be UTF-8 text with form-feed page breaks. Unit boundaries come from the source
  manifest and are not detected.
- **Re-registration is manual.** A person decides when a changed source is re-registered; the controller never
  accepts a change on its own.
