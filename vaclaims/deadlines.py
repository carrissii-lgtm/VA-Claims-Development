"""Deadlines and effective dates for a claim, in one dated list (38 C.F.R. §§ 3.155, 3.400, 3.2500-3.2601,
20.202-20.203). Estimates for planning; VA sets the actual effective date.
"""

from dataclasses import dataclass
from datetime import date, timedelta


def add_years(d: date, years: int = 1) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return d.replace(year=d.year + years, day=28)


@dataclass
class Deadline:
    due: date
    what: str
    citation: str
    passed: bool = False


@dataclass
class EffectiveDate:
    estimate: date | None
    reason: str
    citation: str


def effective_date(claim_received: date, separation: date | None = None, intent_to_file: date | None = None,
                   entitlement_arose: date | None = None, increase: bool = False) -> EffectiveDate:
    """Estimated effective date for compensation. An Intent to File followed by a complete claim within a year counts
    as the claim date (§ 3.155(d)(1)(ii))."""
    filed = claim_received
    note = ""
    if intent_to_file and intent_to_file <= claim_received <= add_years(intent_to_file):
        filed, note = intent_to_file, " The Intent to File date counts as the date of claim (§ 3.155(d)(1)(ii))."
    if increase:
        if entitlement_arose and add_years(entitlement_arose) >= filed:
            return EffectiveDate(entitlement_arose, "The date the increase is factually ascertainable, because the "
                                 "claim came within a year of it." + note, "3.400(o)(2)")
        return EffectiveDate(filed, "Date of claim." + note, "3.400(o)(2)")
    if separation and filed <= add_years(separation):
        start = separation + timedelta(days=1)
        if entitlement_arose and entitlement_arose > start:
            start = entitlement_arose
        return EffectiveDate(start, "Claim received within a year of separation: the day after separation, or the "
                             "date entitlement arose if later." + note, "3.400(b)(2)(i)")
    later = max(filed, entitlement_arose) if entitlement_arose else filed
    return EffectiveDate(later, "Date of claim or date entitlement arose, whichever is later." + note, "3.400(b)(2)(i)")


def deadlines(today: date, separation: date | None = None, intent_to_file: date | None = None,
              decision_notice: date | None = None, decision_type: str = "initial",
              board_evidence_nod: date | None = None) -> list[Deadline]:
    out = []
    if separation:
        out.append(Deadline(add_years(separation), "File within one year of separation so compensation can start the "
                            "day after separation.", "3.400(b)(2)(i)"))
    if intent_to_file:
        out.append(Deadline(add_years(intent_to_file), "File the complete claim within one year of the Intent to File "
                            "to keep its date.", "3.155(d)(1)(ii)"))
    if decision_notice:
        year = add_years(decision_notice)
        out.append(Deadline(year, "File a Supplemental Claim by this date to keep the original effective date "
                            "(allowed any time, but later filings generally date from the new filing).", "3.2500(h)(1)"))
        if decision_type in ("initial", "supplemental"):
            out.append(Deadline(year, "Request a Higher-Level Review (VA Form 20-0996).", "3.2601(d)"))
        if decision_type in ("initial", "supplemental", "higher_level_review"):
            out.append(Deadline(year, "File a Board appeal (VA Form 10182).", "20.203(b)"))
        if decision_type == "board":
            out.append(Deadline(decision_notice + timedelta(days=120), "Appeal to the Court of Appeals for Veterans "
                                "Claims (120 days is set by 38 U.S.C. § 7266, not in this data; confirm it).", "3.2500(c)(3)"))
    if board_evidence_nod:
        out.append(Deadline(board_evidence_nod + timedelta(days=90), "Submit evidence for the Board's evidence docket.",
                            "20.202(b)(3)"))
    for d in out:
        d.passed = d.due < today
    return sorted(out, key=lambda d: d.due)


def ics(items: list[Deadline]) -> str:
    """The deadlines as an iCalendar file, for import into Google Calendar or any calendar app."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//vaclaims//deadlines//EN"]
    for n, d in enumerate(items):
        if d.passed:
            continue
        lines += ["BEGIN:VEVENT", f"UID:vaclaims-{d.due:%Y%m%d}-{n}@vaclaims", f"DTSTAMP:{date.today():%Y%m%d}T000000Z",
                  f"DTSTART;VALUE=DATE:{d.due:%Y%m%d}", f"SUMMARY:VA deadline: {d.what[:60]}",
                  f"DESCRIPTION:{d.what} (38 C.F.R. § {d.citation})", "END:VEVENT"]
    return "\r\n".join(lines + ["END:VCALENDAR"]) + "\r\n"
