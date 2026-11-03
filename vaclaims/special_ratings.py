"""Screen for ratings beyond the schedular percentages: TDIU (§ 4.16), temporary total ratings (§§ 4.29, 4.30),
extraschedular referral (§ 3.321(b)), and special monthly compensation (§ 3.350). Flags are leads to develop, not
determinations.
"""

from dataclasses import dataclass, field

from .ratings import Disability, combined_rating

SMC_K_TRIGGERS = {
    "loss_of_use_hand": "anatomical loss or loss of use of a hand",
    "loss_of_use_foot": "anatomical loss or loss of use of a foot",
    "blindness_one_eye": "blindness of one eye with light perception only",
    "loss_of_creative_organ": "loss or loss of use of a creative organ (including erectile dysfunction)",
    "deafness_both_ears": "deafness of both ears with no air and bone conduction",
    "aphonia": "complete organic aphonia (loss of voice)",
    "loss_of_breast_tissue": "loss of 25 percent or more of tissue from a single breast or both breasts",
}


@dataclass
class Facts:
    disabilities: list[Disability]
    unable_to_work: bool = False
    one_common_cause: bool = False
    hospitalized_over_21_days: bool = False
    surgery_convalescence_months: int = 0
    unusual_disability_picture: bool = False
    housebound: bool = False
    needs_aid_and_attendance: bool = False
    losses: list[str] = field(default_factory=list)


@dataclass
class Lead:
    name: str
    citation: str
    status: str  # "likely", "possible", "not met"
    reason: str


def screen(facts: Facts) -> list[Lead]:
    leads = []
    ratings = sorted((d.rating for d in facts.disabilities), reverse=True)
    combined = combined_rating(facts.disabilities).final_rating if facts.disabilities else 0
    single = len(ratings) == 1 or facts.one_common_cause
    meets = (ratings and ratings[0] >= 60) if single else (ratings and ratings[0] >= 40 and combined >= 70)
    if combined < 100:
        if meets and facts.unable_to_work:
            leads.append(Lead("TDIU", "4.16(a)", "likely",
                              f"Combined {combined}% with highest {ratings[0]}% meets the percentage thresholds "
                              "(one disability at 60%+, or 70% combined with one at 40%+), and the veteran reports being "
                              "unable to secure or follow substantially gainful work. Use VA Form 21-8940."))
        elif meets:
            leads.append(Lead("TDIU", "4.16(a)", "possible",
                              f"Combined {combined}% meets the percentage thresholds; TDIU depends on whether "
                              "service-connected disabilities prevent substantially gainful work."))
        elif facts.unable_to_work:
            leads.append(Lead("TDIU (extraschedular)", "4.16(b)", "possible",
                              "Below the § 4.16(a) percentages, but VA policy is that every veteran unable to work "
                              "because of service-connected disabilities is rated totally disabled; ask for referral "
                              "for extraschedular consideration."))
        else:
            leads.append(Lead("TDIU", "4.16(a)", "not met",
                              "Below the percentage thresholds and no inability to work reported."))
    if facts.hospitalized_over_21_days:
        leads.append(Lead("Temporary 100% (hospitalization)", "4.29", "likely",
                          "Hospital treatment or observation for a service-connected disability over 21 days."))
    if facts.surgery_convalescence_months >= 1:
        leads.append(Lead("Temporary 100% (convalescence)", "4.30(a)", "likely",
                          f"Surgery for a service-connected disability needing {facts.surgery_convalescence_months} "
                          "month(s) of convalescence."))
    if facts.unusual_disability_picture:
        leads.append(Lead("Extraschedular rating", "3.321(b)(1)", "possible",
                          "The schedule may not capture this disability (for example, marked interference with "
                          "employment or frequent hospitalization); request extraschedular consideration."))
    for loss in facts.losses:
        if loss in SMC_K_TRIGGERS:
            leads.append(Lead(f"SMC-K: {SMC_K_TRIGGERS[loss]}", "3.350(a)", "likely",
                              "A listed anatomical loss or loss of use adds special monthly compensation on top of "
                              "the combined rating."))
    if facts.needs_aid_and_attendance:
        leads.append(Lead("SMC-L: aid and attendance", "3.352(a)", "possible",
                          "Needs regular help with daily activities or protection from hazards; VA Form 21-2680."))
    if facts.housebound or (ratings and ratings[0] == 100 and combined_rating(facts.disabilities[1:]).combined_value >= 60
                            if len(ratings) > 1 else False):
        leads.append(Lead("SMC-S: housebound", "3.350", "possible",
                          "One disability rated 100% plus additional disabilities independently ratable at 60%, or "
                          "permanently housebound by service-connected disability."))
    return leads
