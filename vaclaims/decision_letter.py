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
