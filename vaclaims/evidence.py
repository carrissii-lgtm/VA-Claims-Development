"""A transparent rubric for the probative weight of evidence, and weighing under the benefit-of-the-doubt rule (38 C.F.R. § 3.102).

The factors restate how the Board and the courts describe probative value. The numeric weights and the
"persuasively outweighs" margin are this project's own heuristics, not law: they rank evidence and flag gaps,
they do not predict a decision. Case citations and their verification status are listed in CASE_LAW.md.
"""

from dataclasses import dataclass, field

LEVELS = {"strong": 1.0, "adequate": 0.6, "weak": 0.25, "absent": 0.0}
PERSUASIVE_MARGIN = 1.5


@dataclass(frozen=True)
class Factor:
    key: str
    question: str
    authority: tuple[str, ...]
    fix: str


FACTORS: dict[str, Factor] = {f.key: f for f in (
    Factor("competence", "Is the source qualified to speak to this issue? Medical questions need someone qualified by "
           "education, training, or experience; lay witnesses are competent to describe what they personally observed.",
           ("38 C.F.R. § 3.159(a)(1)-(2)", "Jandreau v. Nicholson, 492 F.3d 1372 (Fed. Cir. 2007)"),
           "Get the statement from a qualified clinician, or limit the lay statement to what the witness observed."),
    Factor("factual_accuracy", "Does it rest on an accurate and complete history of the veteran's service and condition?",
           ("Reonal v. Brown, 5 Vet. App. 458 (1993)", "Nieves-Rodriguez v. Peake, 22 Vet. App. 295 (2008)"),
           "Give the examiner the full record and correct any misstatements of the history."),
    Factor("rationale", "Does it explain the reasoning that connects the facts to the conclusion?",
           ("Nieves-Rodriguez v. Peake, 22 Vet. App. 295 (2008)", "Stefl v. Nicholson, 21 Vet. App. 120 (2007)"),
           "Ask the clinician to explain why, citing the records and medical principles relied on."),
    Factor("certainty", "Does it reach the \"at least as likely as not\" (50 percent) level or higher, rather than "
           "\"may,\" \"possibly,\" or \"could\"?",
           ("Bloom v. West, 12 Vet. App. 185 (1999) (not verified; see CASE_LAW.md)",),
           "Ask for an opinion stated at the \"at least as likely as not\" standard."),
    Factor("consistency", "Is it consistent internally and with the rest of the record?",
           ("Caluza v. Brown, 7 Vet. App. 498 (1995)",),
           "Reconcile or explain conflicts with other records."),
    Factor("contemporaneity", "Was it made close in time to the events it describes?",
           ("Caluza v. Brown, 7 Vet. App. 498 (1995)",
            "Buchanan v. Nicholson, 451 F.3d 1331 (Fed. Cir. 2006) (lay evidence may not be rejected solely for lack of "
            "contemporaneous medical records)"),
           "Add records from the period, such as treatment notes, letters, or statements from people who saw it then."),
    Factor("plausibility", "Is the account facially plausible and consistent with the circumstances of service?",
           ("Caluza v. Brown, 7 Vet. App. 498 (1995)", "38 C.F.R. § 3.304(d)"),
           "Corroborate with personnel or unit records or buddy statements."),
)}

GATES = ("competence", "factual_accuracy")
KINDS: dict[str, dict[str, float]] = {
    "medical_opinion": {"rationale": 0.4, "certainty": 0.3, "consistency": 0.3},
    "medical_record": {"contemporaneity": 0.5, "consistency": 0.5},
    "lay_statement": {"consistency": 0.4, "plausibility": 0.3, "contemporaneity": 0.3},
    "official_record": {"contemporaneity": 0.5, "consistency": 0.5},
}


@dataclass
class Evidence:
    description: str
    kind: str
    favorable: bool
    ratings: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {sorted(KINDS)}, got {self.kind!r}")
        for key, level in self.ratings.items():
            if key not in FACTORS:
                raise ValueError(f"Unknown factor {key!r}")
            if level not in LEVELS:
                raise ValueError(f"{key} must be one of {sorted(LEVELS)}, got {level!r}")


@dataclass
class Weight:
    evidence: Evidence
    weight: int
    reasons: list[str]
    gaps: list[str]


def weigh(evidence: Evidence) -> Weight:
    """Probative weight from 0 to 100; unrated factors count as "adequate" and are listed as gaps to confirm."""
    reasons: list[str] = []
    gaps: list[str] = []
    for gate in GATES:
        level = evidence.ratings.get(gate)
        if level == "absent":
            factor = FACTORS[gate]
            reasons.append(f"No probative weight: fails {gate.replace('_', ' ')} ({factor.authority[0]}).")
            return Weight(evidence, 0, reasons, [factor.fix])
        if level is None:
            gaps.append(f"Confirm {gate.replace('_', ' ')}: {FACTORS[gate].question}")
    score = 0.0
    for key, share in KINDS[evidence.kind].items():
        level = evidence.ratings.get(key)
        if level is None:
            gaps.append(f"Unrated {key}: {FACTORS[key].question}")
            level = "adequate"
        score += share * LEVELS[level]
        if LEVELS[level] < LEVELS["adequate"]:
            gaps.append(FACTORS[key].fix)
        reasons.append(f"{key.replace('_', ' ')}: {level} ({FACTORS[key].authority[0]})")
    for gate in GATES:
        if evidence.ratings.get(gate) == "weak":
            score *= 0.5
            reasons.append(f"{gate.replace('_', ' ')} is weak, halving the weight.")
            gaps.append(FACTORS[gate].fix)
    return Weight(evidence, round(score * 100), reasons, gaps)


@dataclass
class ElementWeighing:
    favorable: int
    unfavorable: int
    outcome: str
    explanation: str
    weights: list[Weight]


def weigh_element(items: list[Evidence]) -> ElementWeighing:
    """Weigh all evidence on one element. Approximate balance goes to the veteran (§ 3.102; Lynch v. McDonough,
    21 F.4th 776 (Fed. Cir. 2021) (en banc)); the claim fails only when unfavorable evidence persuasively outweighs."""
    weights = [weigh(e) for e in items]
    fav = sum(w.weight for w in weights if w.evidence.favorable)
    unfav = sum(w.weight for w in weights if not w.evidence.favorable)
    if fav == 0:
        outcome = "no evidence" if not items else "not established"
        explanation = "No competent favorable evidence on this element."
    elif unfav >= PERSUASIVE_MARGIN * fav:
        outcome = "not established"
        explanation = f"Unfavorable evidence ({unfav}) persuasively outweighs favorable evidence ({fav})."
    elif fav > unfav:
        outcome = "established"
        explanation = f"Favorable evidence ({fav}) outweighs unfavorable evidence ({unfav})."
    else:
        outcome = "established"
        explanation = (f"Evidence is in approximate balance ({fav} favorable, {unfav} unfavorable); "
                       "the benefit of the doubt goes to the veteran (38 C.F.R. § 3.102).")
    return ElementWeighing(fav, unfav, outcome, explanation, weights)
