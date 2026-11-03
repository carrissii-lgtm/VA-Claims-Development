"""Nexus letter checklist: what a medical opinion linking a condition to service needs, and a check of a draft letter.

The review is a text scan that flags likely gaps for a person to confirm; it cannot judge medical accuracy.
"""

import re
from dataclasses import dataclass, field

from .evidence import FACTORS

ALL = ("direct", "secondary", "ptsd", "aggravation", "gulf_war")
PRESUMPTIVE = ("chronic_presumptive", "herbicide", "camp_lejeune", "pow", "particulate_matter")

OPINION_QUESTIONS = {
    "direct": ["Is it at least as likely as not (50 percent or greater probability) that the veteran's [CONDITION] "
               "began during, or was caused by, [IN-SERVICE INJURY, DISEASE, OR EVENT, WITH DATES]?"],
    "secondary": ["Is it at least as likely as not (50 percent or greater probability) that the veteran's [CONDITION] "
                  "was caused by the service-connected [SERVICE-CONNECTED CONDITION]?",
                  "Is it at least as likely as not that the veteran's [CONDITION] has been aggravated (permanently worsened "
                  "beyond its natural progress) by the service-connected [SERVICE-CONNECTED CONDITION]? If so, what was "
                  "the baseline severity before the aggravation, based on medical records from before it began?"],
    "ptsd": ["Does the veteran have PTSD diagnosed under DSM-5?",
             "Is it at least as likely as not (50 percent or greater probability) that the veteran's PTSD symptoms are "
             "related to the in-service stressor: [STRESSOR, WITH DATES AND PLACE]?"],
    "aggravation": ["Did the veteran's preexisting [CONDITION] increase in severity during service?",
                    "If so, was that increase beyond the natural progress of the condition?"],
    "gulf_war": ["Does the veteran have an undiagnosed illness or a medically unexplained chronic multisymptom illness "
                 "(such as chronic fatigue syndrome, fibromyalgia, or a functional gastrointestinal disorder)?",
                 "What objective indications of chronic disability are present, and have they lasted 6 months or more?"],
}


@dataclass(frozen=True)
class Item:
    key: str
    ask: str
    why: str
    authority: tuple[str, ...]
    factor: str | None = None
    theories: tuple[str, ...] = ALL
    practical: bool = False


ITEMS: tuple[Item, ...] = (
    Item("credentials", "State your name, credentials, specialty, and experience treating this kind of condition.",
         "Only someone qualified by education, training, or experience can give competent medical evidence.",
         ("38 C.F.R. § 3.159(a)(1)",), "competence"),
    Item("records_reviewed", "List the records you reviewed, with dates: service treatment records, VA and private "
         "treatment records, and the veteran's and witnesses' statements.",
         "An opinion is only as good as the history it rests on; listing the records shows it rests on the full file.",
         FACTORS["factual_accuracy"].authority, "factual_accuracy"),
    Item("history", "Summarize the relevant history accurately: the in-service injury, disease, or event (with dates), "
         "when symptoms started, and the course since.",
         "An opinion based on an inaccurate or incomplete history has little or no probative value.",
         FACTORS["factual_accuracy"].authority, "factual_accuracy"),
    Item("diagnosis", "State the current diagnosis.", "Service connection requires a current disability.",
         ("38 C.F.R. § 3.303(a)",)),
    Item("standard", "Answer the opinion question in the VA's terms: \"at least as likely as not\" (50 percent or "
         "greater probability), or \"more likely than not.\"",
         "VA weighs opinions against this standard; anything weaker reads as no opinion.",
         FACTORS["certainty"].authority, "certainty"),
    Item("no_speculation", "Avoid hedges such as \"may,\" \"might,\" \"possibly,\" \"could,\" or \"cannot rule out\" "
         "in the conclusion.", "Speculative language is given little or no weight.",
         FACTORS["certainty"].authority, "certainty"),
    Item("rationale", "Explain why: the medical reasoning connecting the facts of this veteran's case to your "
         "conclusion, not just the conclusion.",
         "Most of an opinion's probative value comes from its reasoning.", FACTORS["rationale"].authority, "rationale"),
    Item("literature", "Where it helps, cite medical literature or guidelines and tie them to this veteran's facts.",
         "General literature alone is weak, but literature applied to the veteran's facts strengthens the rationale.",
         FACTORS["rationale"].authority, "rationale"),
    Item("contrary_evidence", "Address the evidence against the claim: any negative VA opinion, gaps in treatment, "
         "and other possible causes, and explain why your conclusion still holds.",
         "An opinion that ignores conflicting evidence is less persuasive than one that confronts it.",
         FACTORS["consistency"].authority, "consistency"),
    Item("lay_evidence", "Consider the veteran's own account of symptoms and when they began, and any witness "
         "statements; do not discount them only because no treatment was recorded at the time.",
         "Lay evidence is competent on what a person observed and cannot be rejected solely for lack of "
         "contemporaneous medical records.", ("38 C.F.R. § 3.159(a)(2)", FACTORS["contemporaneity"].authority[1]),
         "contemporaneity"),
    Item("causation_and_aggravation", "Answer both questions: whether the service-connected condition caused this "
         "condition, and whether it aggravated (permanently worsened) it.",
         "Secondary service connection can rest on causation or aggravation; an opinion on only one leaves the "
         "other unanswered.", ("38 C.F.R. § 3.310(a)", "38 C.F.R. § 3.310(b)"), theories=("secondary",)),
    Item("baseline", "If aggravation is found, state the baseline severity before the aggravation, based on medical "
         "evidence from before it began.",
         "VA will not concede aggravation without medical evidence of the baseline level of severity.",
         ("38 C.F.R. § 3.310(b)",), theories=("secondary",)),
    Item("natural_progress", "State whether the in-service increase in severity was beyond the condition's natural "
         "progress.", "A preexisting condition is aggravated by service unless the increase is due to natural progress.",
         ("38 C.F.R. § 3.306(a)",), theories=("aggravation",)),
    Item("dsm5", "Confirm the PTSD diagnosis conforms to DSM-5 and identify the criteria met.",
         "VA returns mental disorder diagnoses that do not conform to DSM-5.",
         ("38 C.F.R. § 4.125(a)", "38 C.F.R. § 3.304(f)"), theories=("ptsd",)),
    Item("stressor_link", "Link the PTSD symptoms to the specific in-service stressor.",
         "PTSD service connection requires medical evidence linking current symptoms to the in-service stressor.",
         ("38 C.F.R. § 3.304(f)",), theories=("ptsd",)),
    Item("signed", "Sign and date the letter on letterhead, with contact information.",
         "Makes the opinion's source verifiable.", (), practical=True),
)

PLACEHOLDER = re.compile(r"\[DOCTOR:[^\]]*\]")
# A restated list of the opinion questions is not an answer to them.
QUESTIONS_BLOCK = re.compile(r"^Questions this opinion answers:.*?(?:\n\s*\n|\Z)", re.S | re.M)
DRAFT_BANNER = re.compile(r"^DRAFT FOR THE CLINICIAN'S REVIEW\..*?(?:\n\s*\n|\Z)", re.S | re.M)
_HEDGE = re.compile(r"\b(may|might|possibly|perhaps|could|conceivabl\w*|cannot (?:be )?(?:ruled out|exclude\w*)|"
                    r"can(?:not|'t) rule out|speculat\w*|suggests?)\b", re.I)
_LINK = re.compile(r"\b(relat\w*|caus\w*|due to|result\w*|aggravat\w*|connect\w*|link\w*|secondary)\b", re.I)
_STANDARD = re.compile(r"\b(at least as likely as not|more likely than not|as likely as not|"
                       r"50 ?(?:percent|%) or (?:greater|more))\b", re.I)
_NEGATIVE = re.compile(r"\bless likely than not\b", re.I)
_RESPONSE = re.compile(r"\b(?:however|but|because|does not|did not|do not|nevertheless|still holds|outweigh\w*|"
                       r"less persuasive|neither|explains? the timing)\b", re.I)
# Sentences reporting someone else's opinion (e.g. a VA examiner's) rather than the author's own conclusion.
_ATTRIBUTED = re.compile(r"\b(?:examiner|VA (?:exam\w*|opinion|physician|clinician)|(?:he|she|they) (?:concluded|opined|found|stated)|"
                         r"according to|previous(?:ly)? opin\w*)\b", re.I)
_NO_BASELINE = re.compile(r"\bno\b[^.]{0,80}\bbaseline\b|\bbaseline\b[^.]{0,40}\b(?:not|unknown|unavailable)\b", re.I)

PATTERNS = {
    "credentials": r"\b(?:M\.?D\.?|D\.?O\.?|Ph\.?D\.?|Psy\.?D\.?|N\.?P\.?|PA-C|APRN|D\.?P\.?M\.?|Au\.?D\.?)(?![a-z])|"
                   r"board[- ]certified|licensed (?:physician|psychologist|clinician)",
    "records_reviewed": r"\breview(?:ed|ing)?\b.{0,80}\b(?:records?|claims file|c-?file|STRs?|charts?)\b",
    "history": r"\b(?:in[- ]service|during (?:active |military )*service|while (?:on active duty|deployed|serving)|"
               r"deploy\w*|enlist\w*|basic training|discharge\w*)\b",
    "diagnosis": r"\bdiagnos\w*\b",
    "rationale": r"\b(?:because|mechanism|pathophysiolog\w*|the reason|explains|consistent with|"
                 r"this is supported by|supports? (?:the|my) (?:conclusion|opinion))\b",
    "literature": r"\bet al\b|\bjournal\b|\bstud(?:y|ies)\b|\bliterature\b|\bguidelines?\b|\(\d{4}\)",
    "contrary_evidence": r"\bVA (?:exam\w*|opinion)\b|\bcontrary\b|\bother (?:possible )?causes?\b|\bdespite\b|"
                         r"\balthough\b|\bgap in (?:treatment|care)\b|\bintercurrent\b|\bnegative opinion\b",
    "lay_evidence": r"\b(?:veteran|patient|he|she)(?:'s)? (?:reports?|reported|describ\w*|stat\w*|account)\b|"
                    r"\blay (?:statements?|evidence)\b|\bbuddy statements?\b|\bspouse\b|\bwitness\w*\b",
    "dsm5": r"\bDSM-?5\b|\bDSM-?V\b",
    "stressor_link": r"\bstressors?\b",
    "natural_progress": r"\bnatural (?:progress|progression|course)\b",
    "baseline": r"\bbaseline\b",
    "signed": r"\b(?:sincerely|respectfully|signed|signature|/s/)\b",
}


MISSING = {
    "diagnosis": "No explicit statement of the diagnosis (for example, \"diagnosed with ... by ... on ...\").",
    "records_reviewed": "No list of the records reviewed.",
    "rationale": "No explanation of why the conclusion follows.",
    "contrary_evidence": "Does not address contrary evidence or other possible causes.",
}


def checklist(theory: str) -> list[Item]:
    if theory not in ALL:
        raise KeyError(f"No nexus checklist for {theory!r}; choose from {list(ALL)}"
                       + (" (presumptive theories usually need no nexus opinion)" if theory in PRESUMPTIVE else ""))
    return [i for i in ITEMS if theory in i.theories]


def checklist_markdown(theory: str) -> str:
    from .service_connection import THEORIES

    lines = [f"# Nexus letter checklist: {THEORIES[theory].name}", "",
             "Give this to the clinician writing the opinion. Not legal or medical advice.", "",
             "## Questions the opinion should answer", ""]
    lines += [f"{n}. {q}" for n, q in enumerate(OPINION_QUESTIONS[theory], 1)]
    lines += ["", "## What the letter should include", ""]
    for item in checklist(theory):
        source = f" ({'; '.join(item.authority)})" if item.authority else ""
        lines.append(f"- [ ] **{item.ask}**  ")
        lines.append(f"  Why: {item.why}{source}")
    return "\n".join(lines) + "\n"


@dataclass
class Finding:
    item: Item
    status: str  # "ok", "weak", "missing"
    detail: str = ""


@dataclass
class Review:
    theory: str
    findings: list[Finding]
    favorable: bool | None
    suggested_ratings: dict[str, str] = field(default_factory=dict)
    placeholders: list[str] = field(default_factory=list)

    @property
    def problems(self) -> list[Finding]:
        return [f for f in self.findings if f.status != "ok"]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def review(text: str, theory: str) -> Review:
    """Scan a draft letter for each checklist item. Flags are prompts for a person to confirm, not conclusions.

    Text inside [DOCTOR: ...] placeholders is ignored, so an item only counts once the clinician has written it."""
    placeholders = PLACEHOLDER.findall(text)
    text = DRAFT_BANNER.sub("", QUESTIONS_BLOCK.sub("", PLACEHOLDER.sub(" ", text)))
    findings = []
    sentences = _sentences(text)
    own = [s for s in sentences if not _ATTRIBUTED.search(s)]
    hedged = [s for s in own if _HEDGE.search(s) and _LINK.search(s) and not _STANDARD.search(s)]
    own_negative = any(_NEGATIVE.search(s) for s in own)
    own_positive = any(_STANDARD.search(s) for s in own)
    for item in checklist(theory):
        pattern = PATTERNS.get(item.key)
        found = bool(pattern and re.search(pattern, text, re.I if item.key != "credentials" else 0))
        status, detail = ("ok", "") if found else ("missing", MISSING.get(item.key, "Not found in the letter."))
        if item.key == "history" and found and not re.search(r"\b(?:19|20)\d{2}\b", text):
            status, detail = "weak", "Service history is mentioned but no dates appear."
        if item.key == "standard":
            if own_negative:
                status, detail = "weak", "The letter's own conclusion is \"less likely than not\", an unfavorable opinion."
            elif own_positive:
                status, detail = "ok", ""
            else:
                status, detail = "missing", "No \"at least as likely as not\" (or stronger) conclusion found."
        if item.key == "no_speculation":
            status, detail = ("weak", "Hedged link: " + " | ".join(s[:160] for s in hedged[:3])) if hedged else ("ok", "")
        if item.key == "rationale" and found and len(text.split()) < 150:
            status, detail = "weak", "The letter is short; check that it explains the reasoning, not just the conclusion."
        if item.key == "causation_and_aggravation":
            caused = re.search(r"\b(?:caus\w*|proximately due|result of)\b", text, re.I)
            aggravated = re.search(r"\b(?:aggravat\w*|permanently worsen\w*)\b", text, re.I)
            if caused and aggravated:
                status, detail = "ok", ""
            else:
                status = "missing" if not (caused or aggravated) else "weak"
                detail = "Addresses " + ("causation only." if caused else "aggravation only." if aggravated else "neither.")
        if item.key == "baseline":
            if not re.search(r"\baggravat\w*", text, re.I):
                status, detail = "ok", "Not needed unless aggravation is found."
            elif _NO_BASELINE.search(text):
                status, detail = "weak", ("The letter says no baseline evidence exists; VA will not concede aggravation "
                                          "without it (§ 3.310(b)), so the claim rests on causation.")
        if item.key == "contrary_evidence" and found and not _RESPONSE.search(text):
            status, detail = "weak", "Mentions contrary evidence but does not explain why the conclusion still holds."
        if item.key == "literature" and not found:
            status, detail = "weak", "Optional, but no literature or guidelines are cited."
        findings.append(Finding(item, status, detail))
    favorable = False if own_negative else True if own_positive else None
    return Review(theory, findings, favorable, _suggest_ratings(findings), placeholders)


def _suggest_ratings(findings: list[Finding]) -> dict[str, str]:
    """Starting values for the evidence rubric (vaclaims.evidence) from the review; confirm before relying on them."""
    by_factor: dict[str, list[str]] = {}
    for f in findings:
        if f.item.factor and f.item.key != "literature":
            by_factor.setdefault(f.item.factor, []).append(f.status)
    level = {"ok": "strong", "weak": "adequate", "missing": "weak"}
    order = ["weak", "adequate", "strong"]
    return {factor: min((level[s] for s in statuses), key=order.index) for factor, statuses in by_factor.items()}
