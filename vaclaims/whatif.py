"""What-if planner: which new claim or increase would raise the combined rating most (38 C.F.R. § 4.25). Ratings in
the scenarios are what the person hopes for, not predictions; the strength meters say how well each is supported.
"""

from dataclasses import dataclass

from .ratings import Disability, combined_rating


@dataclass
class Scenario:
    label: str
    combined: int
    combined_value: int
    gain: int


def _combined(disabilities: list[Disability]) -> tuple[int, int]:
    if not disabilities:
        return 0, 0
    r = combined_rating(disabilities)
    return r.final_rating, r.combined_value


def plan(current: list[Disability], new: dict[str, Disability] | None = None,
         increases: dict[int, int] | None = None) -> tuple[Scenario, list[Scenario]]:
    """`new` maps a label to a hoped-for rating for a new condition; `increases` maps an index in `current` to a
    hoped-for higher rating. Returns the baseline and each scenario (plus all together), largest gain first."""
    base_final, base_value = _combined(current)
    baseline = Scenario("current", base_final, base_value, 0)
    scenarios = []
    for label, d in (new or {}).items():
        final, value = _combined(current + [d])
        scenarios.append(Scenario(f"add {label} at {d.rating}%", final, value, final - base_final))
    for i, rating in (increases or {}).items():
        old = current[i]
        changed = current[:i] + [Disability(rating, old.name, old.side, old.extremity)] + current[i + 1:]
        final, value = _combined(changed)
        scenarios.append(Scenario(f"raise rating #{i + 1}{f' ({old.name})' if old.name and not old.name[0].isdigit() else ''} from {old.rating}% to {rating}%", final,
                                  value, final - base_final))
    if len(scenarios) > 1:
        everything = [Disability(increases[i], d.name, d.side, d.extremity) if i in (increases or {}) else d
                      for i, d in enumerate(current)] + list((new or {}).values())
        final, value = _combined(everything)
        scenarios.append(Scenario("all of the above", final, value, final - base_final))
    return baseline, sorted(scenarios, key=lambda s: (-s.gain, -s.combined_value))


def markdown(baseline: Scenario, scenarios: list[Scenario]) -> str:
    to_next = 5 - baseline.combined_value % 10 if baseline.combined_value % 10 < 5 else 15 - baseline.combined_value % 10
    lines = ["# What-if rating plan (38 C.F.R. § 4.25)", "",
             f"Current: {baseline.combined}% (combined value {baseline.combined_value}; "
             f"{to_next} more point(s) of combined value rounds up to the next 10).", "",
             "| Scenario | Combined | Combined value | Change |", "| --- | --- | --- | --- |"]
    for s in scenarios:
        lines.append(f"| {s.label} | {s.combined}% | {s.combined_value} | {'+' if s.gain >= 0 else ''}{s.gain} |")
    lines += ["", "_Scenario ratings are hopes, not predictions. Check how well each is supported with "
                  "`python -m vaclaims strength`, and the rating criteria with `python -m vaclaims dc <code>`._"]
    return "\n".join(lines) + "\n"
