"""Condition discovery from service history: which presumptive exposures a veteran's service meets, and the
conditions VA presumes are connected to each (38 C.F.R. §§ 3.307, 3.309, 3.317, 3.320). Leads to discuss with a
clinician, not diagnoses.
"""

from dataclasses import dataclass, field
from datetime import date

from .service_connection import THEORIES, listed_conditions

SOUTHWEST_ASIA = ("iraq", "kuwait", "saudi arabia", "neutral zone", "bahrain", "qatar", "united arab emirates", "oman",
                  "gulf of aden", "gulf of oman", "persian gulf", "arabian sea", "red sea")
POST_911 = ("afghanistan", "syria", "djibouti", "uzbekistan")
STATUTE_ONLY_HERBICIDE = ("thailand", "laos", "cambodia", "guam", "american samoa", "johnston atoll")


@dataclass
class Service:
    location: str
    start: date
    end: date
    korean_dmz_unit: bool = False
    c123_aircraft: bool = False
    prisoner_of_war: bool = False
    days: int | None = None

    @property
    def length(self) -> int:
        return self.days if self.days is not None else (self.end - self.start).days + 1

    def overlaps(self, start: date, end: date) -> bool:
        return self.start <= end and self.end >= start


@dataclass
class Exposure:
    name: str
    theory: str
    citation: str
    reason: str
    conditions: list[str] = field(default_factory=list)
    caution: str = ""


def _hit(name, theory, citation, reason, lists, caution=""):
    conditions = [c for cite in lists for c in listed_conditions(cite)]
    return Exposure(name, theory, citation, reason, conditions, caution)


def discover(history: list[Service]) -> list[Exposure]:
    found: dict[str, Exposure] = {}
    for s in history:
        place = s.location.lower()
        if "vietnam" in place and s.overlaps(date(1962, 1, 9), date(1975, 5, 7)):
            found.setdefault("vietnam", _hit(
                "Herbicide agents: Republic of Vietnam", "herbicide", "3.307(a)(6)(iii)",
                "Served in the Republic of Vietnam between January 9, 1962 and May 7, 1975.", ["3.309(e)"],
                THEORIES["herbicide"].cautions[0]))
        if "korea" in place and s.korean_dmz_unit and s.overlaps(date(1968, 4, 1), date(1971, 8, 31)):
            found.setdefault("korea", _hit(
                "Herbicide agents: Korean DMZ", "herbicide", "3.307(a)(6)(iv)",
                "Served between April 1, 1968 and August 31, 1971 in a unit the Department of Defense determined "
                "operated in or near the Korean DMZ.", ["3.309(e)"], THEORIES["herbicide"].cautions[0]))
        if s.c123_aircraft:
            found.setdefault("c123", _hit(
                "Herbicide agents: C-123 aircraft", "herbicide", "3.307(a)(6)(v)",
                "Regularly and repeatedly operated, maintained, or served onboard C-123 aircraft used to spray "
                "herbicide during the Vietnam era.", ["3.309(e)"]))
        if any(p in place for p in STATUTE_ONLY_HERBICIDE):
            found.setdefault("statute_herbicide", Exposure(
                "Herbicide agents: other locations (statute)", "herbicide", "3.307(a)(6)",
                f"Service in {s.location}: the PACT Act added herbicide locations by statute (38 U.S.C. § 1116A, "
                "not in this data). Confirm the location and dates qualify before relying on this.", [],
                "Not in the regulation text; verify against the statute."))
        if "lejeune" in place and s.overlaps(date(1953, 8, 1), date(1987, 12, 31)) and s.length >= 30:
            found.setdefault("lejeune", _hit(
                "Camp Lejeune water", "camp_lejeune", "3.307(a)(7)(iii)",
                "At least 30 days at Camp Lejeune between August 1, 1953 and December 31, 1987.", ["3.309(f)"]))
        if any(p in place for p in SOUTHWEST_ASIA) and s.end >= date(1990, 8, 2):
            found.setdefault("gulf", _hit(
                "Southwest Asia: undiagnosed and chronic multisymptom illness", "gulf_war", "3.317(e)(2)",
                "Service in the Southwest Asia theater of operations.", ["3.317(a)", "3.317(b)"],
                "The Persian Gulf War period begins August 2, 1990; confirm service fell within it."))
            found.setdefault("pm_swa", _hit(
                "Fine particulate matter (burn pits)", "particulate_matter", "3.320(a)(5)(i)",
                "Service in the Southwest Asia theater of operations during the Persian Gulf War.",
                ["3.320(a)(2)", "3.320(a)(3)"]))
        if any(p in place for p in POST_911) and s.end >= date(2001, 9, 19):
            found.setdefault("pm_post911", _hit(
                "Fine particulate matter (burn pits)", "particulate_matter", "3.320(a)(5)(ii)",
                f"Service in {s.location} on or after September 19, 2001.", ["3.320(a)(2)", "3.320(a)(3)"]))
        if s.prisoner_of_war:
            found.setdefault("pow", _hit(
                "Former prisoner of war", "pow", "3.309(c)",
                "Former prisoner of war; some listed diseases also require at least 30 days of internment.",
                ["3.309(c)(1)", "3.309(c)(2)"]))
    return list(found.values())
