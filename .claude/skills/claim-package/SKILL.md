---
name: claim-package
description: Assemble a VA claim filing package with an issue statement, history, timeline, evidence, nexus analysis, response to negative opinions, remaining weaknesses, and forms. Use when the veteran is ready to file.
---

# Claim package

Replaces the general final-claim-package prompt for work in this repository.

1. `python -m vaclaims package <claim.json> --docs ... --out-dir private/<case>/` builds the package and checklist
   (add `--tdiu`, `--aid-attendance`, `--records-release` when they apply). Confirm form numbers on va.gov.
2. Fill the sections from tool output, not new prose: issue statement (theory and elements), history and timeline
   (`evidence-review`), evidence by element (`inventory`), nexus (the clinician's signed letter), response to
   negative opinions (`rebuttal-session` memo), and remaining weaknesses (strength meters' weak and missing items).
3. State adverse evidence as plainly as favorable evidence; no advocacy the record does not support.
4. Run the `privacy-check` skill if anything will be committed, and keep the package in `private/`.
