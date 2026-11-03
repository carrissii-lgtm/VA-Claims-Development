---
name: rules-review
description: Review a change in this repository against the project rules in AGENTS.md before it is merged. Use when asked to review a diff or pull request here, or as the last step before shipping.
---

# Project-rules review

Read the diff (`git diff origin/main...HEAD`) and check each item. Report each failure with file and line.

1. Every legal rule cites a paragraph, and the citation resolves (`python -m vaclaims cite <cite>`).
2. Text in quotation marks attributed to a regulation matches `cite` output exactly.
3. Every case named in `vaclaims/` is in `CASE_LAW.md` with a status; new ones are "Not verified" until checked.
4. No code fills, edits, or reviews the text of `[DOCTOR: ...]` or `[WRITER: ...]` placeholders.
5. Medical opinions and statements are drafts for the clinician or witness to edit and sign only if they agree.
6. Any output using rubric weights, strength levels, or margins says they are heuristics; no percentage chance of
   winning anywhere.
7. No identifiers or real veterans' information (run the `privacy-check` skill); `examples/` files say "(sample)".
8. Nothing under `data/` was edited by hand; `data/derived/` changes come from `python -m vaclaims build`.
9. Scope: no unrelated refactors or reformatting.
10. Tests cover the new behavior and citations; `python -m unittest discover -s tests` and pyflakes pass.
