# Compatibility notes

The controller talks to other components only through versioned mock adapters. It does not import, change, or
integrate with any of them. Nothing here claims compatibility; each point below is for Atlas to confirm or reject.

## Evidence validation candidate (`evidence_validation/`; review copy in PR #20; removal from `main` proposed in PR #21)

The mock adapter is `mock-evidence-validator-adapter/0.1`. It checks parsed findings for required fields, whether the
record was supplied, an exact quote on the cited page and line, and the value appearing in the quote. It returns
`no_issues_found` or `issues` per finding, plus an `unresolved` list.

The real candidate takes a bundle (`schema_version` 1.0) with sources (`source_id`, `path`, `sha256`, `kind`), and
findings that carry:
- `condition`, `side`, `encounter_date`, `attribution`;
- `measure` (`name`, `value`, `units`, `context`);
- `citation` (`source_id`, `page`, `quote`, optional lines);
- `review`.

It returns results of verified, pending_review, failed, or rejected.

Mapping gaps (unsupported, not invented):

| Real field | Gap |
| --- | --- |
| `side`, `encounter_date`, `attribution`, `units` | The mock findings do not carry them. |
| `measure.context` | The mock uses a free `field` name instead (`initial_flexion`, `repetitions_flexion`). |
| `repetitions` | Not represented. |
| `kind` | The mock sources carry `document_type` and `role` instead. |

A real adapter would need these supplied by the extraction skill. The controller would then treat the candidate's
`verified` as a validation result, not as acceptance, because acceptance stays a separate review event.

Owner decision 1: validation runs once per completed, parseable attempt. Owner decision 3: an item with failing or
pending validation checks cannot be accepted by a review, so a real adapter's failed or pending results would block
acceptance of that item in the same way.

## Requirements catalogue (`requirements_catalog/`, PR #22)

The mock adapter is `mock-requirements-catalog-adapter/0.1`. It reads a simplified catalogue export:
- `catalog_version`;
- items with `applicability.document_types` and `catalog_status`;
- per-item `unresolved` and `unsupported_mappings`;
- catalogue-level `unresolved`.

The real catalogue exports a definitions file and a review ledger, and its example adapter produces
`fragment.checklist` and `required_items` with a report:
- `out_of_scope`, `applicability_pending`;
- `unsupported_mappings`, `excluded_by_review`;
- `superseded`, `pending_review`.

| Point | How the controller handles it |
| --- | --- |
| "Out of scope" | A catalogue label (mock) or report entry (real) becomes `proposed_exclusion_pending_review`. Only a verified review in this controller excludes an item, for that item in that document (owner decision 4). The catalogue's own decision is preserved as `catalog_decision_evidence` and is not applied as approval. |
| Document scope | Items apply by document type, so examination items are `not_applicable_by_definition` for treatment notes and listed with the reason. |
| Unresolved and unsupported | Preserved verbatim into the checklist entries and the handoff. |
| Version | `catalog_version` is bound into the checklist attempt. A change makes its review and the handoff stale. The real catalogue identifies versions by snapshot number and `snapshot_sha256`; a real adapter should bind those. |

## Source versions and cases

- **Owner decision 5:** a changed source is used only after `register-source`, which records a new version and hash.
  Earlier versions stay preserved in the run store.
- **Owner decision 2:** accepted findings passed to later steps carry their source document, version, and hash, plus
  the case ID. A real validator or catalogue adapter should bind those versions the same way.
- A run store holds exactly one case.

## Benchmark review viewer (`benchmark_review_viewer/`, PR #23)

The controller saves what the viewer needs: the exact request, the raw response with its hash, the completion reason,
validation reports, and review decisions. An exporter to `benchmark-review-bundle/1.0` is not included.

## vaclaims toolkit

This build does not use the toolkit, including its PDF and OCR reading in `vaclaims/documents.py`. Sources must
already be text.

## Not implemented

- A production model executor.
- Production reviewer authentication. Owner decision 6: `ReviewAuthority.verify(event)` is the future integration
  point. Only fictional test identities exist, and missing, unauthorized, invalid, and stale approvals fail.
- Dashboard integration.
- Multi-machine locking.
