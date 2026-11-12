"""Read a VA decision letter: issues decided, favorable findings (binding under 38 C.F.R. § 3.104(c)), and reasons
for denial, translated into problems for the review-option chooser. Pattern matching only; confirm by reading.
"""

import re
from dataclasses import dataclass, field

# Phrases in the reasons for denial, mapped to review_options.PROBLEMS.
REASON_PATTERNS = {
    "missing_evidence": r"no (?:evidence|record|link|nexus)|not (?:shown|established|diagnosed)|does not show|"
                        r"evidence (?:does not|fails to)|no current (?:diagnosis|disability)",
    "weak_medical_opinion": r"(?:private|your) (?:medical )?opinion.{0,80}(?:not|no) (?:rationale|probative|persuasive)|"
                            r"speculat\w*",
    "inadequate_exam": r"(?:exam\w*|examiner).{0,80}(?:did not|failed to|inadequate|insufficient)",
    "duty_to_assist": r"(?:records|exam\w*).{0,60}(?:not|were not|was not) (?:obtained|requested|provided|scheduled)|"
                      r"failed to report",
    "credibility": r"not credible|lacks credibility|inconsistent statements",
}


@dataclass
class Issue:
    text: str
    outcome: str  # "granted", "denied", "continued", "deferred"
    percent: int | None = None


@dataclass
class LetterReading:
    decision_date: str | None
    issues: list[Issue]
    favorable_findings: list[str]
    reasons: list[str]
    problems: list[str] = field(default_factory=list)


_DATE = re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) "
                   r"\d{1,2}, (?:19|20)\d{2}\b")
_ISSUE = re.compile(r"^\s*(?:\d+\.\s*)?(?P<text>[^\n]*?(?:service connection|evaluation|rating|entitlement)[^\n]*?)"
                    r"\s+(?:is|was|are|remains?)\s+(?P<outcome>granted|denied|continued|deferred|increased)"
                    r"(?:[^\n]*?(?P<pct>\d{1,3}) percent)?", re.I | re.M)
_FAVORABLE = re.compile(r"^.*(?:favorable finding|we found that|the evidence shows that)[^\n]*$", re.I | re.M)
_REASON = re.compile(r"^.*(?:because|reason for (?:the )?decision|is denied because|was denied because)[^\n]*$",
                     re.I | re.M)


def read(text: str) -> LetterReading:
    dates = _DATE.findall(text)
    issues, seen = [], set()
    for m in _ISSUE.finditer(text):
        if "because" in m.group(0).lower():
            continue
        name = m.group("text").strip(" .:-,")
        # A reason that begins "Tinnitus: Service connection ..." (its "because" wrapped to the next line) is not a
        # second issue.
        name = re.sub(r"^[A-Za-z ]{1,40}:\s+(?=.*(?:service connection|evaluation|rating|entitlement))", "", name, flags=re.I)
        pct = m.group("pct") or (re.search(r"(\d{1,3}) percent", name) or [None, None])[1]
        outcome = m.group("outcome").lower()
        if (name, outcome) not in seen:
            seen.add((name, outcome))
            issues.append(Issue(name, "granted" if outcome == "increased" else outcome, int(pct) if pct else None))
    favorable = [line.strip() for line in _FAVORABLE.findall(text) if not line.strip().lower().startswith("favorable finding")]
    reasons = [line.strip() for line in _REASON.findall(text)]
    section = re.split(r"(?im)^\s*reasons? for (?:the )?decision\s*$", text)
    scope = section[1] if len(section) > 1 else " ".join(reasons) or text
    problems = [key for key, pattern in REASON_PATTERNS.items() if re.search(pattern, scope, re.I)]
    return LetterReading(dates[0] if dates else None, issues, favorable, reasons, problems)


AI_SYSTEM = """You read a VA disability decision letter and report, as JSON only, what it says. Quote the letter; do \
not infer, add, or correct anything. Return exactly this shape:
{"decision_date": "Month D, YYYY" or null,
 "issues": [{"text": "...", "outcome": "granted" | "denied" | "continued" | "deferred", "percent": integer or null}],
 "favorable_findings": ["exact sentence", ...],
 "reasons": ["exact sentence giving a reason for a denial", ...],
 "problems": [any of "missing_evidence", "weak_medical_opinion", "inadequate_exam", "duty_to_assist", "credibility"]}
Use "problems" only for reasons the letter states; leave it empty if none apply."""


def ai_read(text: str, client=None, model: str = "claude-opus-5-5",
            names: list[str] | tuple[str, ...] = ()) -> LetterReading:
    """Read a letter with Claude, for wording the pattern matcher misses. Needs the anthropic package and credentials.
    The result is checked: dates, findings, and reasons must appear in the letter, and problems must be known keys.
    Identifiers are redacted locally before sending (`vaclaims.cloud_gate`) and restored in the reply; pass `names`
    (the veteran, family, clinicians) to redact names the patterns cannot recognize on their own."""
    import json

    from . import cloud_gate

    if client is None:
        import anthropic

        client = anthropic.Anthropic()
    response, key = cloud_gate.send(
        client, model=model, max_tokens=8000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        output_config={"effort": "medium"}, system=AI_SYSTEM, user=f"Decision letter:\n\n{text}", names=names,
    )
    if response.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"The AI reader stopped ({response.stop_reason}); use the pattern reader instead.")
    raw = "".join(b.text for b in response.content if b.type == "text").strip()
    return verify_reading(text, cloud_gate.restore(json.loads(raw[raw.find("{"): raw.rfind("}") + 1]), key))


def verify_reading(text: str, data: dict) -> LetterReading:
    """Check any AI's reading of a letter (Claude, ChatGPT, or other) against the letter itself: dates, findings,
    and reasons are kept only if they appear in the letter, and problems only if they are known categories."""
    flat = " ".join(text.split())
    in_letter = lambda s: isinstance(s, str) and " ".join(s.split()) in flat
    date = data.get("decision_date") if in_letter(data.get("decision_date")) else None
    issues = [Issue(i["text"], i["outcome"], i.get("percent")) for i in data.get("issues", [])
              if i.get("outcome") in ("granted", "denied", "continued", "deferred") and isinstance(i.get("text"), str)]
    favorable = [f for f in data.get("favorable_findings", []) if in_letter(f)]
    reasons = [r for r in data.get("reasons", []) if in_letter(r)]
    problems = [p for p in data.get("problems", []) if p in REASON_PATTERNS]
    return LetterReading(date, issues, favorable, reasons, problems)
