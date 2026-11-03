"""Adequacy review of a VA examination report (C&P exam): the nexus-letter checks applied in reverse, plus the
Part 4 exam requirements. Each defect is a point a rebuttal or review request can raise. Text scan; confirm by reading.
"""

import re
from dataclasses import dataclass

from .nexus import PATTERNS, _sentences

MUSCULOSKELETAL = {"4.71a", "4.73"}


@dataclass(frozen=True)
class Defect:
    key: str
    problem: str
    why: str
    authority: tuple[str, ...]
    fix: str


DEFECTS = {
    "no_rationale": Defect(
        "no_rationale", "The opinion states a conclusion without explaining the medical reasoning behind it.",
        "An opinion's probative value comes from its reasoning; a bare conclusion carries little weight.",
        ("Nieves-Rodriguez v. Peake, 22 Vet. App. 295 (2008)", "Stefl v. Nicholson, 21 Vet. App. 120 (2007)"),
        "Ask for a new opinion with a full rationale, or submit a private opinion that supplies one."),
    "lay_evidence_ignored": Defect(
        "lay_evidence_ignored", "The examiner did not address the veteran's or witnesses' statements.",
        "Lay evidence is competent on what a person observed, and may not be rejected solely for lack of "
        "contemporaneous medical records.",
        ("38 C.F.R. § 3.159(a)(2)", "Buchanan v. Nicholson, 451 F.3d 1331 (Fed. Cir. 2006)"),
        "Point to the statements and ask that the opinion address them."),
    "speculation": Defect(
        "speculation", "The examiner said an opinion could not be given without speculation, or hedged the conclusion.",
        "A non-opinion does not weigh against the claim, and an opinion that hedges is given little weight.",
        ("Bloom v. West, 12 Vet. App. 185 (1999) (not verified; see CASE_LAW.md)",),
        "Ask the examiner to explain why an opinion cannot be given, or submit a private opinion."),
    "aggravation_not_addressed": Defect(
        "aggravation_not_addressed", "The opinion addresses causation but not aggravation.",
        "Secondary service connection can rest on aggravation by a service-connected disability as well as causation.",
        ("38 C.F.R. § 3.310(a)", "38 C.F.R. § 3.310(b)"),
        "Ask for an opinion on aggravation, with the baseline severity."),
    "no_flare_up_estimate": Defect(
        "no_flare_up_estimate", "The report does not estimate functional loss during flare-ups.",
        "Examiners must estimate functional loss during flare-ups from the record and the veteran's account, or "
        "explain why they cannot.",
        ("38 C.F.R. § 4.40", "Sharp v. Shulkin, 29 Vet. App. 26 (2017)"),
        "Ask for an estimate based on the veteran's description of flare-ups."),
    "no_repetitive_use_or_pain": Defect(
        "no_repetitive_use_or_pain", "The report does not address pain on motion, weakness, fatigue, or repeated use.",
        "Functional loss from pain, weakness, fatigability, and incoordination must be portrayed in the exam.",
        ("38 C.F.R. § 4.40", "38 C.F.R. § 4.45", "38 C.F.R. § 4.59"),
        "Ask for range-of-motion testing that addresses pain and repeated use."),
}

_NO_OPINION = re.compile(r"without (?:resort(?:ing)? to )?(?:mere )?speculation|cannot (?:be )?(?:determine|resolve)\w*"
                         r"|unable to (?:provide|render|offer) an opinion", re.I)
_HEDGE = re.compile(r"\b(?:may|might|possibly|could)\b", re.I)


def review_exam(text: str, theory: str = "direct", section: str | None = None) -> list[Defect]:
    """Likely defects in a VA exam report. `section` is the Part 4 section of the code being rated, e.g. "4.71a"."""
    found = []
    reasoning = re.search(PATTERNS["rationale"], text, re.I)
    if not reasoning or len(text.split()) < 120:
        found.append(DEFECTS["no_rationale"])
    if not re.search(PATTERNS["lay_evidence"], text, re.I):
        found.append(DEFECTS["lay_evidence_ignored"])
    conclusions = [s for s in _sentences(text) if re.search(r"likely|related|caus|due to|opinion", s, re.I)]
    if _NO_OPINION.search(text) or any(_HEDGE.search(s) for s in conclusions):
        found.append(DEFECTS["speculation"])
    if theory == "secondary" and not re.search(r"aggravat|permanently worsen", text, re.I):
        found.append(DEFECTS["aggravation_not_addressed"])
    if section in MUSCULOSKELETAL:
        if not re.search(r"flare", text, re.I):
            found.append(DEFECTS["no_flare_up_estimate"])
        if not re.search(r"repetitive|repeated use|pain on (?:motion|movement)|painful motion|weakness|fatig", text, re.I):
            found.append(DEFECTS["no_repetitive_use_or_pain"])
    return found
