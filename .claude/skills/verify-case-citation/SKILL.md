---
name: verify-case-citation
description: Verify a court case's citation and holding before the toolkit relies on it, and update CASE_LAW.md. Use when a case is added, when CASE_LAW.md shows "Not verified", or when asked to check a case.
---

# Verify a case citation

1. Search primary or near-primary sources: the court's opinion (uscourts.cavc.gov, cafc.uscourts.gov), CourtListener,
   or Board decisions on va.gov that quote the case. Case summaries alone are not enough for the holding.
2. Confirm separately: the case name, volume, reporter, first page, year, and court; and that the holding the toolkit
   relies on (the CASE_LAW.md column) is what the case says. Note any later case that limits or overrules it.
3. Update the row in `CASE_LAW.md`: "Verified" with the sources used, or "Not verified" with what is missing. If the
   holding differs from the toolkit's use, fix the code and say so in the PR.
4. Never mark a case verified from memory or from one secondary summary.
