---
name: regulation-update
description: Update the Title 38 data and check what changed. Use when the monthly regulation check reports changes, when asked to refresh 38 C.F.R., or after any change to vaclaims/schedule.py or vaclaims/cfr.py.
---

# Regulation update

1. Branch from main: `git fetch origin main && git checkout -B <branch> origin/main`.
2. Save the current derived data: `git show HEAD:data/derived/diagnostic_codes.json > <scratch>/old.json`.
3. If refreshing the regulation (needs network): `python -m vaclaims fetch`, then
   `python -m vaclaims changes data/govinfo/ECFR-title38.new.xml`. Read the changed sections. Replacing
   `data/govinfo/ECFR-title38.xml` changes `data/`, so ask the owner first (AGENTS.md).
4. Rebuild: `python -m vaclaims build`. Never edit `data/derived/` by hand.
5. Compare: `python scripts/diff_derived.py <scratch>/old.json data/derived/diagnostic_codes.json`.
   - `ratings_changed` must be empty unless the regulation itself changed those ratings; explain every entry.
   - For each code in `criteria_text_changed`, `instructions_changed`, or `titles_changed`, compare old and new by
     hand. A lost context heading or a criterion moved to the wrong code is a parser regression; fix the parser.
   - `needs_review` should not grow.
6. For each changed section that the code cites, grep the package (`grep -rn '"<section>' vaclaims`) and confirm the
   quoted text and the rule still match (`python -m vaclaims cite <section>`).
7. Run `python -m unittest discover -s tests` and `python -m pyflakes vaclaims evidence_validation tests scripts`, then the
   `new-feature` skill's commit and PR steps. In the PR body, paste the diff summary and list each section changed.
