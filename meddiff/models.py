"""Data models for symptoms, medications, and timeline events."""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from typing import Optional


@dataclass
class Symptom:
    name_key: str                 # normalized key matching drug_interactions symptom_key
    label: str
    body_system: str              # gi, neuro, skin, post_surgical, other
    onset: date
    severity: int                 # 0-5
    resolved: Optional[date] = None

    def duration_days(self, as_of: date) -> int:
        end = self.resolved or as_of
        return max((end - self.onset).days, 0)


@dataclass
class Medication:
    name: str                     # generic or brand; resolved via drug_interactions.lookup_drug
    dose: str
    start: date
    stop: Optional[date] = None

    def active_on(self, day: date) -> bool:
        return self.start <= day and (self.stop is None or day < self.stop)


@dataclass
class Surgery:
    procedure: str
    date: date
    body_system: str              # e.g. "biliary"


@dataclass
class LabResult:
    name_key: str                 # e.g. "sodium"
    value: float
    unit: str
    date: date
    ref_low: float
    ref_high: float

    @property
    def abnormal_low(self) -> bool:
        return self.value < self.ref_low


@dataclass
class PatientHistory:
    symptoms: list[Symptom] = field(default_factory=list)
    medications: list[Medication] = field(default_factory=list)
    surgeries: list[Surgery] = field(default_factory=list)
    labs: list[LabResult] = field(default_factory=list)
