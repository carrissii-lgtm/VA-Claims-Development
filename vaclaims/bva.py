"""Board of Veterans' Appeals decisions annotated by the Hofstra LLT Lab (data/lltlab-vetclaims-json)."""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .cfr import DATA_DIR

CORPUS_DIRS = [
    DATA_DIR / "lltlab-vetclaims-json" / "BVA Decisions JSON Format",
    DATA_DIR / "lltlab-vetclaims-json" / "BVA Decisions JSON Format +25",
]

# Phrases that signal each rubric factor (vaclaims.evidence.FACTORS) in the Board's reasoning.
FACTOR_PATTERNS = {
    "competence": r"\bcompeten",
    "factual_accuracy": r"inaccurate|factual (?:premise|basis)|accurate history|history (?:provided|reported)",
    "rationale": r"rationale|explanation|explained|reasoning|supported by",
    "certainty": r"speculat|\bpossibly\b|\bmay be related\b|at least as likely",
    "consistency": r"consisten",
    "contemporaneity": r"contemporaneous|years after|at the time",
    "plausibility": r"plausib|credib",
}


@dataclass(frozen=True)
class Sentence:
    decision: str
    sentence_id: str
    text: str
    roles: tuple[str, ...]
    rule_condition: str

    @property
    def citation(self) -> str:
        return f"BVA Citation Nr. {self.decision}"


@dataclass(frozen=True)
class Decision:
    citation_nr: str
    date: str
    judge: str
    sentences: tuple[Sentence, ...]
    rule_tree: dict
    text: str


@lru_cache(maxsize=1)
def load() -> tuple[Decision, ...]:
    decisions: dict[str, Decision] = {}
    for folder in CORPUS_DIRS:
        for path in sorted(Path(folder).glob("*.json")):
            d = json.loads(path.read_text(encoding="utf-8"))
            meta = d.get("metadm", {})
            nr = meta.get("citationNr") or str(d.get("docID") or d["caseNumber"]).removeprefix("BVA")
            sentences = tuple(Sentence(nr, s["sentID"], s["text"], _roles(s), s.get("ruleCondition", "")) for s in d["sentences"])
            decisions.setdefault(nr, Decision(nr, meta.get("decisionDate", "")[:10], meta.get("judge", ""),
                                              sentences, d.get("ruleTree", {}), d.get("text", "")))
    return tuple(decisions.values())


def _roles(s: dict) -> tuple[str, ...]:
    role = s.get("rhetRole", s.get("rhetClass", "Sentence"))
    return tuple(role) if isinstance(role, list) else (role,)


def sentences(role: str | None = None) -> list[Sentence]:
    return [s for d in load() for s in d.sentences if role is None or role in s.roles]


def search(pattern: str, role: str | None = "ReasoningSentence", limit: int = 20) -> list[Sentence]:
    rx = re.compile(pattern, re.I)
    return [s for s in sentences(role) if rx.search(s.text)][:limit]


def factor_examples(factor: str, limit: int = 5) -> list[Sentence]:
    """Board reasoning sentences that discuss a rubric factor, as real-world examples of how it is weighed."""
    return search(FACTOR_PATTERNS[factor], "ReasoningSentence", limit)
