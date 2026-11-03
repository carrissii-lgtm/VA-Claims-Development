# Full example claim (sample)

A complete, fictional claim run through the toolkit from service records to the next step after a decision.
Everyone and everything here is invented: Alex Sample (sample), the fellow soldier Chris Example (sample), the
clinician Pat Placeholder, M.D. (sample), and every record. Not legal or medical advice.

To regenerate every output after a code change, run `./run_example.sh` from this folder.

## The case

Alex Sample served in the Army from 2006 to 2012 as a motor transport operator, including Iraq in 2008. In March 2008
Alex hurt the left knee jumping from a truck under fire. Service records show the injury, a 2010 visit for knee
pain, and "knee trouble" and "ringing in ears" at separation in 2012. A private orthopedist diagnosed left knee
arthritis in 2024 and wrote a favorable nexus opinion in 2025. A VA exam in September 2025 gave a negative opinion
on the knee and on tinnitus. Alex filed an intent to file in January 2025 and the claim in April 2025, for the
left knee, tinnitus, and the right hip.

The VA decision of February 10, 2026 granted the knee at 10 percent, denied tinnitus, and did not mention the hip.
In December 2025, two months before the decision, the orthopedist had recorded flexion to 40 degrees (30 on
repetition) and frequent flare-ups.

## Documents

| File | What it is |
| --- | --- |
| `documents/01_service_treatment_records.txt` | Sick call notes (2008, 2010) and the 2012 separation exam |
| `documents/02_private_orthopedic_records.txt` | Orthopedic clinic notes, November 2024 and December 2025 |
| `documents/03_nexus_letter_knee.txt` | Private nexus opinion, June 2025 |
| `documents/04_buddy_statement.txt` | Fellow soldier's statement, drafted by `statement draft` from `buddy_statement_intake.json` |
| `documents/05_va_exam_knee.txt` | VA examination, September 2025 (knee and tinnitus) |
| `documents/06_decision_letter.txt` | VA decision, February 10, 2026 |

Inputs the person fills in: `claim_knee.json` (the knee claim as filed), `audit_context.json` (what was claimed
and submitted, and the dates), and `increase_knee.json` (the knee rating, measured as an increase).

## Before filing

1. **What to claim** (`outputs/01_discover.txt`): 2008 service in Iraq brings in the Gulf War and burn pit
   presumptions; none fits the knee, so the knee goes in as direct service connection (§ 3.303).
2. **Read each document** (`outputs/02_intake.txt`): each is identified and tied to the element it proves. The
   nexus letter lists the service records it reviewed; it is still read as a medical opinion (this example caught
   and fixed a reader bug where it was read as a service record).
3. **What is missing** (`outputs/03_inventory.md`): the elements' status and what to request.
4. **Check the nexus letter** (`outputs/04_nexus_review.txt`): every required part is there; literature is
   optional and not cited.
5. **Claim report and exam prep** (`outputs/05_claim_report/`): evidence weighed element by element and C&P exam
   prep. With a signed nexus letter in the file, no draft letter is generated.
6. **Strength** (`outputs/06_strength_before_decision.md`): all three elements strong; weight and credibility only
   adequate because the VA exam called the knee "resolved" and declined a flare-up estimate. Levels are
   heuristics, not a chance of winning.
7. **Filing package** (`outputs/07_filing_package/`): cover memo, evidence index, and pre-submission check.

## After the decision

8. **Read the letter** (`outputs/08_decision_letter_reading.txt`): issues, outcomes, and the three favorable
   findings, which bind VA later (§ 3.104(c)): the knee diagnosis, the 2008 injury, and the tinnitus diagnosis.
9. **Audit the decision** (`outputs/09_decision_audit.md`): five problems and three items to check, including:
   - the right hip was claimed but never decided (still pending; ask VA to decide it);
   - one 10 percent rating for the whole period although the December 2025 records show the knee got worse
     (staged ratings);
   - the buddy statement and the 2024-2025 clinic records do not appear in the evidence list;
   - the effective date (April 1, 2025) is later than the intent to file (January 15, 2025);
   - the tinnitus denial does not say how reasonable doubt was resolved, and the letter does not give the criteria
     for the next higher knee rating.
10. **Review the VA exam** (`outputs/10_exam_review.txt`): the examiner declined to estimate flare-up loss without
    explaining why. The scan does not catch everything: the opinion also ignores the 2010 and 2012 records and the
    buddy statement, which a person reading it must add (see the `opinion-critique` skill).
11. **Choose the review** (`outputs/11_review_options.txt`): Higher-Level Review fits errors on the evidence
    already in the file, and is due within one year of the decision (by February 10, 2027).
12. **Measure the knee as an increase** (`outputs/12_strength_increase.md`): the December 2025 clinic note meets
    the 20 percent flexion criterion (DC 5260); the effective date can reach back within the year.
13. **What it is worth** (`outputs/13_whatif.md`): raising the knee to 20 percent and winning tinnitus at 10
    percent together take the combined rating from 10 to 30 percent.
14. **Related conditions** (`outputs/14_secondary.md`): what the regulation says about separate ratings for the
    knee and arthritis codes; any other secondary condition needs a medical opinion (§ 3.310).

## What a person still does

- Read every output against the documents; each flag is a lead, not a finding.
- The fellow soldier reads, corrects, signs, and dates the statement, and fills the `[WRITER: ...]` items.
- The clinician writes and signs any opinion; drafts leave `[DOCTOR: ...]` items for them.
- An accredited representative can confirm the review lane and deadlines.
