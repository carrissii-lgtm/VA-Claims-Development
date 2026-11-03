"""Evidence inventory: for each element of a claim, the documents in hand (from intake), their weights, the element's
status, and what to request next, including which records VA must help obtain (38 C.F.R. § 3.159(c)).
"""

from dataclasses import dataclass, field
from pathlib import Path

from .evidence import weigh, weigh_element
from .intake import IntakeResult, intake
from .service_connection import THEORIES

# Where the missing evidence for each kind of element usually comes from, and who must get it.
SOURCES = {
    "service_records": ("Service treatment and personnel records", "VA must make efforts to obtain these "
                        "(§ 3.159(c)(3)); give enough detail to locate them.", "3.159(c)(3)"),
    "va_records": ("VA treatment records", "VA must obtain these (§ 3.159(c)(3)); list the facilities and dates.",
                   "3.159(c)(3)"),
    "private_records": ("Private treatment records", "VA must make reasonable efforts to obtain these "
                        "(§ 3.159(c)(1)); the veteran signs a release naming each provider, or submits them directly.",
                        "3.159(c)(1)"),
    "medical_opinion": ("A medical opinion on the link", "A private opinion (see the nexus checklist), or a VA "
                        "examination, which VA must provide when the § 3.159(c)(4)(i) conditions are met.",
                        "3.159(c)(4)(i)"),
    "death_records": ("Death certificate, autopsy report, and final hospital records", "Request them from the state "
                      "vital records office and the treating hospital; VA weighs autopsy reports particularly "
                      "(§ 3.312(a)).", "3.312(a)"),
    "lay_statements": ("Certified lay or buddy statements", "From people who saw the events or symptoms; must be "
                       "certified (§ 3.200(b)).", "3.200(b)"),
}
ELEMENT_SOURCES = {
    "in_service": ("service_records", "lay_statements"), "stressor": ("service_records", "lay_statements"),
    "current_disability": ("va_records", "private_records", "lay_statements"),
    "diagnosis": ("va_records", "private_records"), "listed_disease": ("va_records", "private_records"),
    "qualifying_illness": ("va_records", "private_records"), "manifest_in_period": ("va_records", "private_records"),
    "nexus": ("medical_opinion",), "causation_or_aggravation": ("medical_opinion",), "link": ("medical_opinion",),
    "not_natural_progress": ("medical_opinion",), "service": ("service_records",), "exposure": ("service_records",),
    "pow_status": ("service_records",), "service_connected": ("va_records",), "increase": ("service_records",),
    "preexisting": ("service_records",), "objective_indications": ("va_records", "lay_statements"),
    "death_record": ("death_records",), "principal_or_contributory": ("medical_opinion",),
    "not_willful_misconduct": ("death_records",), "total_rating_period": ("va_records",),
}
PERSONAL_ASSAULT_SOURCES = (
    "Records from law enforcement authorities, rape crisis centers, mental health counseling centers, hospitals, or "
    "physicians",
    "Pregnancy tests or tests for sexually transmitted diseases",
    "Statements from family members, roommates, fellow service members, or clergy",
    "Behavior changes: a request for a transfer; deterioration in work performance; substance abuse; episodes of "
    "depression, panic attacks, or anxiety without an identifiable cause; unexplained economic or social changes",
)


@dataclass
class ElementInventory:
    key: str
    requirement: str
    citation: str
    documents: list[tuple[str, int | None, bool]]
    status: str
    detail: str
    requests: list[tuple[str, str, str]] = field(default_factory=list)


def build(theory: str, results: list[IntakeResult], personal_assault: bool = False) -> list[ElementInventory]:
    rows = []
    for element in THEORIES[theory].elements:
        docs = [r for r in results if element.key in r.elements and r.evidence_for(element.key) is not None]
        listed = [(r.file, weigh(r.evidence_for(element.key)).weight, r.evidence_for(element.key).favorable) for r in docs]
        if docs:
            weighed = weigh_element([r.evidence_for(element.key) for r in docs])
            status, detail = weighed.outcome, weighed.explanation
        else:
            status, detail = "no evidence", "Nothing uploaded yet supports this element."
        requests = []
        if status != "established":
            requests = [SOURCES[s] for s in ELEMENT_SOURCES.get(element.key, ("private_records",))]
        rows.append(ElementInventory(element.key, element.requirement, element.citation, listed, status, detail,
                                     requests))
    if personal_assault and theory == "ptsd":
        stressor = next((r for r in rows if r.key == "stressor"), None)
        if stressor:
            stressor.requests += [(s, "Alternative evidence for a personal-assault stressor (§ 3.304(f)(5)).",
                                   "3.304(f)(5)") for s in PERSONAL_ASSAULT_SOURCES]
    return rows


def from_files(theory: str, files: list[str | Path], record_onset: str = "",
               personal_assault: bool = False) -> list[ElementInventory]:
    return build(theory, [intake(f, theory, record_onset) for f in files], personal_assault)


def markdown(theory: str, rows: list[ElementInventory]) -> str:
    lines = [f"# Evidence inventory: {THEORIES[theory].name}", "",
             "Weights are heuristics from the evidence rubric, not law.", ""]
    for r in rows:
        lines += [f"## {r.key.replace('_', ' ')} (§ {r.citation}): {r.status}", "", r.requirement, ""]
        for name, weight, favorable in r.documents:
            lines.append(f"- {name}: {weight}/100, {'favorable' if favorable else 'unfavorable'}")
        lines += ["", r.detail, ""]
        if r.requests:
            lines.append("To get:")
            lines += [f"- [ ] {what}: {how}" for what, how, _ in r.requests]
            lines.append("")
    return "\n".join(lines)
