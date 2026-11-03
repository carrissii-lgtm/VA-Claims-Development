"""Validation rules. Each rule returns Problems naming the finding or checklist item and the source page affected.

Severity:
- "error": a defined error. The finding or item cannot be verified until it is fixed.
- "conflict": evidence disagrees. Both sides stay visible until a reviewer decides.
- "pending": the check needs a person (interpretation, or the source cannot settle it).

A rule passing means only that the rule found nothing. It does not mean the reading is correct.
"""

import re

from .model import EXCLUSIONS, TYPE_RULES, Problem
from .sources import Source, any_dates, has_date, normalize

# Words that tie a quote to a condition. A condition not listed here is checked only by a reviewer.
CONDITION_TERMS = {
    "knee": r"knee|patell|menisc|flexion|extension|genu",
    "tinnitus": r"tinnitus|ringing|buzzing|\bears?\b|audiolog",
    "hearing": r"hearing|audiolog|puretone|speech discrimination|\bears?\b",
    "hip": r"\bhip\b|femoroacetabular|trochanter",
    "back": r"\bback\b|lumbar|thoracolumbar|spine|spinal|lumbosacral",
    "neck": r"\bneck\b|cervical",
    "shoulder": r"shoulder|rotator|glenohumeral|abduction",
    "ankle": r"ankle|dorsiflexion|plantar flexion",
    "sleep apnea": r"apnea|polysomno|\bCPAP\b|\bAHI\b|sleep study",
    "ptsd": r"\bPTSD\b|posttraumatic|post-traumatic|stressor",
}
CONTEXT_CUES = {
    "after_repetitions": r"repetiti|\brepeated use testing\b|\b\d+ repetitions\b",
    "repeated_use_over_time": r"repeated use over (?:a period of )?time|over a period of time",
    "flare_estimate": r"flare",
    "pain_onset": r"pain(?:ful)? (?:from|begins|starts|starting|at|on)|onset of pain",
}
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
                "ten": 10}
CONDITIONAL = r"\bif\b|\bconsider\b|\bmay (?:need|require)\b|\brecommend|\border(?:ed)?\b|to be scheduled|\bpending\b|" \
              r"\bplanned\b|\bwould\b"
COMPLETED = r"\bshows?\b|\bshowed\b|\bdemonstrat|\bresults?\b|\bimpression\b|\bfindings?:|\breveal"
FAVORABLE_SENTENCE = re.compile(r"(?im)^\s*(?:\d+\.\s*)?((?:we found that|the evidence shows that)[^\n]*)")
DECISION_WORDS = r"\b(?:granted|denied|continued|deferred|increased|decreased|reduced|severed)\b"


def _condition_key(condition: str) -> str | None:
    c = condition.lower()
    return next((k for k in CONDITION_TERMS if k in c), None)


def _clause_with(text: str, value) -> str | None:
    """The clause (split at periods, semicolons, commas, and line breaks) that holds a number."""
    for clause in re.split(r"[.;,\n]", text):
        if re.search(rf"(?<![\d.]){re.escape(str(value))}(?![\d])", clause):
            return clause
    return None


def source_problems(sources: dict[str, Source], findings: list[dict]) -> list[Problem]:
    out = []
    for s in sources.values():
        dependents = [f["finding_id"] for f in findings if (f.get("citation") or {}).get("source_id") == s.source_id]
        if not s.available:
            out.append(Problem("source_unavailable", "error", f"Source file {s.name!r} could not be read.",
                               source_id=s.source_id))
            out += [Problem("source_unavailable", "error", f"Cites {s.name!r}, which could not be read.", fid,
                            source_id=s.source_id) for fid in dependents]
        elif s.stale:
            out.append(Problem("stale_source", "error", f"{s.name!r} changed since it was read (fingerprint differs); "
                               "every result built on it must be read again.", source_id=s.source_id))
            out += [Problem("stale_source", "error", f"Built on an earlier version of {s.name!r}.", fid,
                            source_id=s.source_id) for fid in dependents]
    return out


def citation_problems(f: dict, sources: dict[str, Source]) -> tuple[list[Problem], bool]:
    """Returns the problems and whether the quote was found where cited (support checks run only then)."""
    fid, c = f.get("finding_id"), f.get("citation") or {}
    sid, page, quote = c.get("source_id"), c.get("page"), (c.get("quote") or "").strip()
    if not sid or not page or not quote:
        return [Problem("citation_missing", "error", "The finding needs a citation: source_id, page, and quote.",
                        fid, source_id=sid)], False
    s = sources.get(sid)
    if s is None:
        return [Problem("citation_source_unknown", "error", f"Cites unknown source {sid!r}.", fid, source_id=sid)], False
    if not s.available or s.stale:
        return [], False  # reported by source_problems
    if s.page_text(page) is None:
        return [Problem("citation_page_invalid", "error", f"{s.name!r} has {len(s.pages)} page(s); page {page} cited.",
                        fid, source_id=sid, page=page)], False
    if page not in s.pages_with(quote):
        elsewhere = s.pages_with(quote)
        if elsewhere:
            return [Problem("quotation_wrong_page", "error", f"Quote is on page {elsewhere[0]}, not page {page}.", fid,
                            source_id=sid, page=page)], False
        return [Problem("quotation_not_in_source", "error", "Quote does not appear in the source (invented or altered "
                        "quotation).", fid, source_id=sid, page=page)], False
    if c.get("line_start") is not None:
        lines = s.lines(page, c.get("line_start"), c.get("line_end"))
        if lines is None or normalize(quote) not in normalize(lines):
            return [Problem("quotation_outside_lines", "error", "Quote is not within the cited lines.", fid,
                            source_id=sid, page=page)], False
    return [], True


def support_problems(f: dict, s: Source) -> list[Problem]:
    """Does the cited passage support this specific finding? Exact quotation alone does not prove that."""
    fid, c = f["finding_id"], f["citation"]
    quote, page = c["quote"], c["page"]
    page_text = s.page_text(page) or ""
    q = normalize(quote)
    loc = {"finding_id": fid, "source_id": s.source_id, "page": page}
    out = []

    key = _condition_key(f.get("condition", ""))
    if key is None:
        out.append(Problem("condition_support_unchecked", "pending", f"No term list for {f.get('condition')!r}; a "
                           "reviewer must confirm the passage is about this condition.", **loc))
    elif not re.search(CONDITION_TERMS[key], quote, re.I):
        others = [k for k, terms in CONDITION_TERMS.items() if k != key and re.search(terms, quote, re.I)]
        if others:
            out.append(Problem("condition_mismatch", "error", f"Assigned to {f['condition']!r}, but the passage is about "
                               f"{', '.join(others)}.", **loc))
        elif not re.search(CONDITION_TERMS[key], page_text, re.I):
            out.append(Problem("condition_mismatch", "error", f"Nothing on the cited page is about {f['condition']!r}.",
                               **loc))

    side = f.get("side")
    if side in ("left", "right"):
        opposite = "right" if side == "left" else "left"
        if re.search(rf"\b{opposite}\b|\b{opposite[0].upper()}\b(?= knee| hip| ankle| shoulder)", quote) and \
                not re.search(rf"\b{side}\b", quote, re.I):
            out.append(Problem("side_mismatch", "error", f"Recorded as {side}, but the passage says {opposite}.", **loc))

    m = f.get("measure") or {}
    if f.get("type") == "measurement" and m.get("value") is not None:
        clause = _clause_with(quote, m["value"])
        if clause is None:
            out.append(Problem("value_not_in_quote", "error", f"The value {m['value']} does not appear in the quote.",
                               **loc))
        else:
            units = str(m.get("units", "")).lower()
            if units.startswith("degree") and not re.search(r"degree|°", quote, re.I):
                out.append(Problem("units_not_in_quote", "pending", "The quote does not state the units.", **loc))
            context = m.get("context")
            cues = {k: bool(re.search(v, clause, re.I)) for k, v in CONTEXT_CUES.items()}
            if context == "initial" and any(cues.values()):
                found = ", ".join(k for k, v in cues.items() if v)
                out.append(Problem("testing_context_mismatch", "error", f"Recorded as initial motion, but the passage "
                                   f"gives this value as {found}.", **loc))
            elif context in CONTEXT_CUES and not cues[context]:
                out.append(Problem("testing_context_mismatch", "error", f"Recorded as {context}, but the passage does "
                                   "not say this value was measured that way.", **loc))
            if context == "after_repetitions":
                counts = [int(n) for n in re.findall(r"\b(\d+) repetitions\b", quote)] + \
                         [NUMBER_WORDS[w.lower()] for w in re.findall(r"\b(%s) repetitions\b" % "|".join(NUMBER_WORDS),
                                                                      quote, re.I)]
                if m.get("repetitions") in (None, ""):
                    out.append(Problem("repetition_count_missing", "error", "A measurement after repetitions needs the "
                                       "number of repetitions observed.", **loc))
                elif counts and m["repetitions"] not in counts:
                    out.append(Problem("repetition_count_mismatch", "error", f"Recorded {m['repetitions']} "
                                       f"repetitions; the passage says {counts[0]}.", **loc))

    if f.get("encounter_date"):
        if not has_date(page_text, f["encounter_date"]):
            if any_dates(page_text):
                out.append(Problem("date_not_supported", "error", f"{f['encounter_date']} does not appear on the cited "
                                   f"page; it shows {', '.join(sorted(set(any_dates(page_text)))[:3])}.", **loc))
            else:
                out.append(Problem("date_unverifiable", "pending", "The cited page shows no date; a reviewer must "
                                   "confirm the encounter date.", **loc))

    if f.get("type") in ("imaging", "procedure"):
        status = f.get("action_status")
        if not status:
            out.append(Problem("action_status_missing", "error", "Imaging or a procedure needs action_status "
                               "(completed, ordered, recommended, conditional).", **loc))
        elif status == "completed" and re.search(CONDITIONAL, quote, re.I) and not re.search(COMPLETED, quote, re.I):
            out.append(Problem("conditional_treated_as_completed", "error", "Recorded as completed, but the passage "
                               "only plans, orders, or conditions it.", **loc))

    if f.get("type") == "decision" and not re.search(DECISION_WORDS, quote, re.I):
        out.append(Problem("decision_not_in_quote", "error", "The passage does not state a decision.", **loc))
    if f.get("type") == "favorable_finding" and not FAVORABLE_SENTENCE.search(quote):
        out.append(Problem("favorable_finding_unclear", "pending", "The passage is not worded as a favorable finding; a "
                           "reviewer must confirm.", **loc))
    if f.get("type") in ("adverse_opinion", "favorable_opinion"):
        adverse = bool(re.search(r"less likely than not|not (?:at least as )?likely|unlikely", q))
        if adverse != (f["type"] == "adverse_opinion"):
            out.append(Problem("opinion_direction_mismatch", "error", f"Recorded as {f['type'].replace('_', ' ')}, but "
                               "the passage reads the other way.", **loc))
    return out


def attribution_problems(f: dict, s: Source | None) -> list[Problem]:
    rule = TYPE_RULES.get(f.get("type"))
    if not rule or s is None:
        return []
    kinds, authors = rule
    out = []
    if s.kind not in kinds:
        out.append(Problem("attribution_mismatch", "error", f"A {f['type'].replace('_', ' ')} cannot come from a "
                           f"{s.kind.replace('_', ' ')}.", f["finding_id"], source_id=s.source_id))
    if f.get("attribution") not in authors:
        out.append(Problem("attribution_mismatch", "error", f"A {f['type'].replace('_', ' ')} is attributed to "
                           f"{f.get('attribution')!r}; expected one of {sorted(authors)}.", f["finding_id"],
                           source_id=s.source_id))
    return out


def omitted_favorable_findings(sources: dict[str, Source], findings: list[dict]) -> list[Problem]:
    out = []
    for s in sources.values():
        if s.kind != "decision_letter" or not s.available or s.stale:
            continue
        recorded = [normalize((f.get("citation") or {}).get("quote", "")) for f in findings
                    if f.get("type") == "favorable_finding" and (f.get("citation") or {}).get("source_id") == s.source_id]
        for n, page in enumerate(s.pages, 1):
            for sentence in FAVORABLE_SENTENCE.findall(page):
                sn = normalize(sentence)
                if not any(r and (r in sn or sn in r) for r in recorded):
                    out.append(Problem("favorable_finding_omitted", "error", f"The letter's favorable finding is not "
                                       f"in the findings: {sentence.strip()!r}.", source_id=s.source_id, page=n))
    return out


def conflict_problems(findings: list[dict], with_errors: set[str] = frozenset()) -> list[Problem]:
    """Measurements of the same thing at the same visit that disagree. Findings that already have errors are left
    out, so a misread value cannot hold a correct one back."""
    out, groups = [], {}
    for f in findings:
        if f.get("finding_id") in with_errors:
            continue
        m = f.get("measure") or {}
        if f.get("type") != "measurement" or m.get("value") is None:
            continue
        key = (f.get("condition", "").lower(), f.get("side"), str(m.get("name", "")).lower(), m.get("context"),
               f.get("encounter_date"))
        groups.setdefault(key, []).append(f)
    for key, group in groups.items():
        values = {str(f["measure"]["value"]) for f in group}
        if len(values) > 1:
            ids = [f["finding_id"] for f in group]
            for f in group:
                out.append(Problem("conflicting_values", "conflict", f"{key[2]} ({key[3]}) on {key[4]} is recorded as "
                                   f"{', '.join(sorted(values))} in findings {', '.join(ids)}; both stay visible until "
                                   "a reviewer decides.", f["finding_id"]))
    return out


def _matches(f: dict, requires: dict) -> bool:
    m = f.get("measure") or {}
    return ((not requires.get("type") or f.get("type") == requires["type"])
            and (not requires.get("measure_name") or str(m.get("name", "")).lower() == requires["measure_name"].lower())
            and (not requires.get("context") or m.get("context") == requires["context"]))


def checklist_problems(bundle: dict, findings: dict[str, dict], failed: set[str]) -> list[Problem]:
    out = []
    items = {i.get("item_id"): i for i in bundle.get("checklist", [])}
    for iid in bundle.get("required_items", []):
        if iid not in items:
            out.append(Problem("checklist_item_missing", "error", f"Required checklist item {iid!r} has no entry; every "
                               "applicable item needs an explicit status.", item_id=iid))
    for iid, item in items.items():
        status, ids = item.get("status"), item.get("finding_ids", [])
        if status in EXCLUSIONS:
            d = item.get("decision") or {}
            if not (d.get("independent") is True and d.get("reviewer") and d.get("reviewed_at") and d.get("reason")):
                out.append(Problem("exclusion_not_reviewed", "error", f"Marked {status!r} without a recorded independent "
                                   "review (reviewer, date, reason); the item stays open.", item_id=iid))
            if not item.get("basis"):
                out.append(Problem("exclusion_basis_missing", "error", f"Marked {status!r} with no stated basis; a "
                                   "missing explanation does not remove an applicable item.", item_id=iid))
            if status == "merged" and item.get("merged_into") not in items:
                out.append(Problem("merge_target_missing", "error", "A merged item must name the item it merged into.",
                                   item_id=iid))
        elif status == "addressed":
            if not ids:
                out.append(Problem("checklist_unsupported", "error", "Marked addressed with no findings.", item_id=iid))
            for fid in ids:
                if fid not in findings:
                    out.append(Problem("checklist_unsupported", "error", f"Cites unknown finding {fid!r}.", fid, iid))
                elif fid in failed:
                    out.append(Problem("checklist_unsupported", "error", f"Rests on finding {fid!r}, which failed "
                                       "validation.", fid, iid))
                elif item.get("condition") and _condition_key(item["condition"]) != \
                        _condition_key(findings[fid].get("condition", "")):
                    out.append(Problem("checklist_condition_mismatch", "error", f"Finding {fid!r} is about "
                                       f"{findings[fid].get('condition')!r}, not {item['condition']!r}.", fid, iid))
            requires = item.get("requires")
            if requires and not any(_matches(findings[fid], requires) for fid in ids if fid in findings):
                want = ", ".join(f"{k}={v}" for k, v in requires.items())
                out.append(Problem("checklist_requirement_unmet", "error", f"Marked addressed, but no cited finding "
                                   f"has {want}.", item_id=iid))
        elif status == "conflicting" and len(ids) < 2:
            out.append(Problem("checklist_unsupported", "error", "A conflict must name the findings that disagree.",
                               item_id=iid))
        elif status in ("missing", "review_pending"):
            out.append(Problem("checklist_item_open", "pending", f"Item is {status.replace('_', ' ')}.", item_id=iid))
    return out
