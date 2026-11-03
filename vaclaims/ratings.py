"""Combined disability ratings under 38 C.F.R. §§ 4.25 (combined ratings table) and 4.26 (bilateral factor)."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from itertools import combinations


def _half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def combine_pair(a: int, b: int) -> int:
    """One cell of § 4.25 Table I: remaining efficiency applied to the lesser disability, rounded to a whole percent."""
    high, low = max(a, b), min(a, b)
    return _half_up(Decimal(high) + Decimal(low) * (100 - Decimal(high)) / 100)


def combined_value(ratings: list[int]) -> int:
    """Combined value before conversion to the nearest 10, combining in order of severity per § 4.25(a)."""
    ordered = sorted((r for r in ratings if r > 0), reverse=True)
    if not ordered:
        return 0
    value = ordered[0]
    for r in ordered[1:]:
        value = combine_pair(value, r)
    return value


def to_nearest_ten(value: int) -> int:
    """§ 4.25(a): convert to the nearest number divisible by 10, adjusting final 5's upward."""
    return _half_up(Decimal(value) / 10) * 10


def combine(ratings: list[int]) -> int:
    return to_nearest_ten(combined_value(ratings))


@dataclass(frozen=True)
class Disability:
    rating: int
    name: str = ""
    side: str | None = None  # "left" or "right"
    extremity: str | None = None  # "arm", "leg", or a paired skeletal muscle group name

    def __post_init__(self):
        if not 0 <= self.rating <= 100 or self.rating % 10:
            raise ValueError(f"Schedular ratings are multiples of 10 from 0 to 100, got {self.rating}")
        if self.side not in (None, "left", "right"):
            raise ValueError(f"side must be 'left' or 'right', got {self.side!r}")


@dataclass
class CombinedResult:
    combined_value: int
    final_rating: int
    bilateral_value: int | None
    bilateral_disabilities: list[Disability]
    order_of_severity: list[int]
    steps: list[str]


def _bilateral_candidates(disabilities: list[Disability]) -> list[Disability]:
    """Compensable disabilities of paired extremities or muscles where both sides are compensable (§ 4.26(a), (c))."""
    out: list[Disability] = []
    pairs = {d.extremity for d in disabilities if d.extremity and d.side}
    for pair in pairs:
        group = [d for d in disabilities if d.extremity == pair and d.side and d.rating > 0]
        if {d.side for d in group} == {"left", "right"}:
            out.extend(group)
    return out


def _evaluate(disabilities: list[Disability], bilateral: list[Disability]) -> CombinedResult:
    steps: list[str] = []
    others = [d.rating for d in disabilities if d not in bilateral]
    bilateral_value = None
    if bilateral:
        base = combined_value([d.rating for d in bilateral])
        bilateral_value = _half_up(Decimal(base) * Decimal("1.1"))
        steps.append(
            f"Bilateral factor (§ 4.26): {', '.join(str(d.rating) for d in bilateral)} combine to {base}; "
            f"adding 10% ({Decimal(base) / 10}) gives {bilateral_value}, treated as one disability."
        )
        others.append(bilateral_value)
    order = sorted((r for r in others if r > 0), reverse=True)
    value = order[0] if order else 0
    for r in order[1:]:
        new = combine_pair(value, r)
        steps.append(f"Combine {value} and {r} → {new} (§ 4.25 Table I).")
        value = new
    final = to_nearest_ten(value)
    steps.append(f"Combined value {value} converts to {final}% (§ 4.25(a)).")
    return CombinedResult(value, final, bilateral_value, list(bilateral), order, steps)


def combined_rating(disabilities: list[Disability]) -> CombinedResult:
    """Overall rating with the bilateral factor, including the § 4.26(d) exception that drops bilateral disabilities when that yields more."""
    candidates = _bilateral_candidates(disabilities)
    best = _evaluate(disabilities, candidates)
    for size in range(len(candidates) - 1, -1, -1):
        for kept in combinations(candidates, size):
            kept = list(kept)
            if kept and not {d.side for d in kept} == {"left", "right"}:
                continue
            trial = _evaluate(disabilities, kept)
            if trial.combined_value > best.combined_value:
                trial.steps.insert(0, "§ 4.26(d): a higher evaluation results with some bilateral disabilities removed from the factor.")
                best = trial
    return best
