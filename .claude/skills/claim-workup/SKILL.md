---
name: claim-workup
description: Work up a veteran's VA disability claim from documents to next step with the vaclaims toolkit. Use when someone brings their own claim, records, or decision letter and wants to know where they stand and what to do.
---

# Claim work-up

Order matters; each step feeds the next. Real files stay in `private/` (never committed).

1. Privacy first: if any text will go to an outside AI, run `python -m vaclaims deid redact <file> --name "<names>"`
   and read the result. Never ask for Social Security or VA file numbers.
2. Discover what to claim: `python -m vaclaims discover` (service history), `python -m vaclaims secondary <DC>` for
   each service-connected code, and `python -m vaclaims special` (TDIU, SMC, temporary 100%).
3. Pick the theory: `python -m vaclaims theory` (use the `theory-review` skill).
4. Read the documents: `python -m vaclaims intake <file> --theory <t>` for each, then the `evidence-review` skill for
   a fact-by-fact timeline.
5. What is missing: `python -m vaclaims inventory` lists each element's status and what to request.
6. Strength: `python -m vaclaims strength <claim.json> --docs ...` (service connection) or with `claim_type`
   `increased_rating` / `tdiu`. Levels are heuristics, never a chance of winning.
7. Worth: `python -m vaclaims whatif <current ratings> --add "<condition>=<rating>"`.
8. If there is a decision: `python -m vaclaims audit <letter> --context <json>`, then `options` for the review lane,
   `cue` if final, and `rebuttal-session` for the memo.
9. Deadlines: `python -m vaclaims deadlines`.
10. File: the `claim-package` skill.

Report back in plain language: what is strong, what is missing, the next three actions, and the deadlines. Say it
is not legal advice and that an accredited representative can confirm.
