# Evidence validation

Checks a document reader's extracted findings against their sources before an analyzer, chat, or document
generator uses them. It returns specific problems and the sources they affect, not a claim-strength score.

It catches the errors its rules define. Passing every check does not prove a reading is correct, and the module
does not draw legal conclusions. Everything in `examples/` is fictional.

## Dependencies

- Python 3.10 or later; standard library only. Nothing to install.
- The integration example also imports `vaclaims` from this repository (no extra packages).

## Use

```
python -m evidence_validation BUNDLE.json [--out REPORT.json] [--history HISTORY.jsonl]
```

Exit code 0 means no finding failed and no checklist item has an error. Exit code 1 means at least one did, and 2
means the bundle could not be read.

```python
from evidence_validation import validate_file
from evidence_validation.validator import verified_findings

report = validate_file("bundle.json")
safe = verified_findings(bundle, report)   # the only findings to pass on
```

Integration example, from the repository root:
`python -m evidence_validation.integration_example`. It runs these steps:

1. The vaclaims decision-letter reader extracts findings from the sample letter.
2. The validator checks them; nothing is verified yet.
3. A reviewer's decisions go into the history.
4. Validation runs again, and only verified findings are handed on.
5. The letter is then edited, which voids every verified result.

## Interface (version 1.0)

The schemas are `schemas/input.schema.json` and `schemas/output.schema.json`. They are generated from `model.py` by
`python -m evidence_validation.schemas.make_schemas`, and a test keeps them in step with the code.

**Input bundle.** A bundle has `schema_version`, `sources`, `findings`, `checklist`, and `required_items`.

Each source has a `source_id`, `name`, `path`, `kind`, and `sha256`:
- `sha256` is the fingerprint of the file when the reader read it.
- Source files are UTF-8 text with pages separated by form feeds.

Each finding keeps these fields separate:
- `type`
- `condition`
- `side`
- `encounter_date`
- `attribution`: whose statement it is
- `measure`, for measurements:
  - `name`, `value`, `units`
  - `context`: one of `initial`, `pain_onset`, `after_repetitions`, `repeated_use_over_time`, `flare_estimate`
  - `repetitions`, when the context is after repetitions
- `action_status`, for imaging and procedures: `completed`, `ordered`, `recommended`, or `conditional`
- `citation`: `source_id`, `page`, the exact `quote`, and optional `line_start` and `line_end`
- `review`: `status`, `reviewer`, `reviewed_at`, and `source_sha256`

Each checklist item has an explicit `status`: `addressed`, `missing`, `conflicting`, `review_pending`,
`not_applicable`, `omitted`, or `merged`. It can also list `finding_ids` and a `requires` filter. Exclusions need
a `basis` and an independent reviewer `decision`.

**Output report.** The report contains:
- each source's fingerprint status;
- each finding's result and problem codes;
- each checklist item's recorded and effective status;
- every problem, with its code, severity, message, and the finding, item, source, and page it affects;
- counts;
- a notice of the limits.

There is no score.

**Finding results:**
- **failed**: at least one error. It is never passed on. A finding marked verified that has errors gets
  `invalid_marked_verified`.
- **pending_review**: no error, but no recorded human verification against the current source version, or an open
  conflict.
- **verified**: no error, no conflict, and a named reviewer verified it against the current fingerprint.
- **rejected**: a reviewer rejected it.

## Rules

| Code | Severity | Catches |
| --- | --- | --- |
| `stale_source`, `review_outdated` | error | The source changed after it was read or reviewed. Every result built on it is void. |
| `source_unavailable` | error | The source file cannot be read. |
| `citation_missing`, `citation_source_unknown`, `citation_page_invalid` | error | The citation is absent or points nowhere. |
| `quotation_not_in_source` | error | The quote is invented or altered. |
| `quotation_wrong_page`, `quotation_outside_lines` | error | A real quote is cited to the wrong page or lines. |
| `condition_mismatch`, `side_mismatch` | error | The passage is about another condition (for example, knee facts assigned to tinnitus) or the other side. |
| `value_not_in_quote` | error | The measured value is not in the passage. |
| `testing_context_mismatch` | error | The value was taken in a different testing context (for example, after repetitions but recorded as initial). |
| `repetition_count_missing`, `repetition_count_mismatch` | error | The number of repetitions observed is absent or wrong. |
| `date_not_supported` | error | The encounter date is not on the cited page, which shows other dates. |
| `conditional_treated_as_completed`, `action_status_missing` | error | Planned or conditional imaging is recorded as done, or the status is missing. |
| `attribution_mismatch`, `decision_not_in_quote`, `opinion_direction_mismatch` | error | A diagnosis, opinion, favorable finding, or decision is attributed to the wrong author or source, or read the wrong way. |
| `favorable_finding_omitted` | error | A favorable finding in a decision letter is missing from the findings. |
| `review_status_missing`, `review_record_incomplete` | error | A finding has no review entry, or a verification has no named reviewer and date. |
| `invalid_marked_verified` | error | A finding with errors is marked verified. |
| `checklist_item_missing`, `checklist_status_missing` | error | An applicable item has no entry or no explicit status. |
| `exclusion_not_reviewed`, `exclusion_basis_missing`, `merge_target_missing` | error | An item is excluded (not applicable, omitted, merged) without independent review or a stated basis. The item stays open. |
| `checklist_unsupported`, `checklist_requirement_unmet`, `checklist_condition_mismatch` | error | An item is marked addressed by failed, absent, or unrelated findings (for example, no repetition measurement). |
| `conflicting_values`, `verification_blocked_by_conflict` | conflict | Findings disagree. Both stay visible and neither is verified until a reviewer decides. |
| `condition_support_unchecked`, `units_not_in_quote`, `date_unverifiable`, `favorable_finding_unclear`, `checklist_item_open` | pending | A person must decide. |

## History

`history.py` keeps an append-only, hash-chained file of versions:
- the original bundle;
- every validation run, including failed ones;
- every reviewer decision, tied to the source fingerprint the reviewer saw.

Nothing is edited or removed. `apply_reviews` makes a new version of the bundle and leaves the original untouched.
`chain_intact` detects edits to earlier entries. Keep real histories in `private/`.

## Test cases

`examples/cases/` holds 18 fictional cases, written by `examples/make_cases.py` from one valid base bundle. Each
case records its expected finding results and problem codes, written by hand.

The error cases cover:
- missing repetition measurements;
- the wrong testing context;
- knee facts assigned to tinnitus;
- an omitted favorable finding;
- an invented quotation;
- conditional imaging treated as completed;
- a wrong date;
- a stale source;
- a missing citation;
- a missing review status;
- an unreviewed exclusion;
- a missing checklist item;
- a decision attributed to the examiner;
- a quotation cited to the wrong page;
- conflicting values.

Three cases check for false alarms:
- the valid bundle;
- the same bundle unreviewed;
- a missing repetition measurement honestly marked missing.

Run the tests with `python -m unittest tests.test_evidence_validation`.

## Limits

- The rules are text checks. Condition support uses term lists for common conditions; any other condition is
  flagged for a reviewer, not passed.
- A quote that exists and supports a finding can still be misread in ways no rule describes. That is why
  verification requires a named reviewer.
- Sources must be text. Convert PDFs and scans first, for example with `vaclaims.documents`, and validate against
  that text with its fingerprint.
- Still separate acceptance steps: dashboard integration, and testing on unfamiliar records.
