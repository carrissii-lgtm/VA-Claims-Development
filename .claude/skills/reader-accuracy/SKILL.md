---
name: reader-accuracy
description: Measure the document readers before and after a change. Use when changing vaclaims/decision_letter.py, intake.py, exam_review.py, or their patterns.
---

# Reader accuracy check

1. Before editing, record the baseline: `python -m vaclaims evaluate > <scratch>/before.md`, and if real
   de-identified cases exist, `python -m vaclaims evaluate private/eval > <scratch>/before_private.md`.
2. Make the change.
3. Run the same commands into `after*.md` and compare (`diff`). Every check that passed before must still pass.
4. Add a case for the bug being fixed: a fictional document and expected results in `examples/eval/` (marked
   "(sample)"), or a de-identified real one in `private/eval/` (never committed).
5. Report the before and after counts in the PR body. Fictional samples only show the format; say so.
