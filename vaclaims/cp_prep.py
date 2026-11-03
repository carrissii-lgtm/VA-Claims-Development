"""C&P exam prep sheets: for a diagnostic code, what each rating level requires, what the examiner has to record to
support it, and the Part 4 rules that govern the exam.
"""

import re
from dataclasses import dataclass, field

from .cfr import CFR, default_cfr
from .schedule import DiagnosticCode, load

MEASURES: tuple[tuple[str, str], ...] = (
    (r"\bflexion\b", "Flexion, measured in degrees with a goniometer"),
    (r"\bextension\b", "Extension, measured in degrees"),
    (r"\babduction\b", "Abduction, measured in degrees"),
    (r"\brotation\b", "Rotation, measured in degrees"),
    (r"\bankylosis\b", "Whether the joint is fixed (ankylosed), and at what angle"),
    (r"instability|subluxation", "Instability or subluxation, and whether a cane, crutch, walker, or brace is prescribed"),
    (r"\bMETs?\b", "Workload in METs at which symptoms appear (exercise test, or the examiner's estimate)"),
    (r"ejection fraction", "Left ventricular ejection fraction"),
    (r"hypertrophy|dilatation", "Cardiac hypertrophy or dilatation on EKG, echocardiogram, or X-ray"),
    (r"FEV-?1|FVC|DLCO", "Pulmonary function tests: FEV-1, FVC, FEV-1/FVC, DLCO (percent predicted)"),
    (r"diastolic|systolic", "Blood pressure readings, diastolic and systolic, on repeated measurements"),
    (r"incapacitating episodes?", "Number and total length of incapacitating episodes in the past 12 months"),
    (r"prostrating attacks?", "How often prostrating attacks occur, averaged over the last several months"),
    (r"percent of the entire body|exposed areas", "Percent of the entire body and of exposed areas affected"),
    (r"systemic therapy|corticosteroid|immunosuppressive", "Treatment required (topical or systemic) and how many weeks in the past 12 months"),
    (r"occupational and social impairment", "How symptoms affect work and relationships, with specific examples"),
    (r"suicidal ideation|panic attacks?|memory", "Specific psychiatric symptoms, how often they occur, and how severe they are"),
    (r"\binsulin\b|hypoglycemic|restricted diet|regulation of activities", "Medication, diet, and activity restrictions required"),
    (r"seizures?", "Seizure type, how often they occur, and when the last one occurred"),
    (r"CPAP|breathing assistance device", "Whether a breathing assistance device such as CPAP is required"),
    (r"\bparalysis\b|\bneuritis\b|\bneuralgia\b", "Nerve involvement: mild, moderate, moderately severe, severe, or complete"),
    (r"weight loss|weight gain", "Weight changes against the veteran's baseline"),
    (r"(?:times?|episodes?|attacks?) (?:per|a) (?:year|week|month)|weekly|daily", "How often episodes or symptoms occur"),
    (r"\bscars?\b|disfigurement", "Size and location of scars, and whether they are painful or unstable"),
)

# Exam rules by section of the rating schedule; every code also gets the general rules.
GENERAL_RULES = ("4.2", "4.10")
RULES_BY_SECTION: dict[str, tuple[str, ...]] = {
    "4.71a": ("4.40", "4.45", "4.46", "4.59"),
    "4.73": ("4.40", "4.45", "4.56"),
    "4.104": ("4.100",),
    "4.97": ("4.96",),
    "4.124a": ("4.120", "4.123", "4.124"),
    "4.130": ("4.125", "4.126"),
    "4.85": ("4.85", "4.86"),
    "4.118": ("4.118",),
}

PREP_BY_SECTION: dict[str, tuple[str, ...]] = {
    "4.71a": (
        "Describe pain, weakness, fatigue, and loss of coordination, and when they start during movement (§§ 4.40, 4.45).",
        "Describe flare-ups: how often, how long they last, what brings them on, and what you cannot do during one. "
        "Examiners are expected to estimate the motion lost during flare-ups (Sharp v. Shulkin, 29 Vet. App. 26 "
        "(2017)).",
        "Mention any brace, cane, or other device you use and who prescribed it.",
    ),
    "4.73": ("Describe weakness, fatigue, and loss of power or coordination in the injured muscles (§ 4.56).",),
    "4.130": (
        "Keep a log of symptoms: how often they happen, how severe, and how long they last (§ 4.126(a)).",
        "Have specific examples of effects on work, family, and friendships, not general statements (§ 4.126(a)).",
        "Ask someone who knows you well for a written statement about changes they have seen.",
    ),
    "4.104": ("Note which activities bring on shortness of breath, fatigue, chest pain, or dizziness (§ 4.100).",),
    "4.97": ("Bring your inhaler and medication list; the examiner may need to know what you took before the test (§ 4.96).",),
    "4.124a": ("Describe numbness, tingling, pain, and weakness, and where in the limb they occur (§ 4.120).",),
}

COMMON_PREP = (
    "Attend the exam, or reschedule before the date if you cannot. Missing it without good cause (such as illness or "
    "a death in the immediate family) means an original claim is rated on the evidence already on file, and a "
    "supplemental claim or claim for an increase is denied (§ 3.655(a)-(b)).",
    "Describe how the condition affects ordinary daily life and work (§ 4.10).",
    "Bring a list of medications, including side effects, and any records the examiner may not have.",
    "Bring a certified symptom log (`python -m vaclaims diary`) showing how often symptoms occur and how long they last.",
    "Describe a typical day and your worst days accurately; do not exaggerate or minimize.",
)


@dataclass
class PrepSheet:
    code: DiagnosticCode
    measures: list[str]
    rules: list[tuple[str, str, str]]
    prep: list[str]
    tiers: list[tuple[int, list[str]]] = field(default_factory=list)


def _tiers(dc: DiagnosticCode) -> list[tuple[int, list[str]]]:
    by_rating: dict[int, list[str]] = {}
    for c in dc.criteria:
        label = " > ".join(c.context[1:] if dc.formulas and c.context else c.context)
        text = f"{label} > {c.text}" if label else c.text
        sides = "" if list(c.ratings) == ["Rating"] else " (" + ", ".join(f"{k} {v}%" for k, v in c.ratings.items()) + ")"
        by_rating.setdefault(c.rating, []).append(text + sides)
    return sorted(by_rating.items(), reverse=True)


def prep_sheet(code: str, cfr: CFR | None = None) -> PrepSheet:
    cfr = cfr or default_cfr()
    dc = load().get(code)
    if dc is None:
        raise KeyError(f"No diagnostic code {code} in 38 C.F.R. Part 4")
    text = " ".join([dc.title, *dc.instructions, *dc.notes, *(c.text for c in dc.criteria), *(x for c in dc.criteria for x in c.context)])
    measures = list(dict.fromkeys(desc for pattern, desc in MEASURES if re.search(pattern, text, re.I)))
    rules = []
    for number in (*RULES_BY_SECTION.get(dc.section, ()), *GENERAL_RULES):
        section = cfr.get(number)
        rules.append((number, section.heading, section.paragraphs[0] if section.paragraphs else ""))
    prep = [*PREP_BY_SECTION.get(dc.section, ()), *COMMON_PREP]
    return PrepSheet(dc, measures, rules, prep, _tiers(dc))


def markdown(sheet: PrepSheet) -> str:
    dc = sheet.code
    lines = [f"# C&P exam prep: DC {dc.code} {dc.full_title}", "",
             f"{dc.citation}. Not legal or medical advice; the examiner decides what to test.", ""]
    if dc.formulas:
        lines += [f"Rated under: {', '.join(dc.formulas)}", ""]
    if sheet.tiers:
        lines += ["## What each rating requires", "", "| Rating | Criteria in the regulation |", "| --- | --- |"]
        for rating, texts in sheet.tiers:
            lines.append(f"| {rating}% | " + "<br>".join(t.replace("|", "/") for t in texts) + " |")
        lines.append("")
    else:
        lines += ["## How it is rated", ""]
        lines += [f"- {i}" for i in dc.instructions] or ["- No criteria could be read from the regulation text."]
        if dc.refers_to:
            lines.append(f"- See also: {', '.join('DC ' + c for c in dc.refers_to)}")
        lines.append("")
    if sheet.measures:
        lines += ["## What the examiner needs to record", ""]
        lines += [f"- [ ] {m}" for m in sheet.measures]
        lines.append("")
    lines += ["## Rules that apply to this exam", ""]
    for number, heading, first in sheet.rules:
        lines.append(f"- **§ {number} {heading}** {first[:400]}{'…' if len(first) > 400 else ''}")
    lines += ["", "## Before the exam", ""]
    lines += [f"- [ ] {p}" for p in sheet.prep]
    if dc.notes:
        lines += ["", "## Notes in the regulation", ""] + [f"- {n}" for n in dc.notes]
    return "\n".join(lines) + "\n"
