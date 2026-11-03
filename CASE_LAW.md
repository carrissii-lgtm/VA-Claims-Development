# Case law used by the toolkit

Case citations are not in this project's regulation data. Each one below was checked on November 3, 2026 against
published sources (court sites, CourtListener, case summaries, and Board decisions quoting the case). "Verified"
means the citation and the holding the toolkit relies on were both confirmed. Add any new case here before using
it, and re-check before relying on any of them in a filing.

| Case | Citation | Holding the toolkit relies on | Used in | Status |
| --- | --- | --- | --- | --- |
| Buchanan v. Nicholson | 451 F.3d 1331 (Fed. Cir. 2006) | Lay evidence cannot be found not credible merely because it lacks contemporaneous medical records; competent lay evidence can be sufficient on its own | `evidence.py`, `statements.py` | Verified |
| Jandreau v. Nicholson | 492 F.3d 1372 (Fed. Cir. 2007) | Lay evidence can establish a diagnosis when the layperson can identify the condition, reports a contemporaneous diagnosis, or describes symptoms that support a later diagnosis; complex diagnoses need medical expertise | `evidence.py`, `statements.py` | Verified |
| Davidson v. Shinseki | 581 F.3d 1313 (Fed. Cir. 2009) | Lay evidence may not be categorically rejected on diagnosis or nexus | `statements.py` | Verified |
| Layno v. Brown | 6 Vet. App. 465 (1994) | Lay testimony is competent to establish observable symptoms | `statements.py` | Verified |
| Barr v. Nicholson | 21 Vet. App. 303 (2007) | Lay testimony is competent on conditions with unique, readily identifiable features (varicose veins) | `statements.py` | Verified |
| Caluza v. Brown | 7 Vet. App. 498 (1995), aff'd, 78 F.3d 604 (Fed. Cir. 1996) | Credibility may turn on internal consistency, facial plausibility, and consistency with other evidence | `evidence.py`, `statements.py` | Verified |
| Nieves-Rodriguez v. Peake | 22 Vet. App. 295 (2008) | A medical opinion's value lies in its reasoning; the report must contain clear conclusions and supporting data | `evidence.py`, `nexus.py` | Verified |
| Reonal v. Brown | 5 Vet. App. 458 (1993) | An opinion based on an inaccurate factual premise has no probative value | `evidence.py`, `nexus.py` | Verified |
| Stefl v. Nicholson | 21 Vet. App. 120 (2007) | A medical opinion must support its conclusion with analysis; adequacy of examinations | `evidence.py`, `nexus.py` | Verified |
| Sharp v. Shulkin | 29 Vet. App. 26 (2017) | Examiners must estimate functional loss during flare-ups from the record and the veteran's account, or explain why they cannot | `cp_prep.py`, `decision_audit.py` | Verified |
| Fenderson v. West | 12 Vet. App. 119 (1999) | When an initial rating is appealed, separate ratings may be assigned for separate periods based on the facts found (staged ratings) | `decision_audit.py` | Verified (Board decisions and case summaries) |
| Hart v. Mansfield | 21 Vet. App. 505 (2007) | Staged ratings also apply to increased-rating claims when the facts show distinct periods with symptoms warranting different ratings | `decision_audit.py` | Verified (Board decisions and case summaries; some Board decisions misprint the volume) |
| Lynch v. McDonough | 21 F.4th 776 (Fed. Cir. 2021) (en banc) | The benefit of the doubt applies when the evidence is in approximate balance; a claim fails only when the evidence persuasively favors the other side | `evidence.py` | **Not verified**: not checked in this pass |
| Bloom v. West | 12 Vet. App. 185 (1999) | Opinions phrased as "could" or "may" are speculative | `evidence.py`, `nexus.py` | **Not verified**: no source confirmed the citation or holding; check before relying on it |

The statute 38 U.S.C. § 1154(a) (cited in `statements.py`) is also not in the data and has not been verified here.
