"""Elements of each theory of service connection under 38 C.F.R. Part 3, as checklists tied to the regulation text."""

import re
from dataclasses import dataclass, field

from .cfr import CFR, default_cfr
from .evidence import Evidence, weigh_element


@dataclass(frozen=True)
class Element:
    key: str
    requirement: str
    citation: str
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class Theory:
    key: str
    name: str
    citation: str
    elements: tuple[Element, ...]
    list_citations: tuple[str, ...] = ()
    cautions: tuple[str, ...] = ()


CURRENT_DISABILITY = Element(
    "current_disability",
    "A current disability: a diagnosis, or persistent or recurrent symptoms, during the claim period.",
    "3.303(a)",
    ("VA or private treatment records with a diagnosis", "VA examination", "Lay statements of observable symptoms"),
)

THEORIES: dict[str, Theory] = {t.key: t for t in (
    Theory(
        "direct", "Direct service connection", "3.303",
        (
            CURRENT_DISABILITY,
            Element("in_service", "A disease, injury, or event in service.", "3.303(a)",
                    ("Service treatment records", "Service personnel records", "Lay and buddy statements")),
            Element("nexus", "A link between the current disability and the in-service disease, injury, or event; "
                    "a disease first diagnosed after discharge qualifies when all the evidence shows it was incurred in service.",
                    "3.303(d)", ("Medical opinion with rationale (\"at least as likely as not\")", "Treatise evidence tied to the facts")),
        ),
        cautions=("For a chronic disease listed in § 3.309(a) shown in service, later manifestations are service connected "
                  "without a nexus opinion, and continuity of symptomatology can substitute for one (§ 3.303(b)).",
                  "For combat veterans, satisfactory lay evidence of in-service incurrence is accepted if consistent with "
                  "the circumstances of that service (§ 3.304(d))."),
    ),
    Theory(
        "ptsd", "Posttraumatic stress disorder", "3.304(f)",
        (
            Element("diagnosis", "A PTSD diagnosis conforming to DSM-5 under § 4.125(a).", "3.304(f)",
                    ("VA examination", "Private psychiatric or psychological evaluation")),
            Element("stressor", "Credible supporting evidence that the claimed in-service stressor occurred, unless a relaxed "
                    "standard applies (diagnosis in service, combat, fear of hostile military or terrorist activity, POW, "
                    "or personal assault).", "3.304(f)",
                    ("Personnel records", "Unit records", "Buddy statements", "Markers of behavior change (personal assault)")),
            Element("link", "Medical evidence linking current symptoms to the in-service stressor.", "3.304(f)",
                    ("VA examination", "Private medical opinion")),
        ),
        cautions=("Fear-of-hostile-activity stressors must be confirmed by a VA or VA-contracted psychiatrist or "
                  "psychologist (§ 3.304(f)(3)).",),
    ),
    Theory(
        "secondary", "Secondary service connection", "3.310",
        (
            CURRENT_DISABILITY,
            Element("service_connected", "An already service-connected disability.", "3.310(a)", ("Rating decision",)),
            Element("causation_or_aggravation", "The current disability is proximately due to the service-connected "
                    "disability, or was aggravated by it beyond its natural progress.", "3.310(a)",
                    ("Medical opinion addressing both causation and aggravation",)),
        ),
        cautions=("Aggravation requires medical evidence of the baseline level of severity before the aggravation "
                  "(§ 3.310(b)).",),
    ),
    Theory(
        "chronic_presumptive", "Presumptive service connection: chronic disease", "3.307(a)(3)",
        (
            Element("service", "90 days or more of continuous service during a war period or after December 31, 1946.",
                    "3.307(a)(1)", ("DD-214",)),
            Element("listed_disease", "A chronic disease listed in § 3.309(a).", "3.309(a)", ("Diagnosis",)),
            Element("manifest_in_period", "Manifest to 10 percent or more within 1 year of separation "
                    "(3 years for Hansen's disease and tuberculosis; 7 years for multiple sclerosis).", "3.307(a)(3)",
                    ("Treatment records dated within the period", "Lay evidence of symptoms in the period (§ 3.307(b))")),
            Element("not_rebutted", "No affirmative evidence of an intercurrent cause or other rebuttal.", "3.307(d)"),
        ),
        list_citations=("3.309(a)",),
    ),
    Theory(
        "herbicide", "Presumptive service connection: herbicide agents", "3.307(a)(6)",
        (
            Element("exposure", "Service in a location and period where herbicide exposure is presumed.", "3.307(a)(6)",
                    ("DD-214", "Personnel records showing location and dates")),
            Element("listed_disease", "A disease listed in § 3.309(e).", "3.309(e)", ("Diagnosis",)),
            Element("manifest_in_period", "Manifest to a compensable degree at any time after service, except the "
                    "conditions with time limits in § 3.307(a)(6)(ii).", "3.307(a)(6)", ("Treatment records",)),
            Element("not_rebutted", "No affirmative evidence of an intercurrent cause or other rebuttal.", "3.307(d)"),
        ),
        list_citations=("3.309(e)",),
        cautions=("The PACT Act of 2022 added hypertension and monoclonal gammopathy of undetermined significance "
                  "(MGUS) to the herbicide presumptions in 38 U.S.C. § 1116; § 3.309(e) as published here does not list "
                  "them. Check the statute before treating a condition as unlisted.",),
    ),
    Theory(
        "camp_lejeune", "Presumptive service connection: Camp Lejeune water", "3.307(a)(7)",
        (
            Element("exposure", "At least 30 days at Camp Lejeune between August 1, 1953 and December 31, 1987.",
                    "3.307(a)(7)", ("Personnel records",)),
            Element("listed_disease", "A disease listed in § 3.309(f).", "3.309(f)", ("Diagnosis",)),
            Element("not_rebutted", "No affirmative evidence of an intercurrent cause or other rebuttal.", "3.307(d)"),
        ),
        list_citations=("3.309(f)",),
    ),
    Theory(
        "pow", "Presumptive service connection: former prisoner of war", "3.309(c)",
        (
            Element("pow_status", "Former prisoner of war (with at least 30 days' internment for the § 3.309(c)(2) diseases).",
                    "3.309(c)", ("Personnel records",)),
            Element("listed_disease", "A disease listed in § 3.309(c).", "3.309(c)", ("Diagnosis",)),
            Element("manifest", "Manifest to 10 percent or more at any time after discharge.", "3.307(a)(5)",
                    ("Treatment records",)),
        ),
        list_citations=("3.309(c)(1)", "3.309(c)(2)"),
    ),
    Theory(
        "gulf_war", "Persian Gulf War undiagnosed illness or chronic multisymptom illness", "3.317(a)",
        (
            Element("service", "Persian Gulf veteran: service in the Southwest Asia theater of operations.", "3.317(e)(1)",
                    ("DD-214", "Personnel records")),
            Element("qualifying_illness", "An undiagnosed illness or a medically unexplained chronic multisymptom illness "
                    "(such as chronic fatigue syndrome, fibromyalgia, or functional gastrointestinal disorders).",
                    "3.317(a)", ("Medical records", "VA examination")),
            Element("objective_indications", "Objective indications of chronic disability, including signs and "
                    "non-medical indicators that can be independently verified, lasting 6 months or more.", "3.317(a)",
                    ("Medical records", "Lay statements", "Time lost from work")),
        ),
        list_citations=("3.317(a)", "3.317(b)"),
    ),
    Theory(
        "particulate_matter", "Presumptive service connection: fine particulate matter (burn pits)", "3.320",
        (
            Element("service", "A qualifying period of service in a listed location and period.", "3.320(a)(5)",
                    ("DD-214", "Personnel records")),
            Element("listed_disease", "A chronic disease or rare cancer listed in § 3.320(a)(2) or (a)(3), manifested "
                    "to any degree after the qualifying service.", "3.320(a)(2)", ("Diagnosis",)),
            Element("no_exception", "No affirmative evidence that the disease was not incurred in service, was caused by "
                    "a supervening event, or resulted from willful misconduct.", "3.320(b)"),
        ),
        list_citations=("3.320(a)(2)", "3.320(a)(3)"),
    ),
    Theory(
        "aggravation", "Aggravation of a preservice disability", "3.306",
        (
            Element("preexisting", "The condition was noted at entry, or clear and unmistakable evidence shows it "
                    "preexisted service (otherwise the veteran is presumed sound).", "3.304(b)",
                    ("Entrance examination", "Pre-service medical records")),
            Element("increase", "An increase in disability during service.", "3.306(a)",
                    ("Service treatment records showing worsening",)),
            Element("not_natural_progress", "No specific finding that the increase was due to the natural progress "
                    "of the disease.", "3.306(a)", ("Medical opinion",)),
        ),
    ),
    Theory(
        "cause_of_death", "Survivor benefits: service-connected cause of death", "3.312",
        (
            Element("death_record", "The cause of death, shown by the death certificate and, where available, the "
                    "autopsy report.", "3.312(a)", ("Death certificate", "Autopsy report", "Final hospital records")),
            Element("service_connected", "A service-connected disability; service connection can also be established "
                    "in the survivor's claim, including by presumption.", "3.312(a)",
                    ("Rating decision", "Service records", "Presumptive service history")),
            Element("principal_or_contributory", "The service-connected disability was the principal cause of death, "
                    "alone or jointly with another condition, or contributed substantially or materially to it.",
                    "3.312(b)", ("Medical opinion addressing the death",)),
        ),
        cautions=("A contributory cause must have contributed substantially or materially, not casually shared in "
                  "producing death (§ 3.312(c)(1)).",
                  "The determination is made without recourse to speculation, after analysis of all the facts, "
                  "particularly autopsy reports (§ 3.312(a))."),
    ),
    Theory(
        "dic_total_disability", "Survivor benefits: death not service connected, long-term total rating", "3.22",
        (
            Element("not_willful_misconduct", "The death was not the result of the veteran's own willful misconduct.",
                    "3.22(a)(1)", ("Death certificate",)),
            Element("total_rating_period", "The veteran was receiving or entitled to compensation rated totally "
                    "disabling for at least 10 years before death, continuously since release from active duty and "
                    "at least 5 years before death, or, for a former prisoner of war, at least 1 year before death.",
                    "3.22(a)(2)", ("Rating decisions showing the 100 percent or TDIU rating and its dates",)),
        ),
    ),
)}


def listed_conditions(citation: str, cfr: CFR | None = None) -> list[str]:
    """The conditions a presumptive list names, e.g. listed_conditions('3.309(e)')."""
    cfr = cfr or default_cfr()
    lines = cfr.quote(citation).split("\n")[1:]
    out = []
    for line in lines:
        line = re.sub(r"^\([a-z0-9]+\)\s*", "", line).strip()
        if not line or re.match(r"^(The term|For purposes|For the purposes|Note)", line):
            continue
        out.append(line.rstrip("."))
    return out


def find_presumptions(condition: str, cfr: CFR | None = None) -> list[tuple[Theory, str]]:
    """Presumptive theories whose regulation list mentions the condition (simple word match; confirm by reading)."""
    cfr = cfr or default_cfr()
    words = [w for w in re.findall(r"[a-z]+", condition.lower()) if len(w) > 2]
    hits = []
    for theory in THEORIES.values():
        for cite in theory.list_citations:
            for item in listed_conditions(cite, cfr):
                if words and all(w in item.lower() for w in words):
                    hits.append((theory, item))
    return hits


@dataclass
class ElementStatus:
    element: Element
    status: str  # "established", "not established", "no evidence"
    detail: str = ""


@dataclass
class TheoryAssessment:
    theory: Theory
    elements: list[ElementStatus] = field(default_factory=list)

    @property
    def met(self) -> bool:
        return all(e.status == "established" for e in self.elements)

    @property
    def missing(self) -> list[Element]:
        return [e.element for e in self.elements if e.status != "established"]


def assess(theory_key: str, evidence: dict[str, list[Evidence]]) -> TheoryAssessment:
    """Weigh the evidence offered on each element of a theory; elements with no evidence are reported as gaps."""
    theory = THEORIES[theory_key]
    unknown = set(evidence) - {e.key for e in theory.elements}
    if unknown:
        raise KeyError(f"{theory_key} has no element(s) {sorted(unknown)}; elements: {[e.key for e in theory.elements]}")
    result = TheoryAssessment(theory)
    for element in theory.elements:
        items = evidence.get(element.key, [])
        if not items:
            result.elements.append(ElementStatus(element, "no evidence", "Needed: " + "; ".join(element.evidence)))
            continue
        weighed = weigh_element(items)
        result.elements.append(ElementStatus(element, weighed.outcome, weighed.explanation))
    return result
