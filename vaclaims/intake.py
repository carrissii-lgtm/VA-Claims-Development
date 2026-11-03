"""Document intake: classify an uploaded document, attach it to the claim elements it bears on, and give it starting
rubric ratings with reasons. Works on text; scanned PDFs need text extraction first. Real documents belong in
`private/`, which git ignores. Classification is a keyword scan; confirm each result.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import decision_letter, exam_review, nexus, statements
from .evidence import Evidence, weigh
from .service_connection import THEORIES


@dataclass(frozen=True)
class DocType:
    key: str
    label: str
    patterns: tuple[str, ...]
    elements: tuple[str, ...]
    weighing: str
    authority: tuple[str, ...]
    kind: str | None


DOC_TYPES: tuple[DocType, ...] = (
    DocType("decision_letter", "VA decision letter", (r"what we decided", r"reasons? for (?:the )?decision",
            r"favorable findings"), (), "Lists what VA decided, its favorable findings (binding), and the reasons for "
            "denial; run the decision-letter reader.", ("3.103(f)", "3.104(c)"), None),
    DocType("va_notice", "VA notice letter", (r"we need (?:the following|more)", r"unable to obtain",
            r"duty to assist", r"evidence (?:we )?(?:still )?need"), (), "Tells what VA still needs or could not "
            "obtain; turn each request into a to-do with its response date.", ("3.159(b)(1)", "3.159(e)(1)"), None),
    DocType("cp_exam", "VA examination (C&P)", (r"disability benefits questionnaire", r"compensation and pension",
            r"\bC&P\b", r"VA examin(?:er|ation)"), ("current_disability", "diagnosis", "nexus", "causation_or_aggravation",
            "link"), "Strong on diagnosis and severity if adequate; run the exam review for defects before relying on "
            "or rebutting its opinion.", ("4.2", "4.40"), "medical_opinion"),
    DocType("nexus_opinion", "Private medical opinion", (r"at least as likely as not", r"more likely than not",
            r"less likely than not", r"medical opinion"), ("nexus", "causation_or_aggravation", "link",
            "not_natural_progress"), "Weighed by its reasoning, history, and certainty; run the nexus review.",
            ("3.159(a)(1)",), "medical_opinion"),
    DocType("dd214", "DD-214 / service record", (r"DD Form 214", r"certificate of release or discharge",
            r"character of service"), ("service", "exposure", "pow_status"), "Official record; establishes service "
            "dates, character of discharge, locations, and decorations (combat decorations relax proof of in-service "
            "events).", ("3.203", "3.304(d)"), "official_record"),
    DocType("personnel", "Service personnel record", (r"personnel (?:record|file)", r"evaluation report",
            r"\bNCOER\b|\bOER\b|\bEPR\b|\bOPR\b", r"assignment history"), ("in_service", "stressor", "exposure",
            "service"), "Strong on duties, locations, and behavior changes; in personal-assault PTSD claims, markers "
            "such as transfer requests or performance changes count.", ("3.304(f)(5)",), "official_record"),
    DocType("str", "Service treatment record", (r"service treatment record", r"sick call",
            r"chronological record of medical care", r"\bSF ?600\b", r"separation (?:exam|physical)"),
            ("in_service", "increase", "preexisting", "manifest_in_period"), "Made at the time, so strong on timing; "
            "silence in these records is not proof nothing happened.", ("3.303(a)",), "official_record"),
    DocType("lay_statement", "Lay or buddy statement", (r"21-4138", r"21-10210", r"statement in support",
            r"lay/witness", r"I (?:saw|observed|witnessed|noticed)"), ("in_service", "stressor", "current_disability",
            "objective_indications"), "Competent on what the writer observed; weighed for certification, competence "
            "on the element, consistency, and timing.", ("3.159(a)(2)", "3.200(b)"), "lay_statement"),
    DocType("treatment", "VA or private treatment record", (r"progress note", r"chief complaint", r"assessment and plan",
            r"history of present illness", r"\bdiagnos\w+", r"\bVAMC\b|medical center|clinic"),
            ("current_disability", "diagnosis", "listed_disease", "qualifying_illness"), "Strong on diagnosis and "
            "severity; weight depends on detail and timing.", ("3.159(c)(1)", "3.159(c)(2)", "4.2"), "medical_record"),
    DocType("literature", "Medical literature", (r"\bet al\b", r"\babstract\b", r"\bjournal\b", r"\bdoi\b"),
            ("nexus", "causation_or_aggravation", "link"), "Weak alone; stronger when a clinician applies it to the "
            "veteran's facts in an opinion.", (), None),
)


@dataclass
class IntakeResult:
    file: str
    doc_type: DocType | None
    matched: list[str]
    elements: list[str]
    evidence: Evidence | None
    weight: int | None
    notes: list[str] = field(default_factory=list)
    per_element: dict[str, Evidence] = field(default_factory=dict)

    def evidence_for(self, element: str) -> Evidence | None:
        """The evidence this document gives on one element; a VA exam can support the diagnosis but oppose the link."""
        return self.per_element.get(element, self.evidence)


def classify(text: str) -> tuple[DocType | None, list[str]]:
    best, best_hits = None, []
    for t in DOC_TYPES:
        hits = [p for p in t.patterns if re.search(p, text, re.I)]
        if len(hits) > len(best_hits):
            best, best_hits = t, hits
    # A medical opinion names the records it reviewed (service treatment records, progress notes); its probability
    # language, not those mentions, decides what it is.
    opinion = next(t for t in DOC_TYPES if t.key == "nexus_opinion")
    opinion_hits = [p for p in opinion.patterns if re.search(p, text, re.I)]
    if best is not None and best.key in ("str", "treatment") and opinion_hits:
        return opinion, opinion_hits
    return best, best_hits


def intake(path: str | Path, theory: str, record_onset: str = "") -> IntakeResult:
    from .documents import load

    document = load(path)
    text = document.text
    doc, hits = classify(text)
    name = Path(path).name
    read_notes = [n for n in (document.summary(), *document.notes) if n]
    if doc is None:
        return IntakeResult(name, None, [], [], None, None,
                            ["Could not identify the document type; classify it by hand."] + read_notes)
    keys = [e.key for e in THEORIES[theory].elements]
    elements = [e for e in doc.elements if e in keys]
    notes = [doc.weighing + (f" ({'; '.join('§ ' + a for a in doc.authority)})" if doc.authority else "")] + read_notes
    page = document.page_of_pattern("|".join(hits)) if len(document.pages) > 1 else None
    if page:
        notes.append(f"Identified from page {page}.")
    evidence = None
    per_element: dict[str, Evidence] = {}
    if doc.key == "decision_letter":
        reading = decision_letter.read(text)
        notes.append(f"Favorable findings: {len(reading.favorable_findings)}; problems for review: "
                     f"{', '.join(reading.problems) or 'none found'}.")
    elif doc.key == "cp_exam":
        defects = exam_review.review_exam(text, theory)
        notes.append("Exam defects: " + ("; ".join(d.key for d in defects) or "none found by the text scan") + ".")
        favorable = not re.search(r"less likely than not", text, re.I)
        evidence = Evidence(f"VA examination ({name})", "medical_opinion", favorable,
                            {"competence": "strong", "factual_accuracy": "adequate",
                             "rationale": "weak" if any(d.key == "no_rationale" for d in defects) else "adequate"})
        diagnosed = re.search(r"\bdiagnos\w*", text, re.I)
        per_element = {e: Evidence(f"VA examination diagnosis ({name})", "medical_record", True,
                                   {"competence": "strong", "factual_accuracy": "adequate",
                                    "contemporaneity": "strong", "consistency": "adequate"})
                       for e in ("current_disability", "diagnosis") if diagnosed}
    elif doc.key == "nexus_opinion":
        r = nexus.review(text, theory)
        evidence = Evidence(f"Medical opinion ({name})", "medical_opinion", r.favorable is not False, r.suggested_ratings)
        notes.append(f"Nexus review gaps: {', '.join(f.item.key for f in r.problems) or 'none'}.")
    elif doc.key == "lay_statement":
        element = elements[0] if elements else "current_disability"
        weighed = statements.weigh_statement(text, element, record_onset=record_onset, description=f"Statement ({name})")
        evidence = weighed.evidence
        notes += weighed.reasons[:2]
    elif doc.kind:
        dated = bool(re.search(r"\b(?:19|20)\d{2}\b", text))
        evidence = Evidence(f"{doc.label} ({name})", doc.kind, True,
                            {"competence": "strong", "factual_accuracy": "adequate",
                             "contemporaneity": "strong" if dated else "weak", "consistency": "adequate"})
    if not elements and doc.elements:
        notes.append(f"Bears on elements not in the {theory} theory: {', '.join(doc.elements)}.")
    weight = weigh(evidence).weight if evidence else None
    return IntakeResult(name, doc, hits, elements, evidence, weight, notes, per_element)
