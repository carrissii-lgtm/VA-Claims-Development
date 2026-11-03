---
name: add-legal-rule
description: Add or change any legal rule, regulation citation, quote, or case citation in the vaclaims code or its outputs. Use whenever code will cite 38 C.F.R., quote a regulation, or name a court case.
---

# Add a legal rule

AGENTS.md rules, applied every time:

1. Find the paragraph: `python -m vaclaims search "<words>"`, then `python -m vaclaims cite <section(paragraph)>`.
   Cite the most specific paragraph that states the rule, for example `3.310(b)`, not `3.310`.
2. Quote only what `cite` prints, exactly. In code use `default_cfr().quote("<cite>")` rather than a pasted copy
   when the full text is shown. Never paraphrase inside quotation marks.
3. Put the citation next to the rule in the code (`citation="3.310(b)"` or `"38 C.F.R. § 3.310(b)"` in the text).
4. Add a test that the citation resolves: `self.assertTrue(default_cfr().exists("<cite>"))`, or loop over every
   citation the new code emits (see `test_citations_exist` in `tests/test_vaclaims.py`).
5. Cases and statutes are not in the data. For a case, add a row to `CASE_LAW.md` (citation, the holding relied on,
   the module) marked **Not verified**, then run the `verify-case-citation` skill. `CaseLawTests` fails if a case
   named in `vaclaims/` is missing from `CASE_LAW.md`. Statutes (38 U.S.C.) go in the note under the table.
6. Heuristics (rubric weights, levels, margins) are not law: label them as heuristics in any output.
7. Run the tests and pyflakes.
