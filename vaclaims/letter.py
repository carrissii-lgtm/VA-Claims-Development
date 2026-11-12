"""Draft a nexus letter from the veteran's information, for the clinician to edit and sign only if they agree.

The draft never supplies medical judgment, findings, or literature: anything only the clinician can provide is left
as a [DOCTOR: ...] placeholder, which vaclaims.nexus.review ignores until it is filled in.
"""

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .nexus import ALL, OPINION_QUESTIONS, PLACEHOLDER, checklist, review

BANNER = (
    "DRAFT FOR THE CLINICIAN'S REVIEW. Prepared from information the veteran provided. It is a starting point, not an "
    "opinion: edit, rewrite, or delete anything you do not agree with, complete every [DOCTOR: ...] item, and sign only "
    "if the final letter reflects your own independent medical judgment."
)
MODEL = "claude-opus-5-5"


@dataclass
class Intake:
    theory: str
    veteran_name: str
    condition: str
    diagnosis: str = ""
    service: str = ""
    in_service_event: str = ""
    service_connected_condition: str = ""
    stressor: str = ""
    preexisting_condition: str = ""
    symptom_onset: str = ""
    course: str = ""
    records: list[str] = field(default_factory=list)
    lay_statements: list[str] = field(default_factory=list)
    contrary_evidence: list[str] = field(default_factory=list)
    other_possible_causes: list[str] = field(default_factory=list)

    def __post_init__(self):
        if self.theory not in ALL:
            raise ValueError(f"theory must be one of {list(ALL)}")
        needed = {"direct": "in_service_event", "secondary": "service_connected_condition", "ptsd": "stressor",
                  "aggravation": "preexisting_condition"}.get(self.theory)
        if needed and not getattr(self, needed):
            raise ValueError(f"A {self.theory} letter needs '{needed}'")

    @classmethod
    def from_json(cls, path: str | Path) -> "Intake":
        return cls(**json.loads(Path(path).read_text(encoding="utf-8")))


def _or(value: str, placeholder: str) -> str:
    return value.strip() if value and value.strip() else f"[DOCTOR: {placeholder}]"


def _questions(intake: Intake) -> list[str]:
    fill = {
        "[CONDITION]": intake.condition,
        "[SERVICE-CONNECTED CONDITION]": intake.service_connected_condition,
        "[IN-SERVICE INJURY, DISEASE, OR EVENT, WITH DATES]": intake.in_service_event,
        "[STRESSOR, WITH DATES AND PLACE]": intake.stressor,
    }
    out = []
    for q in OPINION_QUESTIONS[intake.theory]:
        for key, value in fill.items():
            q = q.replace(key, value or key)
        out.append(q)
    return out


def _proposed_opinion(intake: Intake) -> list[str]:
    standard = "at least as likely as not (50 percent or greater probability)"
    keep = "[DOCTOR: keep this conclusion only if you agree; otherwise replace it with your own.]"
    c, t = intake.condition, intake.theory
    if t == "direct":
        return [f"It is {standard} that the veteran's {c} began during, or was caused by, {intake.in_service_event}. {keep}"]
    if t == "secondary":
        sc = intake.service_connected_condition
        return [f"It is {standard} that the veteran's {c} was caused by the service-connected {sc}. {keep}",
                f"It is also {standard} that the veteran's {c} has been aggravated, meaning permanently worsened beyond "
                f"its natural progress, by the service-connected {sc}. {keep}",
                "[DOCTOR: if you find aggravation, state the baseline severity before it began, based on medical "
                "records dated before the aggravation. VA will not concede aggravation without it (38 C.F.R. § 3.310(b)).]"]
    if t == "ptsd":
        return ["[DOCTOR: state whether the veteran meets the DSM-5 criteria for PTSD and which criteria are met "
                "(38 C.F.R. § 4.125(a)).]",
                f"It is {standard} that the veteran's PTSD symptoms are related to the in-service stressor: "
                f"{intake.stressor}. {keep}"]
    if t == "aggravation":
        return [f"The veteran's preexisting {intake.preexisting_condition} increased in severity during service, and "
                f"it is {standard} that the increase was beyond the natural progress of the condition. {keep}"]
    return ["[DOCTOR: state whether the veteran has an undiagnosed illness or a medically unexplained chronic "
            "multisymptom illness, the objective indications of chronic disability, and whether they have lasted "
            "6 months or more (38 C.F.R. § 3.317).]"]


def template_draft(intake: Intake) -> str:
    """A complete draft built only from the intake, with every clinician-only item left as a placeholder."""
    lines = [BANNER, "", f"Re: {intake.veteran_name}: {intake.condition}", "", "Questions this opinion answers:"]
    lines += [f"{n}. {q}" for n, q in enumerate(_questions(intake), 1)]
    lines += ["", "Qualifications",
              f"I am [DOCTOR: full name and credentials], [DOCTOR: specialty and board certification], with "
              f"[DOCTOR: years of experience] treating conditions such as {intake.condition}. "
              "[DOCTOR: how long you have treated the veteran, or that you are giving a records-based opinion.]",
              "", "Records reviewed",
              "I reviewed the following records:"]
    lines += [f"- {r}" for r in intake.records] or ["- [DOCTOR: list the records you reviewed, with dates]"]
    lines += ["- [DOCTOR: add or remove records to match what you actually reviewed]", "", "History"]
    history = [f"The veteran served in {intake.service}." if intake.service else "[DOCTOR: service branch and dates.]"]
    if intake.in_service_event:
        history.append(f"In service: {intake.in_service_event}.")
    if intake.service_connected_condition:
        history.append(f"The veteran is service connected for {intake.service_connected_condition}.")
    if intake.stressor:
        history.append(f"The reported in-service stressor is: {intake.stressor}.")
    if intake.preexisting_condition:
        history.append(f"Before service, the veteran had {intake.preexisting_condition}.")
    if intake.symptom_onset:
        history.append(f"Symptoms of {intake.condition} began {intake.symptom_onset}.")
    if intake.course:
        history.append(intake.course.rstrip(".") + ".")
    history.append(f"The veteran was diagnosed with {_or(intake.diagnosis, 'diagnosis, how it was established, and date')}.")
    history.append("[DOCTOR: correct anything above that does not match the records.]")
    lines.append(" ".join(history))
    if intake.lay_statements:
        lines += ["", "Statements of the veteran and others", "I considered the following accounts:"]
        lines += [f"- {s}" for s in intake.lay_statements]
    lines += ["", "Opinion"] + _proposed_opinion(intake)
    lines += ["", "Rationale",
              "[DOCTOR: explain the medical reasoning that connects this veteran's history to your conclusion: the "
              "mechanism, the timing, and why the facts above support it. This is the most important part of the letter.]",
              "[DOCTOR: cite any medical literature or guidelines you rely on, and tie them to this veteran's facts.]"]
    if intake.contrary_evidence or intake.other_possible_causes:
        lines += ["", "Evidence against the claim"]
        for item in intake.contrary_evidence:
            lines.append(f"I considered: {item}. [DOCTOR: explain why your conclusion still holds.]")
        if intake.other_possible_causes:
            lines.append(f"I considered other possible causes, including {', '.join(intake.other_possible_causes)}. "
                         "[DOCTOR: explain why they do not account for the condition as well.]")
    else:
        lines += ["", "Evidence against the claim",
                  "[DOCTOR: address any negative opinion, gaps in treatment, or other possible causes, and explain "
                  "why your conclusion still holds.]"]
    lines += ["", "Sincerely,",
              "[DOCTOR: signature, printed name, credentials, license number, contact information, and date]"]
    return "\n".join(lines) + "\n"


SYSTEM_PROMPT = """You turn a template draft of a VA nexus letter into clear, professional prose for a clinician to \
review. The clinician, not you, gives the medical opinion; your draft is a starting point they will edit and sign only \
if they agree.

Rules:
- Use only facts in the veteran's intake and the template. Do not add diagnoses, dates, test results, exam findings, \
credentials, treatment history, or anything else that is not given.
- Keep every [DOCTOR: ...] placeholder, rewording it if helpful, and add one wherever the clinician must supply \
something. Never fill one in yourself.
- Do not cite medical literature, studies, or guidelines. Leave the template's placeholder asking the clinician to \
cite what they rely on.
- You may suggest medical reasoning for the clinician to consider, but only inside a placeholder that begins \
"[DOCTOR: suggested reasoning to verify, edit, or delete:". Keep suggestions general and tied to the facts given.
- Keep the proposed conclusions in the standard VA wording ("at least as likely as not (50 percent or greater \
probability)") with the placeholder telling the clinician to keep it only if they agree. Never use hedges such as \
"may," "might," "possibly," or "could" in a conclusion.
- Keep the banner at the top word for word, and keep the section order: questions, qualifications, records reviewed, \
history, statements, opinion, rationale, evidence against the claim, signature.
- Write in the first person as the clinician, in plain clinical language. Return only the letter text."""


class DraftRefused(RuntimeError):
    pass


def ai_draft(intake: Intake, client=None, model: str = MODEL) -> str:
    """Polish the template draft with Claude. Requires the `anthropic` package and Anthropic credentials.
    Identifiers and the veteran's name are redacted locally before sending (`vaclaims.cloud_gate`) and restored in
    the reply; nothing is sent if any identifier remains."""
    from . import cloud_gate

    if client is None:
        import anthropic

        client = anthropic.Anthropic()
    template = template_draft(intake)
    items = "\n".join(f"- {i.ask}" for i in checklist(intake.theory))
    response, key = cloud_gate.send(
        client,
        model=model,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "high"},
        system=SYSTEM_PROMPT,
        user=(f"Veteran intake (JSON):\n{json.dumps(asdict(intake), indent=1)}\n\n"
              f"What the finished letter must contain:\n{items}\n\n"
              f"Template draft to rewrite:\n{template}"),
        names=[intake.veteran_name],
    )
    if response.stop_reason == "refusal":
        raise DraftRefused("The model declined to draft this letter; use the template draft instead.")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("The draft was cut off; use the template draft or try again.")
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    return _enforce_rules(cloud_gate.restore(text, key)) + "\n"


def _enforce_rules(text: str) -> str:
    """Guarantee the banner and flag any literature citation written outside a placeholder for removal."""
    if BANNER not in text:
        text = BANNER + "\n\n" + text
    outside = PLACEHOLDER.sub(" ", text)
    if re.search(r"\bet al\b|\(\d{4}\)|\bjournal\b", outside, re.I):
        text += ("\n\n[DOCTOR: this draft appears to cite literature that you did not supply. Verify or delete every "
                 "citation before signing.]")
    return text


@dataclass
class Draft:
    text: str
    done: list[str]
    not_yet_met: list[str]
    doctor_todo: list[str]


def draft(intake: Intake, use_ai: bool = False, client=None) -> Draft:
    """The draft plus what it already covers, which checklist items still fail, and the clinician's open items."""
    text = ai_draft(intake, client) if use_ai else template_draft(intake)
    result = review(text, intake.theory)
    done = [f.item.ask for f in result.findings if f.status == "ok" and "Not needed" not in f.detail]
    not_met = [f.item.ask for f in result.findings if f.status != "ok"]
    todo = [t for t in dict.fromkeys(p[len("[DOCTOR:"):-1].strip() for p in result.placeholders) if t != "..."]
    return Draft(text, done, not_met, todo)
