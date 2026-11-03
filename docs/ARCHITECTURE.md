# Architecture and planned features

How the toolkit fits together today, the claim-strength framework to build next, and scaffolding for features that
are designed but not built. Everything runs locally for now. Regulation citations here resolve in the Title 38 data
(a test checks this); case law is listed in `CASE_LAW.md` with its verification status.

## 1. How it fits together today

```
Uploads (text)          Rules (38 C.F.R.)             Outputs
--------------          -----------------             -------
decision letter ─┐      cfr.py (regulation text)      report.md (claim.py)
VA exam report   │      schedule.py (Part 4 codes)    rebuttal memo / session
nexus letter     ├─► intake.py ─► inventory.py ─►     nexus draft and checklist
lay statements   │        │           │               statements (memo or form)
service records ─┘        ▼           ▼               C&P prep sheet
                     reviews:     service_connection  filing package and check
                     nexus, exam, (elements) +        deadlines (.ics)
                     statements,  evidence.py
                     decision     (weighing, § 3.102)
```

- **Rules layer:** `cfr.py`, `schedule.py`, `ratings.py`, `hearing.py`, `service_connection.py`, `discovery.py`,
  `special_ratings.py`, `protection.py`, `deadlines.py`, `review_options.py`. Pure functions over the regulation
  text; no AI.
- **Evidence layer:** `intake.py` classifies documents; `nexus.py`, `exam_review.py`, `statements.py`, and
  `decision_letter.py` review them; `evidence.py` weighs them; `inventory.py` assembles them per element.
- **Output layer:** `claim.py`, `rebuttal.py`, `rebuttal_session.py`, `letter.py`, `cp_prep.py`, `package.py`.
- **AI boundary:** AI (ChatGPT via `prompts/`, or Claude via `--ai`) only writes prose or reads documents. Its output
  always passes back through a check: `nexus review`, `verify_reading`, or user confirmation in the rebuttal session.

## 2. Claim strength meters (built: `vaclaims/strength.py`)

### Principles

1. **Follow the decision path.** Each meter answers one question VA or the Board decides, so a weak meter points to
   the exact question the claim would lose on.
2. **The weakest element decides.** A single missing element defeats service connection, so the headline is the
   weakest element meter, never an average.
3. **Every meter shows its evidence, its regulation, and the next step to raise it.**
4. **No percentage chance of winning.** Weights are this project's heuristics, not a prediction (see
   `evidence.py`). Meters use plain levels: established, strong, adequate, weak, missing.
5. **Recompute on every upload:** intake, then inventory, reviews, and checks run again.

### Three headline meters

| Headline | Question | Built from |
| --- | --- | --- |
| **Will it be granted?** | Is every element established, after weighing? | The element meters (claim-type specific), adjusted by meter W |
| **What is it worth?** | What rating, from what date? | Meters R and D |
| **Is it ready to file?** | Right review option, open, and a complete file? | Meters L and F |

### Element meters, by claim type

The element meters switch with the claim type; the toolkit already knows each theory's elements
(`service_connection.THEORIES`).

| Claim type | Element meters | Authority |
| --- | --- | --- |
| Direct | Current disability · In-service event · Medical link | § 3.303(a), (d) |
| Secondary | Current disability · Service-connected condition · Causation or aggravation, with baseline | § 3.310(a), (b) |
| Presumptive | Qualifying service or exposure · Listed disease · Manifested in time | § 3.307(a); § 3.309 |
| PTSD | DSM-5 diagnosis · Stressor (verified, or a relaxed standard applies) · Link to the stressor | § 3.304(f); § 4.125(a) |
| Aggravation of a preservice condition | Preexisting condition · Increase in service · Not natural progress | § 3.306(a); § 3.304(b) |
| Gulf War | Southwest Asia service · Qualifying illness · Objective indications | § 3.317(a), (e) |
| Increased rating | Current severity against the code's criteria · Worsening since the last rating · Date the increase is shown | Part 4 code; § 3.400(o)(2) |
| TDIU | Percentage thresholds · Unable to work | § 4.16(a), (b) |

What each element meter checks:

- **Current disability:** a diagnosis, or persistent or recurrent symptoms, from a competent source (§ 3.159(a));
  DSM-5 for mental conditions (§ 4.125(a)); surgical residuals, including scars (§ 4.118).
- **In-service event:** service records, a binding favorable finding (§ 3.104(c)), combat (§ 3.304(d)), presumed
  exposure (§ 3.307(a)), or PTSD stressor rules (§ 3.304(f)), including personal-assault markers (§ 3.304(f)(5)).
- **Link:** the route that applies: a medical opinion; causation and aggravation with a baseline (§ 3.310(b));
  continuity of symptoms only for chronic diseases listed in § 3.309(a) (§ 3.303(b)); or a presumption, which needs
  no opinion.

### Meters shared by every claim type

| Meter | What it measures | Authority | Built from |
| --- | --- | --- | --- |
| **W. Weight and credibility** | Favorable against unfavorable evidence on each element: competence, credibility, thoroughness, precision, relevancy; adequacy of VA's exam; benefit of the doubt | § 3.159(a); § 3.102; § 4.2; §§ 4.40, 4.45, 4.59; § 4.126(a) for mental claims | `evidence.py`, `exam_review.py`, `statements.py`, `nexus.py` |
| **R. Rating level** | The tier the evidence supports under the code's own criteria, what is missing for the next tier, and special ratings | § 4.7; § 4.10; § 4.16; § 3.350 | `schedule.py`, `cp_prep.py`, `special_ratings.py`, `hearing.py` |
| **D. Effective date** | The earliest date supported, and whether it is protected | § 3.155(d)(1)(ii); § 3.400(b)(2)(i); § 3.2500(h) | `deadlines.py` |
| **L. Review-option eligibility** | The right option for the situation, still open; new and relevant evidence for a Supplemental Claim; no new evidence in a Higher-Level Review | § 3.2501; § 3.2601(f); § 20.203(b) | `review_options.py` |
| **F. File readiness** | Statements certified, no doctor or writer blanks, correct forms | § 3.200(b) | `package.py` |

### M21-1 alignment

VA's M21-1 manual uses the same three elements and weighs evidence by competency, credibility, thoroughness,
precision, and relevancy; meter W names those factors so the meters read the way a rater thinks. The manual guides
regional office raters but does not bind the Board (§ 20.105), so the meters anchor to the regulations and cite the
M21-1 only as guidance once its text is added (see section 3.7).

### Interface

```
strength(claim, documents) -> {
  "headline": {"granted": level, "worth": {"rating": tier, "effective_date": date}, "ready": level},
  "meters": [{"key", "level", "evidence": [document/page], "authority": [citations], "next_step"}],
  "claim_type": "...",
  "notes": ["heuristic, not a prediction"]
}
```
CLI: `python -m vaclaims strength claim.json --docs private/*.txt [--json]`.

## 3. Planned features (scaffolding, not built)

Each entry gives where it plugs in, its interface, the rules it must keep, and what has to be true before it ships.

### 3.1 Removing identifiers before AI (built: `vaclaims/deid.py`)

- **Plugs in:** one function every AI handoff passes through: the `prompts/` workflows and the `--ai` options.
- **Interface:** `deidentify(text) -> (clean_text, key)` and `reidentify(text, key)`; the key stays local in
  `private/`.
- **Rules:** names, Social Security and VA file numbers, birth dates, addresses, and phone numbers replaced with
  placeholders; never sent, never committed.
- **Before shipping:** tested on de-identified real documents; reviewed for missed identifier formats.

### 3.2 Hosted service for ChatGPT

- **Plugs in:** wraps existing commands one-to-one (intake, inventory, rebuttal session tools, ratings, deadlines).
- **Interface:** an HTTP API plus the OpenAPI description a Custom GPT Action needs; tool definitions already exist
  (`rebuttal-session tools --format openai`).
- **Rules:** identifiers removed first (3.1); per-user storage; no documents kept longer than needed.
- **Before shipping:** hosting, authentication, a privacy policy, and the compliance review (3.3).

### 3.3 Compliance review for the business

- **Scope:** who may assist and charge (§ 14.629), fee rules (§ 14.636(c), (f)), and state laws on unaccredited
  claim help.
- **Output:** a checklist of what the product may do and charge for.
- **Before shipping:** an attorney's review; this is guidance for the owner, not a toolkit feature.

### 3.4 Symptom diary for increased ratings (built: `vaclaims/diary.py`)

- **Plugs in:** feeds meter R, C&P prep, and the evidence inventory.
- **Interface:** dated entries mapped to the diagnostic code's criteria (flare-ups, episodes, missed work).
- **Rules:** entries are the veteran's own observations (§ 3.159(a)(2)); certified when submitted (§ 3.200(b)).

### 3.5 Survivor benefits (built: theories `cause_of_death` and `dic_total_disability`)

- **Scope:** dependency and indemnity compensation and service-connected cause of death (§ 3.5; § 3.312).
- **Plugs in:** new theory entries in `service_connection.THEORIES`; reuses evidence weighing and statements.

### 3.6 Accuracy evaluation on real cases (framework built: `vaclaims/evaluate.py`; real cases still needed)

- **Interface:** a folder of de-identified real decision letters, exams, and records with expected results; a
  command that reports how often intake, the letter reader, and the exam review get them right.
- **Before shipping:** real documents de-identified (3.1) and kept out of the repository.

### 3.7 Data still missing

- **M21-1 manual:** sections mapped to each meter, labeled as guidance (needs VA's KnowVA site allowed).
- **Compensation rates:** yearly tables, for back pay (updated each December).
- **Statute text:** 38 U.S.C., so statute citations can be verified like regulations.
- **Fillable forms:** VA's original fillable PDFs.
- **PDF and scanned input:** text extraction and OCR for intake.
- **Automatic updates:** a monthly scheduled `fetch` and `changes` run.
