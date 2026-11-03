"""Symptom diary: dated entries of the veteran's own observations, summarized as the rates the diagnostic code's
criteria use (attacks per month, episodes per year, weeks incapacitated) and shown beside those criteria. It does not
pick a rating; it shows which criteria the log speaks to. Keep real diaries in `private/`.
"""

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from .schedule import load
from .statements import CERTIFICATION


@dataclass
class Entry:
    date: str
    symptoms: str
    prostrating: bool = False
    incapacitating: bool = False
    bed_rest_prescribed: bool = False
    duration_hours: float = 0
    missed_work_hours: float = 0
    treatment: str = ""


@dataclass
class Diary:
    veteran_name: str
    code: str
    entries: list[Entry] = field(default_factory=list)

    @classmethod
    def load(cls, path: str | Path) -> "Diary":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data["veteran_name"], data["code"], [Entry(**e) for e in data.get("entries", [])])

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    def add(self, entry: Entry) -> None:
        date.fromisoformat(entry.date)
        self.entries.append(entry)
        self.entries.sort(key=lambda e: e.date)


@dataclass
class Summary:
    first: date
    last: date
    months: float
    episodes: int
    per_month: float
    per_week: float
    per_year: float
    prostrating_per_month: float
    incapacitating_per_year: float
    incapacitating_with_bed_rest: int
    incapacitating_weeks_per_year: float
    missed_work_days: float


def summarize(d: Diary) -> Summary:
    if not d.entries:
        raise ValueError("The diary has no entries yet.")
    days = [date.fromisoformat(e.date) for e in d.entries]
    first, last = min(days), max(days)
    span_days = max((last - first).days + 1, 30)
    months, years = span_days / 30.44, span_days / 365.25
    n = len(d.entries)
    incap = [e for e in d.entries if e.incapacitating]
    return Summary(
        first, last, round(months, 1), n, round(n / months, 1), round(n / (span_days / 7), 1), round(n / years, 1),
        round(sum(e.prostrating for e in d.entries) / months, 1), round(len(incap) / years, 1),
        sum(e.bed_rest_prescribed for e in incap),
        round(sum(e.duration_hours for e in incap) / 24 / 7 / years, 1),
        round(sum(e.missed_work_hours for e in d.entries) / 8, 1))


def _rate_for(text: str, s: Summary) -> str | None:
    t = text.lower()
    if "prostrating" in t and ("month" in t or "frequent" in t):
        return f"prostrating attacks: {s.prostrating_per_month} per month"
    if "incapacitating" in t and "week" in t and ("duration" in t or "total" in t):
        return (f"incapacitating episodes: {s.incapacitating_weeks_per_year} weeks per year "
                f"({s.incapacitating_with_bed_rest} with bed rest prescribed by a physician)")
    if "incapacitating" in t and "year" in t:
        return f"incapacitating episodes: {s.incapacitating_per_year} per year"
    if re.search(r"per year|a year|annually", t):
        return f"episodes: {s.per_year} per year"
    if re.search(r"weekly|a week|per week", t):
        return f"episodes: {s.per_week} per week"
    if re.search(r"per month|a month|monthly|once a month|in 2 months", t):
        return f"episodes: {s.per_month} per month"
    return None


def criteria_view(d: Diary, s: Summary) -> list[tuple[int, str, str | None]]:
    """Each criterion of the code, with the diary rate that speaks to it (None where the log does not apply)."""
    dc = load().get(d.code)
    if dc is None:
        raise KeyError(f"No diagnostic code {d.code} in 38 C.F.R. Part 4")
    return [(c.rating, c.text, _rate_for(" ".join(c.context + [c.text]), s)) for c in dc.criteria]


def markdown(d: Diary) -> str:
    s = summarize(d)
    dc = load()[d.code]
    lines = [f"# Symptom log: DC {dc.code} {dc.full_title}", "",
             f"{s.first:%B} {s.first.day}, {s.first.year} to {s.last:%B} {s.last.day}, {s.last.year} "
             f"({s.months} months, {s.episodes} entries).", "",
             "These are the veteran's own observations (38 C.F.R. § 3.159(a)(2)). The rates below are shown beside the "
             "criteria they speak to; they are not a rating.", "", "## Rates", "",
             f"- Episodes: {s.per_month} per month; {s.per_week} per week; {s.per_year} per year",
             f"- Prostrating attacks: {s.prostrating_per_month} per month",
             f"- Incapacitating episodes: {s.incapacitating_per_year} per year, {s.incapacitating_weeks_per_year} weeks "
             f"per year in total; {s.incapacitating_with_bed_rest} with bed rest prescribed by a physician",
             f"- Work missed: {s.missed_work_days} days", "", "## Against the rating criteria", "",
             "| Rating | Criterion | From the log |", "| --- | --- | --- |"]
    for rating, text, rate in criteria_view(d, s):
        lines.append(f"| {rating}% | {text.replace('|', '/')} | {rate or '-'} |")
    if any(e.incapacitating and not e.bed_rest_prescribed for e in d.entries):
        lines += ["", "Note: where the criteria count incapacitating episodes, VA definitions usually require bed rest "
                      "prescribed by a physician; check the note for this code and bring the prescriptions."]
    lines += ["", "## Entries", "", "| Date | Symptoms | Hours | Work missed | Treatment |", "| --- | --- | --- | --- | --- |"]
    lines += [f"| {e.date} | {e.symptoms.replace('|', '/')}{' (prostrating)' if e.prostrating else ''}"
              f"{' (incapacitating)' if e.incapacitating else ''} | {e.duration_hours:g} | {e.missed_work_hours:g} h | "
              f"{e.treatment or '-'} |" for e in d.entries]
    lines += ["", "## Certification", "", CERTIFICATION.replace("memorandum", "log"), "",
              "Signature: ______________________________    Date: ______________",
              f"Printed name: {d.veteran_name}",
              "", "Written testimony for service connection must be certified (38 C.F.R. § 3.200(b))."]
    return "\n".join(lines) + "\n"
