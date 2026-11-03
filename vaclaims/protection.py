"""Protecting existing ratings: when service connection and rating levels become protected (§§ 3.951, 3.957, 3.344),
the deadlines after a proposed reduction (§ 3.105(e), (i)), and checks against double-counting and the amputation
limit when rating several disabilities (§§ 4.14, 4.68).
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

from .deadlines import add_years
from .schedule import load


@dataclass
class RatedDisability:
    name: str
    rating: int
    rating_since: date
    service_connected_since: date
    code: str | None = None


@dataclass
class Protection:
    name: str
    status: list[str]
    upcoming: list[tuple[date, str, str]] = field(default_factory=list)


def protections(items: list[RatedDisability], today: date) -> list[Protection]:
    out = []
    for d in items:
        status, upcoming = [], []
        for years, cite, text in (
            (5, "3.344(c)", "rated at this level 5 years: a reduction requires a full examination and sustained "
                            "improvement under ordinary conditions of life (stabilized rating)"),
            (10, "3.957", "service connected 10 years: service connection cannot be severed except for fraud or "
                          "lack of qualifying service"),
            (20, "3.951(b)", "rated at or above this level 20 years: the rating cannot be reduced below it except "
                             "for fraud"),
        ):
            start = d.service_connected_since if cite == "3.957" else d.rating_since
            when = add_years(start, years)
            entry = f"{text} (§ {cite})"
            (status.append(entry) if when <= today else upcoming.append((when, entry, cite)))
        out.append(Protection(d.name, status, sorted(upcoming)))
    return out


def reduction_deadlines(notice: date) -> list[tuple[date, str, str]]:
    return [
        (notice + timedelta(days=30), "Request a predetermination hearing.", "3.105(i)(1)"),
        (notice + timedelta(days=60), "Submit evidence showing the rating should continue.", "3.105(e)"),
    ]


@dataclass
class OverlapFlag:
    codes: list[str]
    reason: str
    citation: str


def overlap_flags(codes: list[str]) -> list[OverlapFlag]:
    """Codes rated under the same shared formula usually rate the same symptoms, so they are rated as one (§ 4.14)."""
    schedule = load()
    by_formula: dict[str, list[str]] = {}
    for code in codes:
        dc = schedule.get(code)
        for formula in (dc.formulas if dc else []):
            by_formula.setdefault(formula, []).append(code)
    return [OverlapFlag(group, f"Both rated under the {name}; the same symptoms cannot be rated twice, so these are "
                               "usually rated together as one disability.", "4.14")
            for name, group in by_formula.items() if len(group) > 1]


def amputation_cap(extremity_ratings: list[int], amputation_code: str) -> tuple[int, int, bool]:
    """Combined value of one extremity's disabilities against the amputation level's rating (§ 4.68)."""
    from .ratings import combined_value

    cap = max(load()[amputation_code].possible_ratings)
    combined = combined_value(extremity_ratings)
    return combined, cap, combined > cap
