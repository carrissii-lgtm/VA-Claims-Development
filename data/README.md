# Data

Title 38 CFR (Pensions, Bonuses, and Veterans' Relief). U.S. government works; no copyright restrictions.

| File | Source | Edition |
| --- | --- | --- |
| `govinfo/ECFR-title38.xml` | https://www.govinfo.gov/bulkdata/ECFR/title-38/ECFR-title38.xml | eCFR, current as of 2026-08-27 |
| `govinfo/ECFR-title38-graphics.zip` | https://www.govinfo.gov/bulkdata/ECFR/title-38/ECFR-title38-graphics.zip | Images of tables published as graphics (e.g., parts of Part 4) |
| `ecfr/title-38-structure-2026-08-27.json` | https://www.ecfr.gov/api/versioner/v1/structure/2026-08-27/title-38.json | Hierarchy (chapters, parts, subparts, sections) |

`lltlab-vetclaims-json/` is a copy of https://github.com/LLTLab/VetClaims-JSON (MIT license, notice in its `LICENSE`): Board of Veterans' Appeals PTSD decisions annotated with evidence, findings, and reasoning by the Hofstra Law, Logic & Technology Research Lab.

The eCFR full-text XML endpoint (`/api/versioner/v1/full/...`) returned HTTP 406 for Title 38; the govinfo XML carries the same eCFR text.
