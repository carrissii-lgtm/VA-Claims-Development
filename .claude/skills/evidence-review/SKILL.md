---
name: evidence-review
description: Extract every relevant fact from a veteran's records into a dated, sourced timeline with diagnoses, favorable and unfavorable evidence, and treatment gaps, in the toolkit's evidence format. Use for evidence extraction, diagnosis identification, favorable or unfavorable evidence, or a claim timeline.
---

# Evidence review

Replaces the general evidence-extraction, diagnosis-identification, favorable-evidence-finder,
unfavorable-evidence-finder, and timeline-builder prompts for work in this repository.

Rules: quote the record exactly with document and page; no speculation, no diagnosis the record does not state, no
facts filled in. Work on de-identified copies (`python -m vaclaims deid redact`).

1. Run `python -m vaclaims intake <file> --theory <t> --json` on each document for its type, the elements it speaks
   to, and its rubric weight.
2. For each document, record entries: date, source document and page, provider, exact quote, what it shows, and which
   claim element it supports or undercuts (`python -m vaclaims theory <t>` lists the elements).
3. Diagnoses: condition, ICD code if written, first and latest documentation, and the records. Keep diagnoses,
   symptoms, and objective findings separate.
4. Favorable and unfavorable: tag each entry. Unfavorable includes normal findings, denied symptoms, contradictions,
   alternative causes, and treatment gaps; list them without rebutting (the rebuttal tools do that).
5. Timeline: sort all entries by date; mark gaps in treatment and periods with no records.
6. Output evidence in the toolkit's format (`examples/secondary_claim.json`: `kind`, `favorable`, rubric `ratings`)
   and run `python -m vaclaims assess <file>` so the rubric, not judgment, does the weighing. Rubric weights are
   heuristics; say so.
