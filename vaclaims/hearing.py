"""Hearing loss (DC 6100): 38 C.F.R. § 4.85 Tables VI, VIa, and VII, transcribed from the eCFR images
(data/govinfo/ECFR-title38-graphics.zip: er11my99.005.gif and er11my99.006.gif), with the § 4.86 exceptional patterns.
"""

from dataclasses import dataclass

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI"]

# Table VI: rows are speech discrimination bands (percent), columns are puretone threshold average bands (dB).
TABLE_VI_PTA = [(0, 41), (42, 49), (50, 57), (58, 65), (66, 73), (74, 81), (82, 89), (90, 97), (98, 999)]
TABLE_VI = [
    ((92, 100), "I I I II II II III III IV"),
    ((84, 90), "II II II III III III IV IV IV"),
    ((76, 82), "III III IV IV IV V V V V"),
    ((68, 74), "IV IV V V VI VI VII VII VII"),
    ((60, 66), "V V VI VI VII VII VIII VIII VIII"),
    ((52, 58), "VI VI VII VII VIII VIII VIII VIII IX"),
    ((44, 50), "VII VII VIII VIII VIII IX IX IX X"),
    ((36, 42), "VIII VIII VIII IX IX X X X X"),
    ((0, 34), "IX X XI XI XI XI XI XI XI"),
]
# Table VIa: puretone threshold average only.
TABLE_VIA = [((0, 41), "I"), ((42, 48), "II"), ((49, 55), "III"), ((56, 62), "IV"), ((63, 69), "V"), ((70, 76), "VI"),
             ((77, 83), "VII"), ((84, 90), "VIII"), ((91, 97), "IX"), ((98, 104), "X"), ((105, 999), "XI")]
# Table VII: percentage by better ear (row) and poorer ear (column), poorer ear listed from XI down.
TABLE_VII = {
    "XI": [100],
    "X": [90, 80],
    "IX": [80, 70, 60],
    "VIII": [70, 60, 50, 50],
    "VII": [60, 60, 50, 40, 40],
    "VI": [50, 50, 40, 40, 30, 30],
    "V": [40, 40, 40, 30, 30, 20, 20],
    "IV": [30, 30, 30, 20, 20, 20, 10, 10],
    "III": [20, 20, 20, 20, 20, 10, 10, 10, 0],
    "II": [10, 10, 10, 10, 10, 10, 10, 0, 0, 0],
    "I": [10, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0],
}


def _half_up(value: float) -> int:
    """The regulation does not say how to round a fractional average; half up is used here and noted in the output."""
    return int(value + 0.5)


def _band(value: float, bands) -> int:
    v = _half_up(value)
    for i, (lo, hi) in enumerate(bands):
        if lo <= v <= hi:
            return i
    raise ValueError(f"{value} is outside the table")


def table_vi(pta: float, discrimination: float) -> str:
    row = next(cells for (lo, hi), cells in TABLE_VI if lo <= _half_up(discrimination) <= hi)
    return row.split()[_band(pta, TABLE_VI_PTA)]


def table_via(pta: float) -> str:
    return TABLE_VIA[_band(pta, [b for b, _ in TABLE_VIA])][1]


def table_vii(ear_a: str, ear_b: str) -> int:
    better, poorer = sorted((ear_a, ear_b), key=ROMAN.index)
    return TABLE_VII[better][10 - ROMAN.index(poorer)]


@dataclass
class Ear:
    thresholds: dict[int, float]  # Hz -> dB at 1000, 2000, 3000, 4000
    discrimination: float | None = None  # Maryland CNC percent; None if the examiner certified it is not appropriate

    @property
    def pta(self) -> float:
        return sum(self.thresholds[f] for f in (1000, 2000, 3000, 4000)) / 4


@dataclass
class EarResult:
    numeral: str
    steps: list[str]


def designate(ear: Ear) -> EarResult:
    """Roman numeral for one ear (§§ 4.85(b)-(d), 4.86)."""
    t, pta = ear.thresholds, ear.pta
    steps = [f"Puretone threshold average {pta:g} dB (§ 4.85(d))"
             + (", rounded half up for the tables (rounding is not specified in the regulation)." if pta % 1 else ".")]
    vi = table_vi(pta, ear.discrimination) if ear.discrimination is not None else None
    via = table_via(pta)
    if all(t[f] >= 55 for f in (1000, 2000, 3000, 4000)):
        numeral = max(filter(None, [vi, via]), key=ROMAN.index)
        steps.append(f"Each frequency is 55 dB or more: the higher of Table VI and VIa gives {numeral} (§ 4.86(a)).")
    elif t[1000] <= 30 and t[2000] >= 70:
        higher = max(filter(None, [vi, via]), key=ROMAN.index)
        numeral = ROMAN[min(ROMAN.index(higher) + 1, 10)]
        steps.append(f"30 dB or less at 1000 Hz and 70 dB or more at 2000 Hz: the higher table gives {higher}, "
                     f"raised to {numeral} (§ 4.86(b)).")
    elif vi is not None:
        numeral = vi
        steps.append(f"Table VI with {ear.discrimination:g}% speech discrimination gives {numeral} (§ 4.85(b)).")
    else:
        numeral = via
        steps.append(f"Table VIa gives {numeral} (§ 4.85(c)).")
    return EarResult(numeral, steps)


def rate(right: Ear | None, left: Ear | None) -> tuple[int, list[str]]:
    """Percentage under Table VII. A non-service-connected ear (None) is assigned I, subject to § 3.383 (§ 4.85(f))."""
    steps = []
    numerals = []
    for side, ear in (("Right", right), ("Left", left)):
        if ear is None:
            numerals.append("I")
            steps.append(f"{side} ear not service connected: assigned I (§ 4.85(f)).")
        else:
            r = designate(ear)
            numerals.append(r.numeral)
            steps += [f"{side} ear: {s}" for s in r.steps]
    percent = table_vii(*numerals)
    steps.append(f"Table VII with {numerals[0]} and {numerals[1]} gives {percent}% (§ 4.85(e)).")
    return percent, steps
