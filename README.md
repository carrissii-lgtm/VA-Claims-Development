# VA-Claims-Development

Tools for developing VA disability claims, built directly on the text of 38 C.F.R. (Title 38) and on Board of
Veterans' Appeals decisions annotated by the Hofstra Law, Logic & Technology Research Lab.

**Not legal or medical advice.** The rubric weights are this project's heuristics, not law. Check every citation,
especially case law, before relying on it in a filing.

## What it does

| Piece | Module | What you get |
| --- | --- | --- |
| Citation lookup | `vaclaims/cfr.py` | Exact regulation text for any Title 38 citation, down to the paragraph (`3.159(c)(4)(i)`), plus full-text search including rating tables |
| Rating engine | `vaclaims/ratings.py` | Combined ratings under § 4.25 and the § 4.26 bilateral factor, with each step shown; tested against every cell of § 4.25 Table I |
| Diagnostic codes | `vaclaims/schedule.py` | All Part 4 diagnostic codes with criteria and percentages, shared formulas (mental, spine, heart, eye, skin…), and "rate under" pointers |
| Service connection | `vaclaims/service_connection.py` | Element checklists for direct, PTSD, secondary, presumptive (chronic, herbicide, Camp Lejeune, POW, Gulf War, burn pits), aggravation, and survivor benefits (service-connected cause of death, § 3.312; long-term total rating, § 3.22), each element tied to its paragraph |
| Evidence rubric | `vaclaims/evidence.py` | Probative-weight scoring (competence, factual accuracy, rationale, certainty, consistency, timing, plausibility) and element weighing under the benefit-of-the-doubt rule, § 3.102 |
| Nexus letters | `vaclaims/nexus.py` | A printable checklist for the clinician, tailored to the theory (ready-made in `examples/nexus_checklists/`), and a review of a draft letter that flags hedging, a missing standard or rationale, unanswered causation/aggravation, and more |
| Letter drafts | `vaclaims/letter.py` | A draft nexus letter built from the veteran's intake for the clinician to edit and sign only if they agree; medical judgment, findings, and literature are left as `[DOCTOR: ...]` items. Optional Claude polish (`--ai`) |
| Statements | `vaclaims/statements.py` | Drafts a veteran's statement in support (21-4138) or a lay/witness statement (21-10210) from first-hand facts, as a certified memo (no form required for evidence; § 3.200(b) certification) or laid out for the form, with an authority block citing the regulations and court decisions on lay evidence; reviews statements and weighs them per claim element (competence, consistency with the record, timing) |
| Review options and CUE | `vaclaims/review_options.py` | After a decision: ranks Supplemental Claim, Higher-Level Review, and the three Board dockets by what went wrong, with forms, deadlines, and effective-date effects; screens alleged clear and unmistakable error against § 3.105(a) and § 20.1403; quotes the law as it read on the decision date |
| C&P exam prep | `vaclaims/cp_prep.py` | For any diagnostic code: what each rating level requires, what the examiner must record (range of motion, METs, PFTs, episode counts…), the Part 4 exam rules that apply, and a checklist for the veteran |
| Decision letters | `vaclaims/decision_letter.py` | Reads a VA decision letter: issues decided, binding favorable findings (§ 3.104(c)), and reasons for denial, which feed the review-option chooser |
| Special ratings | `vaclaims/special_ratings.py` | Screens for TDIU (§ 4.16), temporary 100% (§§ 4.29, 4.30), extraschedular referral (§ 3.321(b)), and special monthly compensation (§§ 3.350, 3.352) |
| Deadlines | `vaclaims/deadlines.py` | Every dated deadline (Intent to File, one year from separation, review windows, Board evidence window) and an estimated effective date (§§ 3.155, 3.400), with a calendar file for Google Calendar |
| Condition discovery | `vaclaims/discovery.py` | From service locations and dates, the presumptive exposures that apply (Vietnam, Korean DMZ, C-123, Camp Lejeune, Southwest Asia, post-9/11 burn-pit locations, POW) and the conditions presumed for each |
| Citations | `vaclaims/citations.py` | Every Title 38 paragraph and court case the toolkit cites, where it is used, and whether it resolves or is verified; Markdown or JSON, optionally with the regulation text |
| Exam review | `vaclaims/exam_review.py` | Adequacy review of a VA examination: missing rationale, ignored lay evidence, speculation, aggravation not addressed, and for joints, flare-ups and pain on repeated use (§§ 4.40, 4.45, 4.59) |
| Rebuttal memo | `vaclaims/rebuttal.py` | Point-by-point rebuttal of a denial or negative exam: overlooked evidence by page, records VA never obtained, an exam VA owed, surgical residuals, exam defects, binding favorable findings (§ 3.104(c)), and benefit of the doubt, formatted for a Supplemental Claim, Higher-Level Review, or Board appeal |
| Document intake | `vaclaims/intake.py` | Classifies an uploaded document (decision letter, VA notice, C&P exam, private opinion, DD-214, personnel record, service treatment record, lay statement, treatment record, literature), attaches it to the claim elements it bears on, and gives it a starting weight with reasons, running the matching review |
| Evidence inventory | `vaclaims/inventory.py` | Per claim element: the uploaded documents and their weights, the element's status, and what to get next, including records VA must help obtain (§ 3.159(c)) and the § 3.304(f)(5) alternative evidence for personal-assault PTSD |
| Filing package | `vaclaims/package.py` | Evidence index, cover memo, the forms the claim likely needs, and a pre-submission check: every element supported, no unfilled doctor or writer items, statements certified, nexus letters passing review, a review option still open |
| Rating protection | `vaclaims/protection.py` | When ratings become protected (5-year stabilization § 3.344, 10-year service connection § 3.957, 20-year level § 3.951), deadlines after a proposed reduction (§ 3.105(e), (i)), double-counting under a shared formula (§ 4.14), and the amputation limit (§ 4.68) |
| Hearing loss | `vaclaims/hearing.py` | DC 6100 ratings from audiogram results: § 4.85 Tables VI, VIa, and VII (transcribed from the eCFR images) and the § 4.86 exceptional patterns |
| Rebuttal session | `vaclaims/rebuttal_session.py` | Interactive rebuttal for a chat interface: proposes points from the documents, asks the user one question at a time, accepts the user's own disagreements, and renders a memo from confirmed points only; `TOOLS` gives the function definitions for Claude or ChatGPT tool use |
| Chat tools | `vaclaims/chat_tools.py` | Function definitions and a dispatcher so ChatGPT or Claude can run the decision audit, the strength meters, and the rebuttal session |
| Documents | `vaclaims/documents.py` | Reads text files, PDFs (pypdf), and scans or images (Tesseract OCR) page by page, so quotes carry their page number; used by intake, read-letter, audit, exam, nexus review, statement review, and evaluate. The libraries are optional |
| Evidence validation | `evidence_validation/` (standalone package) | Checks a reader's extracted findings against their sources before anything uses them: exact quotes on the cited page, support for the specific value, condition, side, date, and testing context, attribution, omitted favorable findings, stale sources, review records, and checklist exclusions. Returns specific problems, never a score; see its README |
| Symptom diary | `vaclaims/diary.py` | Dated entries of the veteran's own observations, summarized as the rates the code's criteria use (attacks per month, episodes per year, weeks incapacitated) beside those criteria, with a certification for submission |
| Claim strength | `vaclaims/strength.py` | Three headline meters (will it be granted, what is it worth, is it ready) over element meters for the claim's theory (service connection, increased rating, or TDIU) and meters for weight and credibility, rating, effective date, review option, and readiness; each with its regulation and next step; never a percentage of winning |
| Decision audit | `vaclaims/decision_audit.py` | Overall check of a decision letter: notice contents (§ 3.103(f)), benefit of the doubt (§ 3.102), higher of two ratings (§ 4.7), staged ratings, evidence and lay statements considered, functional loss (§§ 4.40, 4.45, 4.59), duty to assist, favorable findings, undecided issues, effective date, pyramiding, combined math, and unemployability; each result points to the review that fits |
| What-if planner | `vaclaims/whatif.py` | Which new claim or increase would raise the combined rating most (§ 4.25), with how far the combined value is from rounding up |
| Secondary conditions | `vaclaims/secondary.py` | Conditions the regulation presumes follow an amputation or TBI (§ 3.310(c), (d)) and the schedule's directions to rate associated conditions separately; no guessed medical links |
| Identifier removal | `vaclaims/deid.py` | Replaces Social Security, VA file and claim numbers, DoD ID (EDIPI), service and medical record numbers, birth dates, street addresses and PO boxes, city/state/ZIP, phone numbers, emails, names that follow a label or title ("Veteran:", "Dear", "Dr.", "SGT", "spouse"), and listed names with placeholders, and restores them afterward; the key stays local. Does not catch a bare name with no cue word unless you list it; read before sending |
| Cloud gate | `vaclaims/cloud_gate.py` | The only path to a cloud model. Every `--ai` call redacts locally first, refuses to send if anything identifier-shaped remains, and restores the real values in the reply. Chat tool results are redacted too. Tests fail if any other module calls a model directly |
| Accuracy evaluation | `vaclaims/evaluate.py` | Runs the letter reader, intake, and exam review on cases with recorded correct results and reports how often they agree; fictional format samples in `examples/eval/`, real de-identified cases in `private/eval/` |
| Board examples | `vaclaims/bva.py` | 937 Board reasoning sentences from 75 decisions, searchable by rubric factor |
| Whole claim | `vaclaims/claim.py` | Runs one claim file through every step: the nexus letter review feeds the evidence assessment, gaps become review-option problems, and the diagnostic code drives the C&P prep sheet and a what-if combined rating; writes a report with next steps and deadlines |
| Change tracking | `vaclaims/changes.py` | Snapshot of every section; reports which sections changed in a new edition and which features depend on them |

## Usage

Python 3.10+ with no third-party packages. The optional `--ai` letter polish needs `pip install anthropic` and
Anthropic API credentials (`ANTHROPIC_API_KEY`); it uses Claude Opus 5.5 and costs a small amount per letter.

```bash
python -m vaclaims claim examples/claim_sleep_apnea.json --out-dir report/   # everything at once for one claim
# A full worked example, from service records to the next step after a decision: examples/full_claim_sample/README.md
python -m vaclaims cite "38 CFR 3.310(b)"          # quote a regulation
python -m vaclaims search "tinnitus" --part 4       # search Title 38
python -m vaclaims dc 9411                          # a diagnostic code and its criteria
python -m vaclaims combine 60 20 10:left:leg 10:right:leg   # combined rating with bilateral factor
python -m vaclaims theory secondary --quote         # elements of a theory, with regulation text
python -m vaclaims presumptive "prostate cancer"    # is it on a presumptive list?
python -m vaclaims assess examples/secondary_claim.json -v   # weigh a claim's evidence
python -m vaclaims nexus checklist secondary --out checklist.md   # checklist to give the doctor
python -m vaclaims nexus draft examples/nexus_intake_secondary.json --out draft.txt   # draft a letter for the doctor
python -m vaclaims nexus draft examples/nexus_intake_secondary.json --ai   # same, polished by Claude
python -m vaclaims nexus review examples/nexus_letter_draft.txt --theory secondary   # flag gaps in a draft
python -m vaclaims statement draft examples/statement_intake_spouse.json --out memo.txt   # certified memo
python -m vaclaims statement review memo.txt --element current_disability --onset 2015   # gaps and weight
python -m vaclaims read-letter examples/decision_letter_sample.txt   # what VA decided and what to do next
python -m vaclaims read-letter letter.txt --ai     # same, read by Claude and checked against the letter's text
python -m vaclaims special 70 30 --unable-to-work   # TDIU, temporary 100%, extraschedular, SMC leads
python -m vaclaims deadlines --intent-to-file 2026-02-01 --decision-notice 2026-03-01 --ics deadlines.ics
python -m vaclaims discover --service "Republic of Vietnam:1968-01-01:1968-12-31" --service "Iraq:2004-01-01:2004-12-31"
python -m vaclaims citations --format json --out citations.json   # every regulation and case cited
python -m vaclaims exam examples/exam_report_sample.txt --theory secondary   # defects in a VA exam
python -m vaclaims rebuttal examples/rebuttal_input_sample.json --out rebuttal.txt   # rebuttal memo
python -m vaclaims intake private/*.txt --theory secondary --onset 2015   # classify and weigh uploaded documents
python -m vaclaims inventory private/*.txt --theory secondary --out inventory.md   # what's in hand and what to get
python -m vaclaims package examples/claim_sleep_apnea.json --docs private/*.txt --out-dir private/package   # file-ready check
python -m vaclaims protect --rating "PTSD:50:2013-01-01:2013-01-01:9411" --proposal-notice 2026-11-01   # protections
python -m vaclaims hearing --right 30,45,60,65,88 --left 25,70,75,80,76   # hearing loss rating
python -m vaclaims rebuttal-session start --input examples/rebuttal_input_sample.json   # then next / answer / add / render
python -m vaclaims diary summary examples/diary_migraine_sample.json   # symptom log against the criteria (new / add / summary)
python -m vaclaims audit examples/decision_letter_sample.txt --context examples/audit_context_sample.json   # decision audit
python -m vaclaims read-letter private/decision.pdf   # PDFs and scans work wherever a document is read (pip install pypdf; OCR: pytesseract + Tesseract)
python -m vaclaims whatif 50 30 10 --add "sleep apnea=50" --raise 2=50   # what would raise the combined rating most
python -m vaclaims secondary 8045 5243   # secondary and separately rated conditions from the regulation
python -m vaclaims strength examples/claim_sleep_apnea.json --docs examples/nexus_letter_strong.txt   # strength meters
python -m vaclaims strength examples/increase_sleep_apnea_sample.json   # increased rating (also examples/tdiu_sample.json)
python -m vaclaims deid redact private/letter.txt --name "John Doe" --out private/letter.redacted.txt   # before ChatGPT
python -m vaclaims evaluate private/eval       # reader accuracy on real de-identified cases
python -m vaclaims prep 5260 --out prep.md          # C&P exam prep sheet for a diagnostic code
python -m vaclaims options --notice-date 2026-03-01 --problem weak_medical_opinion   # best review option after a denial
python -m vaclaims cue "rated under the wrong code" --final --outcome-changes --undebatable   # CUE screen
python -m vaclaims cite 3.310 --as-of 2019-06-01    # the law as it read on a past date
python -m vaclaims bva --factor rationale           # how the Board weighs reasoning
python -m vaclaims fetch && python -m vaclaims changes data/govinfo/ECFR-title38.new.xml   # check for amendments
python -m vaclaims build                            # regenerate data/derived after updating the XML
python -m unittest discover -s tests                # run the tests
```

`examples/secondary_claim.json` shows the evidence format: each item has a `kind` (`medical_opinion`,
`medical_record`, `lay_statement`, `official_record`), whether it is `favorable`, and `ratings` for the rubric
factors (`strong`, `adequate`, `weak`, `absent`).

## Using with ChatGPT

ChatGPT does the AI work; the toolkit prepares it and checks it, so nothing unverified gets through.

- **Instructions:** `prompts/` holds ready-made instructions for reading a decision letter, polishing a nexus letter,
  running the interactive rebuttal session, and auditing a decision and measuring claim strength. They carry the same rules as the code: no invented facts or citations,
  doctor and writer blanks left alone, no identifiers.
- **Checking ChatGPT's work:** `read-letter letter.txt --reading reply.json` keeps only what appears in the letter;
  `nexus review` checks a polished letter; the rebuttal session accepts only points the veteran confirmed.
- **Tools:** `python -m vaclaims chat-tools --format openai` prints every chat tool (decision audit, strength meters,
  and the rebuttal session) in ChatGPT's function format; `vaclaims/chat_tools.py` runs the calls. Calling them live requires the toolkit to run where ChatGPT can reach it (for example, a hosted
  service behind a Custom GPT Action).
- **Privacy:** whatever ChatGPT reads is sent to OpenAI. Run `deid redact` first, and `deid restore` on what
  comes back; the key never leaves your computer.

The `--ai` options call Anthropic's Claude instead and are optional.

## Skills for Claude Code

`.claude/skills/` holds procedures Claude Code loads when a task matches. A test checks that every command,
citation, and file they name exists. Codex and ChatGPT do not read skills; AGENTS.md and `prompts/` carry the same
rules for them, and the scripts in `scripts/` work for anyone.

| Skill | Use |
| --- | --- |
| `regulation-update` | Refresh Title 38, rebuild, and compare every code before and after (`scripts/diff_derived.py`) |
| `add-legal-rule` | Cite, quote, and test any legal rule; add cases to `CASE_LAW.md` |
| `verify-case-citation` | Confirm a case's citation and holding from primary sources |
| `new-feature` | Module, command, tests, docs, chat tool, and pull request checklist |
| `privacy-check` | Scan staged changes for identifiers (`scripts/privacy_scan.py`) and unmarked examples |
| `rules-review` | Review a change against AGENTS.md |
| `reader-accuracy` | Run `evaluate` before and after changing a document reader |
| `session-handoff` | Wrap up: roadmap note, merge, and schedule the next session |
| `claim-workup` | A veteran's claim from documents to next step, in order |
| `evidence-review` | Dated, sourced facts, diagnoses, favorable and unfavorable evidence, and gaps |
| `opinion-critique` | Answer a negative VA opinion or exam |
| `nexus-support` | Draft and literature for the clinician; `[DOCTOR: ...]` blanks left alone |
| `theory-review` | Which theories fit and what each needs; no odds of success |
| `lay-statement-interview` | A statement in the writer's own words, one question at a time |
| `claim-package` | Assemble the filing package from tool output |

The last seven replace general VA-claim prompts (evidence extraction, diagnosis identification, favorable and
unfavorable evidence finders, timeline, opinion critique, nexus construction, literature review, theory builder,
claim package) for work in this repository. They keep the toolkit's rules those prompts lack: exact quotes with
pages, citations checked against the regulation, literature cited only from studies retrieved in the session, the
clinician's and writer's blanks left alone, and no likelihood of success.

## Data

See [data/README.md](data/README.md) for sources and editions. `data/derived/` is generated by
`python -m vaclaims build`.

A GitHub Actions workflow (`.github/workflows/regulation-check.yml`) downloads Title 38 on the 3rd of each month and
reports any change from the saved snapshot in the run summary. It changes nothing; run it by hand from the Actions
tab at any time.

Planned next steps are in [ROADMAP.md](ROADMAP.md); designs for the next features, including the claim strength
meters, are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Known limits

- OCR makes mistakes (for example, a lowercase letter read as a capital). Favorable findings quoted from an OCR page are tagged
  "(p. N, OCR)"; check it against the page before relying on it. Handwriting is usually not readable.
- Hearing-loss Tables VI, VIa and VII (§ 4.85, DC 6100) are published only as images; they are transcribed in
  `vaclaims/hearing.py` (`python -m vaclaims hearing`), while the DC 6100 entry in the schedule data still points
  to the images.
- Every diagnostic code now has criteria, a rating instruction, or a formula. For eye codes that state no rule of
  their own, the General Rating Formula for Diseases of the Eye is inferred from the table layout and the entry says
  so; confirm before relying on it.
- The herbicide list in § 3.309(e) does not yet include hypertension and MGUS, which the PACT Act added to
  38 U.S.C. § 1116. The statute is not in this data.
- `data/forms/` holds the July 2024 VA Forms 21-4138 and 21-10210 as flattened PDFs (no fillable fields), so
  statements are produced as a memo or as a worksheet showing what goes where on the form.
- Paragraph narrowing follows the regulation's (a)(1)(i)(A) labels; a few deeply nested sections (for example
  § 3.317(a)) are labeled inconsistently in the source, so quote the whole section when in doubt.
