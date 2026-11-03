# Versioned requirements catalog

A standalone, offline catalog of what must be checked, where each requirement came from, and what still needs
review. It supplies checklist definitions and their source versions to the evidence validation candidate.

It records requirements and their provenance. It does not decide legal applicability, score claims, call any
model, or use real records. It is only as complete as the inventories imported into it: importing the vaclaims
authority inventory (196 citations) does not establish complete regulatory coverage.

This component is for Atlas to review before any integration. It does not change the evidence validation package
and does not claim compatibility with it.

## Dependencies

- Python 3.10 or later, standard library only. No network, no model, no third-party packages.
- Tests: `python -m unittest discover -s requirements_catalog/tests -t .`, run from the repository root.
- The optional shape check against the evidence validation candidate runs only if that package is importable; it
  is skipped otherwise.

## Command line

```
python -m requirements_catalog init DIR --catalog-id ID
python -m requirements_catalog import DIR INVENTORY.json
python -m requirements_catalog import-vaclaims DIR CITATIONS.json [--accessed-at YYYY-MM-DD]
python -m requirements_catalog propose DIR ITEM_ID --kind {omit,merge,not_applicable} --reason TEXT --by REF [--merge-into ID] [--scope JSON]
python -m requirements_catalog draft-decision DIR PROPOSAL_ID --decision {approve,reject} --reason TEXT --reviewer REF --signed-at DATE --out FILE
python -m requirements_catalog sign FILE --reviewers KEYS.json                      # run by the reviewer
python -m requirements_catalog decide DIR FILE --reviewers KEYS.json
python -m requirements_catalog diff DIR OLD_VERSION NEW_VERSION
python -m requirements_catalog export DIR OUTDIR [--version N]
python -m requirements_catalog adapt DIR --condition C [--pathway P] [--document-type D] [--assessment-scope S]
python -m requirements_catalog show DIR [--version N]
```

`CITATIONS.json` comes from `python -m vaclaims citations --format json`.

Commands that change the catalog take `--now` for reproducible timestamps. Exit codes: 0 means success; 1 means a
decision was refused (the attempt is still recorded); 2 means a catalog error, such as a missing catalog or an
altered snapshot.

## Contract

The JSON schemas in `schemas/` are generated from the code by `python -m requirements_catalog.schemas.make_schemas`,
and the tests keep them in step:

| File | What it describes |
| --- | --- |
| `inventory.schema.json` | Input: `requirements-inventory/1.0` |
| `decision.schema.json` | A signed review decision |
| `definitions.schema.json` | Export: `requirements-catalog-definitions/1.0` |
| `ledger.schema.json` | Export: `requirements-catalog-review-ledger/1.0` |
| `validation_fragment.schema.json` | Adapter output, version 0.1, unreviewed |

### Input inventory

An inventory has an `inventory_id`, a list of `sources`, and a list of `entries`.

**Sources** record provenance. Each source has these fields:
- `source_type`: one of `statute`, `regulation`, `manual_guidance`, `project_rule`.
- `citation`, `section`, `url`.
- `revision_date`, `effective_date`, `accessed_at`.
- `origin`: `cached` or `online`, plus `cache_path`.
- `sha256`.
- `currency`: `current` or `historical`.
- `historical_applicability`.

Unknown values are `null` and stay unresolved; they are never filled in.

**Entries** have these fields:
- `id`: the stable ID.
- `title`, `requirement`, `explanation`.
- `source_refs`, `cross_references`, `supersedes`.
- `applicability`: separate `conditions`, `pathways`, `document_types`, and `assessment_scopes`. `"*"` means all,
  and `null` means pending.
- `evidence_expectation`.

Any extra field is kept exactly as supplied.

### Catalog on disk

The catalog folder holds write-once snapshots: `snapshots/v0001.json`, `v0002.json`, and so on.
- Each change writes a new snapshot: an import, a proposal, a decision, or a refused decision attempt.
- Each snapshot carries its own SHA-256, and loading an altered snapshot fails.
- Each snapshot stores the raw inventories exactly as supplied. Items are derived from them, so every item traces to
  the entry it came from.

### Exports

`checklist_definitions.json` contains:
- every item, with its status: `active`, `pending_review`, `omitted`, `not_applicable`, `merged`, or `superseded`;
- applicability, sources, cross-references, and supersession;
- the item hash and the dependency hash;
- every origin, including the raw entry;
- every variant where IDs conflict;
- every source, with all its variants.

`review_ledger.json` contains:
- every unresolved issue, by item, source, or proposal;
- every proposal, with its state and decisions;
- every refused decision attempt.

The same snapshot always produces byte-identical exports. The example builder and the tests check this.

### Example adapter for the evidence validation candidate

`adapters/evidence_validation.py` produces `{"checklist": [...], "required_items": [...]}` for one context:
condition, pathway, document type, and assessment scope. Each item is handled one of these ways:

- **In scope:** exported as `review_pending` and listed in `required_items`.
- **Applicability pending:** also exported as `review_pending` and required, so it stays visible.
- **Out of scope by its own definition:** not required, and listed in `report.out_of_scope` with the reason. For
  example, an examination requirement is not required in a treatment note.
- **Excluded by an approved review:** exported with `not_applicable`, `omitted`, or `merged`, the basis, and the
  reviewer's decision.
- **Superseded:** listed in the report.

Fields the candidate has no place for are listed in `report.unsupported_mappings`: pathways, document types,
assessment scopes, sources, cross-references, explanations, and expectation keys such as `minimum_repetitions`.

## Reviews and the trusted reviewer verification interface

A proposal to omit, merge, or mark an item not applicable stays pending until a decision is recorded that meets all
of these conditions:

1. It names the proposal, the exact item, the item's dependency hash (the item plus every source it cites), and the
   catalog version the proposal was made in.
2. It comes from a reviewer other than the proposer.
3. It carries a signature the verifier accepts.
4. The proposal is not already decided.

A caller-supplied `"approved": true` counts for nothing. Refused attempts are recorded with their reasons, and
replayed decisions are refused.

If the item or any source it cites changes later, the decision becomes stale. The item returns to
`pending_review`, and `diff` lists the decision under `reviews_needing_renewal`.

The verifier interface is `ReviewerVerifier`:

```python
class ReviewerVerifier(Protocol):
    def verify(self, reviewer_ref: str, payload: bytes, signature: str) -> bool: ...
    def describe(self) -> str: ...
```

`payload` is the canonical JSON of the decision's fields, without the signature. The catalog stores only the
reviewer reference and the signature; the verifier holds the trust.

`HmacReviewerRegistry` is a minimal local implementation: one shared secret per reviewer, kept outside the
repository. `examples/reviewers.example.json` holds fictional test keys only. A deployment can substitute digital
signatures or an identity service without changing the catalog.

## Examples

`python -m requirements_catalog.examples.build_examples` rebuilds the examples from the fictional fixtures, with
fixed timestamps.

The fixtures are:
- `inventory_v1.json`
- `inventory_v2.json`, which changes, adds, supersedes, and drops items, and dates a source
- `other_inventory.json`, which conflicts with the first

The sample history behind `examples/catalog/` (10 snapshots) and `examples/exports/` has these steps:
1. Import v1, then the second inventory.
2. Propose a scoped not-applicable decision, and approve it with a valid signature.
3. Propose an omission. A flag-only approval is refused, and a self-review is refused.
4. Propose a merge, and leave it pending.
5. Import v2, which makes the earlier approval stale.

The exports are:
- `checklist_definitions.json` and `review_ledger.json`
- `diff_before_and_after_update.json`
- adapter fragments for a knee examination, a knee treatment note, and a tinnitus examination

`examples/vaclaims_authorities/` holds the definitions and ledger produced by importing this repository's authority
inventory (`examples/vaclaims_citations.json`, generated by `vaclaims citations`).

Every one of its 196 items stays unresolved for requirement text, explanation, applicability, URL, dates, and
currency, because the inventory lists citations, not requirements. Its 14 court cases are reported as
`source_type_unsupported`.

## Tests

`tests/test_catalog.py` has 27 tests, offline and on fictional fixtures. They cover:

- **Lossless import:** stored inventories match the input exactly, every entry traces back unchanged, and generated
  IDs are stable.
- **IDs:** duplicate and conflicting IDs, within and across inventories, with source conflicts.
- **Unresolved values:** source dates, explanations, cross-references, and mappings, plus the authority import.
- **Scope:** condition and document-scope differences, and pending applicability staying required.
- **Exclusions:** unapproved exclusions, flag-only approvals, self-review, the wrong catalog version, a tampered
  signature, a valid approval, and replay.
- **Stale reviews:** after an item change, and after a source change.
- **Version changes:** added, changed, superseded, and retained items.
- **Snapshots:** prior snapshots unchanged byte for byte, write-once enforced, and alterations detected.
- **Exports:** deterministic, and matching the committed examples.
- **Schemas:** the schema files match the code, and fixtures and exports conform.
- **Command line:** a full round trip.
- **Candidate shape:** the optional smoke check against the validation candidate.

## Interface decisions for Atlas to review

1. **No-evidence status.** Exported checklist items use `review_pending`, the candidate's open status, because no
   evidence has been checked. The candidate may prefer `missing`.
2. **Pending applicability.** Items with pending applicability are listed in `required_items`, so they stay visible.
   The alternative is a separate list the candidate does not read today.
3. **Condition matching.** The adapter matches a context condition against item conditions by whole word ("knee"
   matches "left knee"). There is no shared condition vocabulary yet.
4. **Out-of-scope items.** Items out of scope by their own definition are left out of `required_items` without a
   review, because the definition itself says where they apply. They are reported, not hidden.
5. **Scoped exclusions.** A "not applicable" approval can be scoped (for example, `{"document_type":
   "treatment_note"}`). While any proposal on an item is pending or stale, the item's overall status is
   `pending_review`.
6. **Reviewer trust.** HMAC is a placeholder. The real verifier should come from the organization's identity
   system.
7. **Lost fields.** The candidate has no fields for provenance or applicability dimensions, so these are dropped from
   the fragment and listed as unsupported. They remain complete in the definitions export.

## Known limits

- Applicability is what the inventory states; the catalog draws no legal conclusions.
- Source hashes, dates, and currency are recorded, never fetched or checked online.
- A source's identity is its `source_id`. Two IDs for the same document are not detected.
- Conflicting variants keep the first-imported content as the item's working fields until a reviewer resolves the
  conflict; every variant is exported.
