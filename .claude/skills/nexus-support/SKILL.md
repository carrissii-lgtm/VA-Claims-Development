---
name: nexus-support
description: Prepare support for a medical nexus opinion, including a draft letter and medical literature, for the veteran's clinician to edit and sign. Use when a claim needs a nexus opinion or medical literature on a causal link.
---

# Nexus support

Replaces the general nexus-construction and medical-literature-review prompts for work in this repository. The
medical opinion belongs to the clinician; this prepares material for them.

1. `python -m vaclaims nexus checklist <theory>` gives what the opinion must address.
2. `python -m vaclaims nexus draft <intake.json>` produces a draft with `[DOCTOR: ...]` placeholders. Never fill
   those in, never state a medical conclusion as the doctor's, and never sign or date for them.
3. Literature: search PubMed with the PubMed tools if available. For each study give the PMID or DOI, authors, year,
   journal, and the finding in the abstract's own words. Cite only studies you retrieved in this session; never cite
   from memory. Note study limits (design, population). Put the list in a cover note to the clinician, not in the
   letter's conclusions.
4. Mechanism notes (for example, altered gait and spinal loading after a lower-extremity injury) go in the cover
   note as questions for the clinician to accept or reject, each tied to a record entry or study.
5. Run `python -m vaclaims nexus review <letter>` on the clinician's final letter and report gaps to the veteran.
