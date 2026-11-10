"""Chronic vs. acute classification by symptom duration."""

from __future__ import annotations
from datetime import date
from enum import Enum

from .models import Symptom

CHRONIC_THRESHOLD_DAYS = 180  # ~6 months, matching the common clinical convention


class Course(str, Enum):
    ACUTE = "acute"
    CHRONIC = "chronic"
    RESOLVED = "resolved"


def classify(symptom: Symptom, as_of: date) -> Course:
    if symptom.resolved is not None:
        return Course.RESOLVED
    if symptom.duration_days(as_of) >= CHRONIC_THRESHOLD_DAYS:
        return Course.CHRONIC
    return Course.ACUTE
