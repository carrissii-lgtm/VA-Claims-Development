"""
Heuristic differential-diagnosis scoring.

Scores are rule-based weights for discussion with a clinician, not probabilities
derived from validated data. Each candidate accumulates points from matched
symptoms, post-surgical timing, drug side-effect overlap, and lab support.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date

from .classifier import Course, classify
from .drug_interactions import EvidenceStrength, flag_interactions
from .models import PatientHistory

EVIDENCE_WEIGHT = {
    EvidenceStrength.WELL_KNOWN: 25,
    EvidenceStrength.ESTABLISHED: 15,
    EvidenceStrength.PROBABLE: 8,
    EvidenceStrength.POSSIBLE: 3,
}


@dataclass
class Candidate:
    name: str
    base_symptoms: set[str]          # symptom name_keys supporting this candidate
    requires_post_cholecystectomy: bool = False
    lab_keys: set[str] = field(default_factory=set)   # labs that support this candidate when abnormal
    drug_key: str | None = None      # drug whose side effects support this candidate


CANDIDATES = [
    Candidate(
        name="Bile acid malabsorption",
        base_symptoms={"diarrhea", "abdominal_pain", "abdominal_bloating"},
        requires_post_cholecystectomy=True,
    ),
    Candidate(
        name="Drug-induced hyponatremia (SIADH)",
        base_symptoms={"dizziness", "nausea"},
        lab_keys={"sodium"},
        drug_key="hyponatremia",
    ),
    Candidate(
        name="Sphincter of Oddi dysfunction",
        base_symptoms={"abdominal_pain"},
        requires_post_cholecystectomy=True,
    ),
    Candidate(
        name="Mast cell activation",
        base_symptoms={"skin_rash", "bruising", "abdominal_pain", "headache"},
    ),
    Candidate(
        name="Coagulopathy",
        base_symptoms={"bruising"},
        lab_keys={"pt_inr", "ptt"},
    ),
]


@dataclass
class Ranked:
    name: str
    score: int
    reasons: list[str]


def _post_cholecystectomy(history: PatientHistory, day: date) -> bool:
    return any(s.body_system == "biliary" and s.date <= day for s in history.surgeries)


def score(history: PatientHistory, as_of: date) -> list[Ranked]:
    active = {
        s.name_key
        for s in history.symptoms
        if classify(s, as_of) is not Course.RESOLVED
    }
    active_meds = [m.name for m in history.medications if m.active_on(as_of)]
    drug_hits = flag_interactions(active_meds, active)
    abnormal_labs = {lab.name_key for lab in history.labs if lab.abnormal_low}
    post_chole = _post_cholecystectomy(history, as_of)

    ranked: list[Ranked] = []
    for cand in CANDIDATES:
        points = 0
        reasons: list[str] = []

        matched = cand.base_symptoms & active
        if matched:
            points += 10 * len(matched)
            reasons.append(f"{len(matched)} matching symptom(s): {', '.join(sorted(matched))}")

        if cand.requires_post_cholecystectomy:
            if post_chole:
                points += 20
                reasons.append("Post-cholecystectomy history")
            else:
                points = 0
                reasons.append("Excluded: no cholecystectomy on record")

        labs = cand.lab_keys & abnormal_labs
        if labs:
            points += 15 * len(labs)
            reasons.append(f"Abnormal lab(s): {', '.join(sorted(labs))}")

        if cand.drug_key:
            for hit in drug_hits:
                if hit["symptom_key"] in cand.base_symptoms or hit["symptom_key"] == cand.drug_key:
                    points += EVIDENCE_WEIGHT[EvidenceStrength(hit["evidence"])]
                    reasons.append(f"{hit['drug']} lists {hit['symptom_label']} ({hit['evidence']})")

        if points > 0:
            ranked.append(Ranked(name=cand.name, score=points, reasons=reasons))

    ranked.sort(key=lambda r: r.score, reverse=True)
    return ranked
