---
name: theory-review
description: Identify which service-connection theories fit a veteran's facts and what evidence each still needs. Use when choosing between direct, secondary, aggravation, presumptive, or other theories.
---

# Theory review

Replaces the general legal-theory-builder prompt for work in this repository.

1. `python -m vaclaims theory` lists the theories; `python -m vaclaims theory <key>` gives each one's elements with
   their citations. `python -m vaclaims presumptive` and `discover` cover presumptions.
2. For each theory that could fit, list per element: the evidence for it and against it (from the `evidence-review`
   timeline) and what is still needed (`python -m vaclaims inventory`).
3. Use the strength meters for an overall reading. Never give a likelihood or percentage of success; describe
   which element is weakest and what would strengthen it.
4. Theories can be pursued together; note that a new theory can support a Supplemental Claim (§ 3.2501).
