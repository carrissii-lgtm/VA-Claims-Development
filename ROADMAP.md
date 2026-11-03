# Roadmap

Built so far: see the module table in README.md. Below is the end-to-end review of a claim, from the first
document upload to submission and beyond, with what is still missing. Every item must cite the Title 38 paragraph
it applies (all paragraphs named here resolve in `data/govinfo/ECFR-title38.xml`), with a test that it does.
Case law is not in the data; items that rely on it say "case law, verify" and must be checked (for example with a
CourtListener connector) before they ship.

## Priority order for the next sessions

1. ~~**Deadlines and effective dates.**~~ Done: `vaclaims/deadlines.py`.
2. ~~**Rebuttal memo** (stage F4), with the **C&P exam adequacy review** (E2) it builds on.~~ Done:
   `vaclaims/rebuttal.py`, `vaclaims/exam_review.py`.
3. ~~**Document intake and weighing** (stage A below).~~ Done: `vaclaims/intake.py`, with PDF and scanned-image
   input and page-level source tracing in `vaclaims/documents.py` (pypdf and Tesseract, both optional).
4. ~~**Condition discovery from service history** (B1).~~ Done: `vaclaims/discovery.py`.
5. ~~**Evidence inventory and records requests** (C1, C2, C3).~~ Done: `vaclaims/inventory.py`.
6. ~~**Filing package builder** (D1-D3).~~ Done: `vaclaims/package.py` (form numbers to confirm on va.gov).
7. ~~**Separate ratings without pyramiding** (F2) and **rating protection** (G2).~~ Done: `vaclaims/protection.py`
   (double-counting under a shared formula and the amputation limit; symptom-level overlap still needs review by hand).
8. ~~**Failure-to-report warning** (E1).~~ Done: every C&P prep sheet (`vaclaims/cp_prep.py`).
9. ~~**Decision-letter AI mode** (F1).~~ Done: `read-letter --ai`; findings and reasons the model returns are kept
   only if they appear in the letter.
10. **Fill-ins** (section H), as data becomes available.
12. ~~**Interactive rebuttal session**~~ Done: `vaclaims/rebuttal_session.py` (chat-ready tools; points confirmed with
    the user before they enter the memo).
11. ~~**Citation list**~~ Done: `vaclaims/citations.py` (`python -m vaclaims citations`).
13. ~~**Decision audit**~~ Done: `vaclaims/decision_audit.py` (`python -m vaclaims audit`); feeds the review-option
    chooser and points to the rebuttal session.
15. ~~**What-if planner and secondary conditions**~~ Done: `vaclaims/whatif.py`, `vaclaims/secondary.py`.
17. ~~**Evidence validation module**~~ Done: `evidence_validation/` (versioned JSON interface, rules, 18 fictional
    cases, history, integration example). Separate acceptance steps remain: dashboard integration and testing on
    unfamiliar records.
16. ~~**Skills and scripts**~~ Done: 15 skills in `.claude/skills/`, `scripts/diff_derived.py`, `scripts/privacy_scan.py`.
14. ~~**Chat tools for the new features**~~ Done: `vaclaims/chat_tools.py` (`python -m vaclaims chat-tools`) and
    `prompts/decision_audit.md`.

Next session: pick from "Remaining: needs an outside input" below; the next to unblock is the hosted service so
ChatGPT can call the tools live (choose a host), then real de-identified cases in `private/eval/` to measure accuracy
on real documents, including OCR'd scans.

## Planned, not built

`docs/ARCHITECTURE.md` holds the design for the next features so they can be picked up without redesigning:

- **Claim strength meters** (section 2): three headline meters (granted, worth, ready) over element meters that
  switch with the claim type, plus shared meters for weight and credibility, rating level, effective date,
  review-option eligibility, and file readiness. Built: `vaclaims/strength.py` (claim types covered: the
  service-connection theories, increased ratings, and TDIU).
- **Scaffolding** (section 3). Built: identifier removal (`vaclaims/deid.py`), symptom diary (`vaclaims/diary.py`),
  survivor benefits (§§ 3.312, 3.22 theories), accuracy evaluation (`vaclaims/evaluate.py`; real de-identified
  cases still needed in `private/eval/`), and a monthly regulation check (`.github/workflows/regulation-check.yml`).

## Remaining: needs an outside input

Each item below waits on something the repository cannot supply by itself.

| Item | What it waits on |
| --- | --- |
| Fillable VA forms | The original fillable PDFs from va.gov |
| Back pay estimates | VA's yearly compensation rate tables |
| Statute citations verified like regulations | 38 U.S.C. text from govinfo |
| M21-1 procedures | The M21-1 manual (guidance, not binding law) |
| Hosted service for ChatGPT | A host and an account to run it |
| Compliance review | An accredited attorney or agent to review outputs and disclaimers |
| Accuracy on real documents | Real, de-identified cases in `private/eval/` |

## A. Upload and intake: classify each document and weigh it

When a veteran uploads a document, identify its type, extract what it shows, attach it to the claim elements it
bears on, and give it starting rubric ratings, with the reason for each.

| Document | What it establishes | How to weigh it | Authority |
| --- | --- | --- | --- |
| DD-214 / service records | Service dates, character of discharge, locations, decorations (combat) | Official record; high on service and dates; combat decorations trigger the relaxed in-service standard | § 3.203; § 3.304(d) |
| Service treatment records | In-service injury, disease, complaints | Made at the time, so strong on timing; silence is not proof nothing happened | § 3.303(a); absence of records: case law, verify |
| Personnel records | Duties, locations, behavior changes | Strong for exposure and stressors; in personal-assault PTSD, markers such as transfer requests or performance changes count | § 3.304(f)(5) |
| VA and private treatment records | Current diagnosis, symptoms, course | Strong on diagnosis and severity; weight depends on detail and timing | § 3.159(c)(1)-(2); § 4.2 |
| VA examination (C&P) | Diagnosis, severity, VA's nexus opinion | Run the nexus review in reverse: rationale, accurate history, lay evidence considered, flare-ups and joint testing | § 4.2; § 4.40; § 4.45; § 4.59; adequacy: case law, verify |
| Private medical opinion (nexus letter) | Link to service | Existing `nexus review` | § 3.159(a)(1) |
| Disability Benefits Questionnaire filled out by a private provider | Severity on VA's own criteria | Compare its findings against the diagnostic code's criteria (`vaclaims/schedule.py`) to show which rating level it supports | Part 4 diagnostic code |
| Lay and buddy statements | Events, symptoms, onset, changes | Existing `statement review` and `weigh_statement` | § 3.159(a)(2); § 3.200(b) |
| Medical literature | General causal link | Weak alone; stronger when a clinician applies it to the veteran's facts | case law, verify |
| VA decision letter / rating code sheet | What was decided, favorable findings, current ratings | Existing `read-letter`; also check VA's combined rating and effective date against `ratings.py` and `deadlines.py` | § 3.103(f); § 3.104(c) |
| VA notice letters (duty to notify, records not obtained) | What VA still needs; records VA could not get | Turn into to-do items with response dates | § 3.159(b)(1); § 3.159(e)(1) |

Build notes:
- Inputs are PDFs and images. Text PDFs can be read with a PDF library; scanned records need OCR or the optional
  Claude reader (vision and document input), which would also handle classification. Keep a no-AI path for text
  documents.
- Uploaded documents are real veterans' records: they belong in `private/` and must never be committed.
- Record where each fact came from (document and page), so every finding can be traced back for the reviewer.

## B. Before filing

1. **Condition discovery from service history.** From where and when the veteran served, list the presumptive
   conditions that apply: herbicide locations (§ 3.307(a)(6)), Camp Lejeune (§ 3.307(a)(7)), burn-pit locations
   (§ 3.320(a)(5)), Southwest Asia (§ 3.317(e)), radiation (§ 3.309(d)). Also suggest secondary conditions only
   where the Board corpus or a clinician supports them; never as medical advice.
2. **Intent to File reminder.** Already in `deadlines`; add a prompt to file one first when evidence is not ready
   (§ 3.155(b)).

## C. Evidence development

1. **Evidence inventory.** For each element of each claimed condition, show what is in hand (from stage A), its
   weight, and what is missing, using `service_connection.assess`.
2. **Records requests.** List the records VA must help obtain (§ 3.159(c)(1)-(3)) and the authorization the
   veteran signs for private records, with follow-up dates; flag VA's notice that records could not be obtained
   (§ 3.159(e)(1)).
3. **PTSD personal-assault markers.** A checklist of the alternative evidence § 3.304(f)(5) accepts.

## D. Filing package

1. **Package builder.** One folder per claim: the claim form worksheet (conditions, theory, diagnostic code for
   each), evidence index with page references, nexus letters, statements, and a cover memo, in a sensible order.
2. **Form selection.** Which VA forms the claim needs (claim, Intent to File, records authorization, TDIU,
   aid and attendance, PTSD stressor statement); form numbers and versions to be confirmed on va.gov and added to
   `data/forms/` as fillable PDFs.
3. **Pre-submission check.** Before filing: every element has evidence, every statement is certified (§ 3.200(b)),
   every nexus letter passes review, no `[DOCTOR: ...]`/`[WRITER: ...]` items remain, and deadlines are met.

## E. The C&P exam

1. **Failure to report.** Warn that missing an exam without good cause can lead to denial or reduction (§ 3.655),
   and how to reschedule.
2. **Exam adequacy review.** Apply the nexus-letter checks to the VA examiner's report, plus Part 4 requirements:
   pain on motion and repeated use (§§ 4.40, 4.45, 4.59), flare-ups (case law, verify), and whether the exam
   considered lay statements. Feeds the `inadequate_exam` problem in the review chooser.

## F. After the decision

1. **Decision-letter AI mode.** Optional Claude reader for letters the pattern matcher misses.
2. **Separate ratings without pyramiding.** Flag symptoms that can be rated separately (§ 4.14), the amputation
   rule (§ 4.68), and when the higher of two ratings applies (§ 4.7).
3. **Rating check.** Recompute VA's combined rating and effective date from the code sheet and flag differences.

4. **Rebuttal memo.** Answers a negative VA exam opinion or denial point by point: what VA said, why it is wrong,
   the Title 38 paragraph and verified case (CASE_LAW.md), and the evidence that shows it. Then the favorable
   findings that bind VA (§ 3.104(c)), noting that a conceded element, such as a conceded in-service event, need not
   be proven again and a nexus letter can treat it as established; benefit of the doubt (§ 3.102); the relief
   requested; certification (§ 3.200(b)); and an enclosed-evidence list. Formatted for the chosen lane: Supplemental
   Claim attachment, Higher-Level Review informal-conference talking points, or Board submission.
   - **Evidence VA overlooked.** When the decision calls the service records silent but they show treatment,
     surgeries, or diagnoses, cite each document and page for a Higher-Level Review (§ 3.2601(f), (h), (i)); if the
     records were never obtained, that is a duty-to-assist error (§ 3.159(c)(2); § 3.2601(g)).
   - **Exam owed.** Whether VA owed an exam or opinion (§ 3.159(c)(4)(i)) when the file had a conceded event plus
     persistent or recurrent symptoms.
   - **Surgical residuals.** When a denial cites no diagnosis, check residuals of in-service surgery, including scars
     (§ 4.118, DCs 7800-7805), as current disabilities.

## G. After a grant

1. **Increased ratings.** Watch for worsening; effective dates for increases (§ 3.400(o)(2)).
2. **Rating protection.** Proposed reductions (§ 3.105(e)), and the 10-year (§ 3.957) and 20-year (§ 3.951)
   protections.

## H. Fill-ins: data the toolkit still lacks

| Gap | What is needed | Source |
| --- | --- | --- |
| ~~Hearing-loss tables (DC 6100)~~ | Done: `vaclaims/hearing.py`, transcribed from the eCFR images | `data/govinfo/ECFR-title38-graphics.zip` |
| ~~16 diagnostic codes marked `needs_review`~~ | Done: parser fixes; eye codes default to the eye formula (marked inferred) | `data/derived/diagnostic_codes.json` |
| Fillable VA forms | The original fillable PDFs (the uploaded ones are flattened) | va.gov forms pages |
| Compensation rate tables | Yearly dollar rates, for back pay estimates | VA's published rates, updated each December |
| Statute text | 38 U.S.C. (for example §§ 1116, 1154, 5103A, 7266) so statute citations can be verified like regulations | govinfo U.S. Code bulk data |
| Case law verification | Done for 10 of 12 cases (see `CASE_LAW.md`); Bloom v. West and Lynch v. McDonough still unverified | CourtListener or another legal database |
| M21-1 manual | VA's internal procedures manual, which raters follow day to day | VA Knowledge Management portal (not binding law; label as guidance) |
| Larger Board corpus | More decisions, including grants and denials across conditions, to tune the rubric weights | Board decision search |
