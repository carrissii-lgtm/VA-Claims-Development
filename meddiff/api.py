"""JSON request handling for the DDx scorer (standard library only)."""

from __future__ import annotations
from datetime import date

from .ddx_engine import score
from .drug_interactions import flag_interactions
from .models import LabResult, Medication, PatientHistory, Surgery, Symptom


def _date(value: str) -> date:
    return date.fromisoformat(value)


def parse_history(payload: dict) -> PatientHistory:
    return PatientHistory(
        symptoms=[
            Symptom(
                name_key=s["name_key"],
                label=s["label"],
                body_system=s["body_system"],
                onset=_date(s["onset"]),
                severity=int(s["severity"]),
                resolved=_date(s["resolved"]) if s.get("resolved") else None,
            )
            for s in payload.get("symptoms", [])
        ],
        medications=[
            Medication(
                name=m["name"],
                dose=m["dose"],
                start=_date(m["start"]),
                stop=_date(m["stop"]) if m.get("stop") else None,
            )
            for m in payload.get("medications", [])
        ],
        surgeries=[
            Surgery(procedure=s["procedure"], date=_date(s["date"]), body_system=s["body_system"])
            for s in payload.get("surgeries", [])
        ],
        labs=[
            LabResult(
                name_key=lab["name_key"],
                value=float(lab["value"]),
                unit=lab["unit"],
                date=_date(lab["date"]),
                ref_low=float(lab["ref_low"]),
                ref_high=float(lab["ref_high"]),
            )
            for lab in payload.get("labs", [])
        ],
    )


def handle_ddx(payload: dict) -> dict:
    """Return ranked candidates and drug flags for a patient history.

    Output is for discussion with a clinician. Weights are heuristics, not validated probabilities.
    """
    as_of = _date(payload["as_of"])
    history = parse_history(payload)
    active_keys = {s.name_key for s in history.symptoms if s.resolved is None}
    active_meds = [m.name for m in history.medications if m.active_on(as_of)]
    return {
        "as_of": as_of.isoformat(),
        "disclaimer": "Heuristic weights for clinician discussion. Not a diagnosis.",
        "ranked": [
            {"name": r.name, "score": r.score, "reasons": r.reasons}
            for r in score(history, as_of)
        ],
        "drug_flags": flag_interactions(active_meds, active_keys),
    }
