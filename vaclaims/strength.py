"""Claim strength meters (docs/ARCHITECTURE.md, section 2): three headline meters over element meters for the claim's
theory and shared meters for weight and credibility, rating, effective date, review option, and file readiness.
Levels are heuristics from the evidence rubric, not a prediction of VA's decision; there is no percentage of winning.
"""

import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from .inventory import ELEMENT_SOURCES, SOURCES
from .package import build as build_package

LEVELS = ["missing", "weak", "adequate", "strong"]


@dataclass
class Meter:
    key: str
    label: str
    level: str
    detail: str
    authority: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    next_step: str = ""


@dataclass
class Strength:
    claim_type: str
    headline: dict
    meters: list[Meter]
    notes: list[str]


def _weakest(levels: list[str]) -> str:
    return min(levels, key=LEVELS.index) if levels else "missing"


def _element_level(status: str, detail: str) -> str:
    if status == "no evidence":
        return "missing"
    if status != "established":
        return "weak"
    return "adequate" if "approximate balance" in detail else "strong"


def measure(claim_path: str | Path, documents: list[str | Path], today: date | None = None) -> Strength:
    today = today or date.today()
    pkg = build_package(claim_path, documents)
    claim, assessment = pkg.claim, pkg.assessment
    meters: list[Meter] = []
    for s in assessment.elements:
        level = _element_level(s.status, s.detail)
        docs = [r.file for r in pkg.documents if s.element.key in r.elements]
        source = ELEMENT_SOURCES.get(s.element.key, ("private_records",))[0]
        nxt = "" if level == "strong" else f"{SOURCES[source][0]}: {SOURCES[source][1]}"
        meters.append(Meter(f"element:{s.element.key}", s.element.requirement, level, s.detail,
                            [f"38 C.F.R. § {s.element.citation}"], docs, nxt))
    elements = [m for m in meters if m.key.startswith("element:")]

    issues = [n for r in pkg.documents for n in r.notes if n.startswith(("Exam defects:", "Nexus review gaps:"))
              and not n.endswith(("none found by the text scan.", "none."))]
    outweighed = any("persuasively outweighs" in m.detail for m in elements)
    w_level = "weak" if outweighed else ("adequate" if issues else "strong")
    meters.append(Meter("weight", "Weight and credibility", w_level,
                        "; ".join(issues) or "No defects found in the opinions and exams reviewed.",
                        ["38 C.F.R. § 3.102", "38 C.F.R. § 3.159(a)", "38 C.F.R. § 4.2"], [],
                        "Rebut the weak or opposing evidence (`vaclaims rebuttal-session`)." if w_level != "strong" else ""))

    report = pkg.report
    if claim.diagnostic_code and report.outlook:
        tiers = ", ".join(f"{r}%" for r, _ in report.outlook)
        r_detail = f"DC {claim.diagnostic_code} tiers: {tiers}; current combined rating {report.current_combined}%."
        measures = "; ".join(report.prep.measures) if report.prep else ""
        meters.append(Meter("rating", "Rating level", "adequate" if measures else "missing", r_detail,
                            ["38 C.F.R. § 4.7", "38 C.F.R. § 4.10"], [],
                            f"Make sure the exam or records document: {measures}. Keep a symptom diary "
                            "(`vaclaims diary`)." if measures else "Add the diagnostic code to the claim file."))

    if claim.decision:
        notice = date.fromisoformat(claim.decision["notice_date"])
        try:
            anniversary = notice.replace(year=notice.year + 1)
        except ValueError:
            anniversary = notice.replace(year=notice.year + 1, day=28)
        protected = today <= anniversary
        meters.append(Meter("effective_date", "Effective date", "strong" if protected else "weak",
                            f"Original effective date protected until {anniversary:%B} {anniversary.day}, "
                            f"{anniversary.year}." if protected else "More than a year since the decision; a new "
                            "filing generally sets a later effective date.", ["38 C.F.R. § 3.2500(h)"], [],
                            "File within the year to keep the original date." if protected else
                            "Screen the decision for clear and unmistakable error (`vaclaims cue`)."))
        best = next((o for o in report.options if o.available), None)
        meters.append(Meter("review_option", "Review-option eligibility", "strong" if best else "weak",
                            f"Best fit: {best.name} ({best.form}). {best.deadline}" if best else
                            "No review option is open.", [f"38 C.F.R. § {best.citation}"] if best else [], [],
                            "" if best else "Screen for clear and unmistakable error (`vaclaims cue`)."))

    file_checks = [c for c in pkg.checks if not c.item.startswith("Evidence on")]
    failing = [c for c in file_checks if not c.passed]
    f_level = "strong" if not failing else ("adequate" if len(failing) <= len(file_checks) // 2 else "weak")
    meters.append(Meter("readiness", "File readiness", f_level,
                        f"{len(file_checks) - len(failing)} of {len(file_checks)} file checks pass.",
                        ["38 C.F.R. § 3.200(b)"], [], "; ".join(c.item for c in failing)))

    granted = _weakest([m.level for m in elements])
    if w_level == "weak" and granted != "missing":
        granted = "weak"
    worth = {m.key: m.level for m in meters if m.key in ("rating", "effective_date")}
    ready = _weakest([m.level for m in meters if m.key in ("review_option", "readiness")])
    notes = ["Levels are heuristics from the evidence rubric, not a prediction of VA's decision.",
             "The overall reading is the weakest element: one missing element defeats service connection."]
    return Strength(claim.theory, {"granted": granted, "worth": worth, "ready": ready}, meters, notes)


def markdown(s: Strength) -> str:
    worth = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in s.headline["worth"].items()) or "not measured"
    lines = [f"# Claim strength ({s.claim_type.replace('_', ' ')})", "",
             f"- **Will it be granted?** {s.headline['granted']}",
             f"- **What is it worth?** {worth}",
             f"- **Is it ready to file?** {s.headline['ready']}", "", "| Meter | Level | Detail | Next step |",
             "| --- | --- | --- | --- |"]
    for m in s.meters:
        lines.append(f"| {m.label} ({'; '.join(m.authority)}) | {m.level} | {m.detail} | {m.next_step or '-'} |")
    lines += [""] + [f"_{n}_" for n in s.notes]
    return "\n".join(lines) + "\n"


def to_json(s: Strength) -> str:
    return json.dumps(asdict(s), indent=1, ensure_ascii=False) + "\n"


# Increased-rating and TDIU claims (docs/ARCHITECTURE.md, section 2). These take a claim file that lists the evidence
# by hand, since their proof is about severity and work rather than the service-connection elements intake detects.
# Evidence item: {"description": "...", "kind": "medical" | "medical_opinion" | "vocational" | "lay" |
#                 "employer_statement", "date": "YYYY-MM-DD", "shows": [...], "rating_shown": 50}
MEDICAL_KINDS = {"medical", "medical_opinion", "vocational"}
LAY_KINDS = {"lay", "employer_statement"}


def _showing(evidence: list[dict], what: str) -> list[dict]:
    return [e for e in evidence if what in e.get("shows", [])]


def _source_level(items: list[dict]) -> str:
    if any(e.get("kind") in MEDICAL_KINDS for e in items):
        return "strong"
    return "adequate" if items else "missing"


def _names(items: list[dict]) -> list[str]:
    return [e.get("description", "(no description)") for e in items]


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def measure_increase(data: dict, today: date | None = None) -> Strength:
    today = today or date.today()
    evidence = data.get("evidence", [])
    current = data.get("current_rating", 0)
    last = _date(data.get("last_decision_date"))
    meters: list[Meter] = []

    worse = [e for e in _showing(evidence, "worsening") if not last or not e.get("date") or _date(e["date"]) > last]
    level = _source_level(worse)
    meters.append(Meter("element:worsening", "The condition is worse than when it was last rated", level,
                        f"{len(worse)} item(s) dated after the last decision show worsening." if worse else
                        "Nothing dated after the last decision shows worsening.",
                        ["38 C.F.R. § 4.2", "38 C.F.R. § 3.159(a)(2)"], _names(worse),
                        "" if level == "strong" else "Treatment records describing the change; lay statements are "
                        "competent for symptoms a person can observe (§ 3.159(a)(2)), and medical records make them "
                        "stronger."))

    higher = [e for e in _showing(evidence, "criteria") if e.get("rating_shown", 0) > current]
    target = max((e["rating_shown"] for e in higher), default=None)
    tiers = []
    if data.get("diagnostic_code"):
        from .schedule import load
        dc = load().get(str(data["diagnostic_code"]))
        if dc:
            tiers = sorted({(max(c.ratings.values()), c.text) for c in dc.criteria if c.ratings
                            and max(c.ratings.values()) > current})
    level = _source_level(higher)
    tier_text = "; ".join(f"{r}%: {t}" for r, t in tiers[:3])
    meters.append(Meter("element:criteria", "The evidence matches a higher rating's criteria", level,
                        (f"Evidence points to {target}%." if target else "No evidence yet matches a higher tier.")
                        + (f" Higher tiers for DC {data['diagnostic_code']}: {tier_text}." if tier_text else ""),
                        ["38 C.F.R. § 4.7"], _names(higher),
                        "" if level == "strong" else "Ask the treating clinician to record findings in the terms of "
                        "the next tier; where the picture falls between two tiers, the higher one applies if it more "
                        "nearly approximates the criteria (§ 4.7)."))

    function = _showing(evidence, "function")
    level = _source_level(function)
    meters.append(Meter("element:function", "Effect on work and daily life is documented", level,
                        f"{len(function)} item(s) describe functional effects." if function else
                        "Nothing describes the effect on work or daily life.", ["38 C.F.R. § 4.10"], _names(function),
                        "" if level == "strong" else "Records or statements on missed work, limits, and help needed; "
                        "keep a symptom diary (`vaclaims diary`)."))

    claim_date = _date(data.get("claim_date")) or today
    dated = sorted(_date(e["date"]) for e in worse if e.get("date"))
    try:
        window = claim_date.replace(year=claim_date.year - 1)
    except ValueError:
        window = claim_date.replace(year=claim_date.year - 1, day=28)
    if not dated:
        e_level, e_detail = "weak", "No dated evidence shows when the increase happened."
    elif dated[0] >= window:
        e_level, e_detail = "strong", (f"Worsening first shown {dated[0].isoformat()}, within a year before the claim "
                                       f"date ({claim_date.isoformat()}); the effective date can reach back to it.")
    else:
        e_level, e_detail = "adequate", (f"Worsening first shown {dated[0].isoformat()}, more than a year before the "
                                         f"claim date ({claim_date.isoformat()}); the reach-back is limited to one "
                                         "year, so file (or file an intent to file) as soon as possible.")
    meters.append(Meter("effective_date", "Effective date", e_level, e_detail, ["38 C.F.R. § 3.400(o)(2)"], [],
                        "" if e_level == "strong" else "Find the earliest record showing the increase, and file now."))

    missing = [label for key, label in (("diagnostic_code", "diagnostic code"), ("current_rating", "current rating"),
                                        ("last_decision_date", "date of the last decision")) if key not in data]
    undated = [e.get("description", "?") for e in evidence if not e.get("date")]
    problems = missing + [f"undated evidence: {', '.join(undated)}"] * bool(undated)
    meters.append(Meter("readiness", "File readiness", "strong" if not problems else "adequate" if len(problems) == 1
                        else "weak", "; ".join(problems) or "Claim details and evidence dates are complete.",
                        ["38 C.F.R. § 3.400(o)(2)"], [], "; ".join(f"Add the {p}" for p in missing)))

    elements = [m for m in meters if m.key.startswith("element:")]
    granted = _weakest([m.level for m in elements if m.key != "element:function"])
    worth = {"target_rating": f"{target}%" if target else "not shown", "effective_date": e_level}
    notes = ["Levels are heuristics from the evidence rubric, not a prediction of VA's decision.",
             "The function meter does not set the reading on its own, but it supports the rating level (§ 4.10)."]
    return Strength("increased_rating", {"granted": granted, "worth": worth, "ready": meters[-1].level}, meters, notes)


def measure_tdiu(data: dict, today: date | None = None) -> Strength:
    from .ratings import Disability
    from .special_ratings import Facts, screen

    evidence = data.get("evidence", [])
    disabilities = [Disability(d["rating"], d.get("name", "")) for d in data.get("disabilities", [])]
    lead = next((lead for lead in screen(Facts(disabilities, unable_to_work=True,
                                                one_common_cause=data.get("one_common_cause", False)))
                 if lead.name.startswith("TDIU")), None)
    met = bool(lead) and lead.citation == "4.16(a)"
    meters = [Meter("element:percentage", "Ratings meet the § 4.16(a) percentages", "strong" if met else "weak",
                    lead.reason if lead else "Already rated 100%; TDIU does not apply.",
                    [f"38 C.F.R. § {lead.citation}" if lead else "38 C.F.R. § 4.16(a)"], [],
                    "" if met else "Ask for referral for extraschedular consideration (§ 4.16(b)); disabilities from "
                    "one cause or one body system count as one (§ 4.16(a)), so set one_common_cause if that applies.")]

    unemployable = _showing(evidence, "unemployability")
    level = _source_level(unemployable)
    meters.append(Meter("element:unemployability", "Unable to secure or follow substantially gainful work", level,
                        f"{len(unemployable)} item(s) address the ability to work." if unemployable else
                        "Nothing addresses the ability to work.", ["38 C.F.R. § 4.16(a)", "38 C.F.R. § 3.340(a)(1)"],
                        _names(unemployable),
                        "" if level == "strong" else "A medical or vocational opinion describing what work the "
                        "veteran can and cannot do, given education and experience. Marginal employment (income at "
                        "or below the Census poverty threshold for one person, or a protected setting such as a "
                        "family business) is not substantially gainful (§ 4.16(a)); the threshold amount is not in "
                        "this data."))

    cause = _showing(evidence, "service_connected_cause")
    level = _source_level(cause) if cause else ("weak" if unemployable else "missing")
    meters.append(Meter("element:service_connected_cause", "Caused by service-connected disabilities, not age or "
                        "other conditions", level,
                        f"{len(cause)} item(s) tie the inability to work to service-connected disabilities." if cause
                        else "No evidence separates the service-connected disabilities from age or other conditions.",
                        ["38 C.F.R. § 4.19"], _names(cause),
                        "" if level == "strong" else "The opinion should address the service-connected disabilities "
                        "alone; age and nonservice-connected conditions may not be the basis (§ 4.19)."))

    history = _showing(evidence, "employment_history")
    level = "strong" if any(e.get("kind") == "employer_statement" for e in history) else ("adequate" if history
                                                                                          else "missing")
    meters.append(Meter("element:employment_history", "Nature of the work and reason it ended", level,
                        f"{len(history)} item(s) describe the work history." if history else
                        "Nothing describes the last job or why it ended.", ["38 C.F.R. § 4.16(a)"], _names(history),
                        "" if level == "strong" else "Employer statements on the last jobs and why they ended "
                        "(VA requests these on its employment-information form; confirm the form on va.gov)."))

    forms = data.get("forms", {})
    f_level = "strong" if forms.get("21-8940") else "weak"
    meters.append(Meter("readiness", "File readiness", f_level,
                        "VA Form 21-8940 (application for increased compensation based on unemployability) is "
                        + ("complete." if forms.get("21-8940") else "not complete."), ["38 C.F.R. § 4.16(a)"], [],
                        "" if f_level == "strong" else "Complete VA Form 21-8940 (confirm the current version on "
                        "va.gov)."))

    elements = [m for m in meters if m.key.startswith("element:")]
    granted = _weakest([m.level for m in elements if m.key != "element:percentage"])
    if not met and granted != "missing":
        granted = "weak"
    notes = ["Levels are heuristics from the evidence rubric, not a prediction of VA's decision.",
             "Below the § 4.16(a) percentages, TDIU needs extraschedular referral, so the reading is capped at weak."]
    return Strength("tdiu", {"granted": granted, "worth": {"total_rating": "100% (TDIU)" if lead else "n/a"},
                             "ready": f_level}, meters, notes)


def measure_file(path: str | Path, documents: list[str | Path], today: date | None = None) -> Strength:
    """Dispatch on the claim file's claim_type: increased_rating, tdiu, or a service-connection claim."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    kind = data.get("claim_type")
    if kind == "increased_rating":
        return measure_increase(data, today)
    if kind == "tdiu":
        return measure_tdiu(data, today)
    return measure(path, documents, today)
