"""
Drug-symptom interaction database.

Each entry maps a drug (by generic name and common brand names) to its known
side effects, the strength of the evidence, and the mechanism where known.
This powers the drug-flag logic in the DDx engine.

Sources: FDA prescribing information, UpToDate, Lexicomp, clinical literature.
Not a substitute for clinical pharmacy review.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class EvidenceStrength(str, Enum):
    WELL_KNOWN = "well_known"      # Black-box warning, very common, well-documented
    ESTABLISHED = "established"    # Established in clinical literature, frequent
    PROBABLE = "probable"          # Case series or plausible mechanism, moderate evidence
    POSSIBLE = "possible"          # Case reports, weak signal


@dataclass
class DrugSideEffect:
    symptom_key: str           # normalized symptom name matching Symptom.name_key
    symptom_label: str         # human-readable label
    evidence: EvidenceStrength
    mechanism: Optional[str] = None
    frequency_pct: Optional[str] = None   # e.g. "1-10%", ">10%"
    notes: Optional[str] = None


@dataclass
class DrugProfile:
    generic_name: str
    brand_names: list[str]
    drug_class: str
    side_effects: list[DrugSideEffect] = field(default_factory=list)

    def side_effect_keys(self) -> set[str]:
        return {se.symptom_key for se in self.side_effects}

    def flag_for_symptoms(self, active_symptom_keys: set[str]) -> list[DrugSideEffect]:
        """Return side effects that match the patient's active symptoms."""
        return [se for se in self.side_effects if se.symptom_key in active_symptom_keys]


# ── Database ───────────────────────────────────────────────────────────────────

DRUG_DATABASE: dict[str, DrugProfile] = {}


def _register(profile: DrugProfile) -> DrugProfile:
    key = profile.generic_name.lower().replace(" ", "_")
    DRUG_DATABASE[key] = profile
    for brand in profile.brand_names:
        DRUG_DATABASE[brand.lower().replace(" ", "_")] = profile
    return profile


# ── SSRIs ──────────────────────────────────────────────────────────────────────

_register(DrugProfile(
    generic_name="fluoxetine",
    brand_names=["Prozac", "Sarafem"],
    drug_class="SSRI",
    side_effects=[
        DrugSideEffect(
            symptom_key="hyponatremia",
            symptom_label="Hyponatremia / Low Sodium",
            evidence=EvidenceStrength.WELL_KNOWN,
            mechanism="SIADH — SSRIs stimulate ADH secretion leading to water retention and dilutional hyponatremia.",
            frequency_pct="<1% severe, more common in elderly",
            notes="Risk increases with dose. Monitor sodium especially after dose increases. "
                  "Fluoxetine → SIADH → hyponatremia is one of the best-known SSRI effects.",
        ),
        DrugSideEffect(
            symptom_key="nausea",
            symptom_label="Nausea",
            evidence=EvidenceStrength.WELL_KNOWN,
            mechanism="5-HT3 receptor stimulation in GI tract",
            frequency_pct=">10%",
            notes="Most common at initiation or dose increase; often resolves after 2-4 weeks.",
        ),
        DrugSideEffect(
            symptom_key="dizziness",
            symptom_label="Dizziness / Lightheadedness",
            evidence=EvidenceStrength.ESTABLISHED,
            frequency_pct="5-10%",
            notes="Can be related to hyponatremia or direct serotonergic effect.",
        ),
        DrugSideEffect(
            symptom_key="diarrhea",
            symptom_label="Diarrhea",
            evidence=EvidenceStrength.ESTABLISHED,
            frequency_pct="8-12%",
            mechanism="Serotonin in GI tract increases motility",
        ),
        DrugSideEffect(
            symptom_key="headache",
            symptom_label="Headache",
            evidence=EvidenceStrength.ESTABLISHED,
            frequency_pct="5-10%",
        ),
        DrugSideEffect(
            symptom_key="insomnia",
            symptom_label="Insomnia / Sleep disruption",
            evidence=EvidenceStrength.ESTABLISHED,
            frequency_pct="10-15%",
        ),
        DrugSideEffect(
            symptom_key="bruising",
            symptom_label="Easy bruising / Bleeding",
            evidence=EvidenceStrength.PROBABLE,
            mechanism="SSRIs inhibit platelet serotonin uptake, reducing platelet aggregation.",
            frequency_pct="rare",
            notes="Risk higher with concurrent NSAIDs or anticoagulants.",
        ),
    ],
))

_register(DrugProfile(
    generic_name="sertraline",
    brand_names=["Zoloft"],
    drug_class="SSRI",
    side_effects=[
        DrugSideEffect(
            symptom_key="hyponatremia",
            symptom_label="Hyponatremia / Low Sodium",
            evidence=EvidenceStrength.WELL_KNOWN,
            mechanism="SIADH",
            notes="Same class effect as fluoxetine.",
        ),
        DrugSideEffect(
            symptom_key="diarrhea",
            symptom_label="Diarrhea",
            evidence=EvidenceStrength.WELL_KNOWN,
            frequency_pct=">10%",
        ),
        DrugSideEffect(
            symptom_key="nausea",
            symptom_label="Nausea",
            evidence=EvidenceStrength.WELL_KNOWN,
            frequency_pct=">10%",
        ),
        DrugSideEffect(
            symptom_key="bruising",
            symptom_label="Easy bruising",
            evidence=EvidenceStrength.PROBABLE,
            mechanism="Platelet serotonin depletion",
        ),
    ],
))

_register(DrugProfile(
    generic_name="escitalopram",
    brand_names=["Lexapro"],
    drug_class="SSRI",
    side_effects=[
        DrugSideEffect(
            symptom_key="hyponatremia",
            symptom_label="Hyponatremia / Low Sodium",
            evidence=EvidenceStrength.WELL_KNOWN,
            mechanism="SIADH",
        ),
        DrugSideEffect(
            symptom_key="nausea",
            symptom_label="Nausea",
            evidence=EvidenceStrength.WELL_KNOWN,
            frequency_pct=">10%",
        ),
        DrugSideEffect(
            symptom_key="diarrhea",
            symptom_label="Diarrhea",
            evidence=EvidenceStrength.ESTABLISHED,
        ),
    ],
))

# ── PPIs ───────────────────────────────────────────────────────────────────────

_register(DrugProfile(
    generic_name="omeprazole",
    brand_names=["Prilosec", "Losec"],
    drug_class="Proton Pump Inhibitor",
    side_effects=[
        DrugSideEffect(
            symptom_key="diarrhea",
            symptom_label="Diarrhea",
            evidence=EvidenceStrength.ESTABLISHED,
            frequency_pct="2-4% short-term; higher long-term",
            notes="Long-term use (>1yr) associated with increased C. diff and altered microbiome.",
        ),
        DrugSideEffect(
            symptom_key="hypomagnesemia",
            symptom_label="Hypomagnesemia (low magnesium)",
            evidence=EvidenceStrength.WELL_KNOWN,
            mechanism="Reduced intestinal magnesium absorption",
            notes="FDA warning. Can cause muscle cramps, dizziness, arrhythmia with prolonged use.",
        ),
        DrugSideEffect(
            symptom_key="headache",
            symptom_label="Headache",
            evidence=EvidenceStrength.ESTABLISHED,
            frequency_pct="2-5%",
        ),
        DrugSideEffect(
            symptom_key="abdominal_bloating",
            symptom_label="Bloating / Flatulence",
            evidence=EvidenceStrength.ESTABLISHED,
            frequency_pct="2-5%",
        ),
        DrugSideEffect(
            symptom_key="nausea",
            symptom_label="Nausea",
            evidence=EvidenceStrength.ESTABLISHED,
            frequency_pct="2-5%",
        ),
    ],
))

_register(DrugProfile(
    generic_name="pantoprazole",
    brand_names=["Protonix"],
    drug_class="Proton Pump Inhibitor",
    side_effects=[
        DrugSideEffect(
            symptom_key="diarrhea",
            symptom_label="Diarrhea",
            evidence=EvidenceStrength.ESTABLISHED,
        ),
        DrugSideEffect(
            symptom_key="hypomagnesemia",
            symptom_label="Hypomagnesemia",
            evidence=EvidenceStrength.WELL_KNOWN,
            mechanism="Reduced intestinal magnesium absorption",
        ),
        DrugSideEffect(
            symptom_key="headache",
            symptom_label="Headache",
            evidence=EvidenceStrength.ESTABLISHED,
        ),
    ],
))

# ── Bile acid sequestrants ─────────────────────────────────────────────────────

_register(DrugProfile(
    generic_name="cholestyramine",
    brand_names=["Questran", "Prevalite"],
    drug_class="Bile Acid Sequestrant",
    side_effects=[
        DrugSideEffect(
            symptom_key="constipation",
            symptom_label="Constipation",
            evidence=EvidenceStrength.WELL_KNOWN,
            frequency_pct=">10%",
        ),
        DrugSideEffect(
            symptom_key="abdominal_bloating",
            symptom_label="Bloating / Flatulence",
            evidence=EvidenceStrength.WELL_KNOWN,
            frequency_pct=">10%",
        ),
        DrugSideEffect(
            symptom_key="nausea",
            symptom_label="Nausea",
            evidence=EvidenceStrength.ESTABLISHED,
        ),
        DrugSideEffect(
            symptom_key="fat_soluble_vitamin_deficiency",
            symptom_label="Fat-soluble vitamin malabsorption (A, D, E, K)",
            evidence=EvidenceStrength.ESTABLISHED,
            mechanism="Bile acid binding impairs fat and fat-soluble vitamin absorption.",
            notes="Long-term use warrants monitoring of vitamins D, K, and coagulation.",
        ),
        DrugSideEffect(
            symptom_key="bruising",
            symptom_label="Easy bruising",
            evidence=EvidenceStrength.PROBABLE,
            mechanism="Vitamin K malabsorption → reduced clotting factor synthesis",
            notes="Important interaction: warfarin levels affected; monitor INR.",
        ),
    ],
))

# ── NSAIDs ─────────────────────────────────────────────────────────────────────

_register(DrugProfile(
    generic_name="ibuprofen",
    brand_names=["Advil", "Motrin", "Nurofen"],
    drug_class="NSAID",
    side_effects=[
        DrugSideEffect(
            symptom_key="abdominal_pain",
            symptom_label="GI pain / Gastritis",
            evidence=EvidenceStrength.WELL_KNOWN,
            mechanism="COX-1 inhibition reduces prostaglandin GI mucosal protection.",
            frequency_pct=">10% with regular use",
        ),
        DrugSideEffect(
            symptom_key="nausea",
            symptom_label="Nausea",
            evidence=EvidenceStrength.WELL_KNOWN,
            frequency_pct=">5%",
        ),
        DrugSideEffect(
            symptom_key="diarrhea",
            symptom_label="Diarrhea",
            evidence=EvidenceStrength.ESTABLISHED,
        ),
        DrugSideEffect(
            symptom_key="bruising",
            symptom_label="Bruising / Bleeding risk",
            evidence=EvidenceStrength.ESTABLISHED,
            mechanism="COX-1 inhibition reduces thromboxane A2, impairing platelet aggregation.",
        ),
        DrugSideEffect(
            symptom_key="headache",
            symptom_label="Headache (rebound)",
            evidence=EvidenceStrength.ESTABLISHED,
            notes="Medication-overuse headache with frequent use (>15 days/month).",
        ),
    ],
))

# ── Steroids ───────────────────────────────────────────────────────────────────

_register(DrugProfile(
    generic_name="prednisone",
    brand_names=["Deltasone", "Rayos"],
    drug_class="Corticosteroid",
    side_effects=[
        DrugSideEffect(
            symptom_key="bruising",
            symptom_label="Easy bruising / Skin fragility",
            evidence=EvidenceStrength.WELL_KNOWN,
            mechanism="Corticosteroids thin skin by reducing collagen synthesis.",
            frequency_pct=">10% with long-term use",
        ),
        DrugSideEffect(
            symptom_key="skin_rash",
            symptom_label="Skin changes / Acne",
            evidence=EvidenceStrength.WELL_KNOWN,
        ),
        DrugSideEffect(
            symptom_key="abdominal_pain",
            symptom_label="GI irritation",
            evidence=EvidenceStrength.ESTABLISHED,
        ),
        DrugSideEffect(
            symptom_key="hypokalemia",
            symptom_label="Hypokalemia (low potassium)",
            evidence=EvidenceStrength.ESTABLISHED,
            mechanism="Mineralocorticoid effect promotes renal potassium excretion.",
        ),
        DrugSideEffect(
            symptom_key="insomnia",
            symptom_label="Insomnia / Sleep disruption",
            evidence=EvidenceStrength.WELL_KNOWN,
        ),
    ],
))

# ── Anticoagulants ─────────────────────────────────────────────────────────────

_register(DrugProfile(
    generic_name="warfarin",
    brand_names=["Coumadin", "Jantoven"],
    drug_class="Anticoagulant",
    side_effects=[
        DrugSideEffect(
            symptom_key="bruising",
            symptom_label="Easy bruising / Bleeding",
            evidence=EvidenceStrength.WELL_KNOWN,
            mechanism="Vitamin K antagonism reduces synthesis of clotting factors II, VII, IX, X.",
            frequency_pct=">10%",
            notes="Any unexplained bruising in a warfarin patient warrants INR check.",
        ),
        DrugSideEffect(
            symptom_key="skin_rash",
            symptom_label="Skin necrosis (rare but severe)",
            evidence=EvidenceStrength.PROBABLE,
            notes="Rare; occurs early in therapy due to protein C/S depletion.",
        ),
    ],
))

# ── Antibiotics ────────────────────────────────────────────────────────────────

_register(DrugProfile(
    generic_name="metronidazole",
    brand_names=["Flagyl"],
    drug_class="Antibiotic / Antiprotozoal",
    side_effects=[
        DrugSideEffect(
            symptom_key="nausea",
            symptom_label="Nausea",
            evidence=EvidenceStrength.WELL_KNOWN,
            frequency_pct=">10%",
        ),
        DrugSideEffect(
            symptom_key="diarrhea",
            symptom_label="Diarrhea",
            evidence=EvidenceStrength.ESTABLISHED,
        ),
        DrugSideEffect(
            symptom_key="headache",
            symptom_label="Headache",
            evidence=EvidenceStrength.ESTABLISHED,
        ),
        DrugSideEffect(
            symptom_key="dizziness",
            symptom_label="Dizziness",
            evidence=EvidenceStrength.ESTABLISHED,
        ),
        DrugSideEffect(
            symptom_key="peripheral_neuropathy",
            symptom_label="Peripheral neuropathy",
            evidence=EvidenceStrength.ESTABLISHED,
            notes="Risk with prolonged or repeated courses. Reversible on discontinuation.",
        ),
    ],
))

# ── Lookup helpers ─────────────────────────────────────────────────────────────

def lookup_drug(name: str) -> Optional[DrugProfile]:
    """Look up a drug by generic or brand name (case-insensitive)."""
    return DRUG_DATABASE.get(name.lower().strip().replace(" ", "_"))


def flag_interactions(
    drug_names: list[str],
    active_symptom_keys: set[str],
) -> list[dict]:
    """
    For each named drug, return side effects that overlap with active symptoms.

    Returns a list of dicts with keys: drug, side_effect, evidence, mechanism, notes.
    Sorted: WELL_KNOWN first, then ESTABLISHED, etc.
    """
    _strength_order = {
        EvidenceStrength.WELL_KNOWN: 0,
        EvidenceStrength.ESTABLISHED: 1,
        EvidenceStrength.PROBABLE: 2,
        EvidenceStrength.POSSIBLE: 3,
    }

    results = []
    for name in drug_names:
        profile = lookup_drug(name)
        if not profile:
            continue
        for se in profile.flag_for_symptoms(active_symptom_keys):
            results.append({
                "drug": profile.generic_name,
                "brand_names": profile.brand_names,
                "drug_class": profile.drug_class,
                "symptom_key": se.symptom_key,
                "symptom_label": se.symptom_label,
                "evidence": se.evidence.value,
                "mechanism": se.mechanism,
                "frequency_pct": se.frequency_pct,
                "notes": se.notes,
            })

    results.sort(key=lambda r: _strength_order.get(EvidenceStrength(r["evidence"]), 99))
    return results
