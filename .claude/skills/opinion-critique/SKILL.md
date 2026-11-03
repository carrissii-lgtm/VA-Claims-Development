---
name: opinion-critique
description: Critique a VA examiner's opinion or C&P exam for missing rationale, unsupported conclusions, factual errors, and adequacy, and explain the effect on probative weight. Use when a negative VA opinion or exam needs answering.
---

# Opinion and exam critique

Replaces the general negative-va-opinion-critique prompt for work in this repository.

1. Run `python -m vaclaims exam <report> --theory <t>` (and `--section` for the rating section). It checks the
   defects the toolkit knows, with their authority.
2. Run `python -m vaclaims nexus review <opinion>` when the exam includes a nexus opinion.
3. Then read the opinion yourself for what the scans cannot see, and for each item quote the opinion with page:
   - Did it address every theory raised (causation and aggravation for secondary claims, § 3.310(a) and (b))?
   - Does the rationale explain, or only conclude? Does it rest on an accurate history (records, lay statements)?
   - For joints and spine: range of motion, pain, flare-ups, repeated use (§§ 4.40, 4.45, 4.59).
   - Factual errors: compare with the `evidence-review` timeline.
4. Explain each defect's effect on weight using the rubric's factors (competence, factual accuracy, rationale);
   cite only cases listed in `CASE_LAW.md`.
5. Feed confirmed defects into `python -m vaclaims rebuttal-session`. Do not write medical conclusions yourself.
