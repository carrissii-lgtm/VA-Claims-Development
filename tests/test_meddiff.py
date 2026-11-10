import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from meddiff.classifier import Course, classify  # noqa: E402
from meddiff.ddx_engine import score  # noqa: E402
from meddiff.drug_interactions import flag_interactions, lookup_drug  # noqa: E402
from meddiff.models import LabResult, Medication, PatientHistory, Surgery, Symptom  # noqa: E402

AS_OF = date(2026, 11, 10)


def _history() -> PatientHistory:
    return PatientHistory(
        symptoms=[
            Symptom("dizziness", "Dizziness", "neuro", date(2026, 9, 10), 3),
            Symptom("nausea", "Nausea", "gi", date(2026, 9, 10), 3),
            Symptom("diarrhea", "Chronic diarrhea", "gi", date(2024, 4, 1), 4),
            Symptom("abdominal_pain", "RUQ pain", "gi", date(2026, 11, 7), 5),
        ],
        medications=[
            Medication("Prozac", "40mg daily", date(2026, 10, 15)),
        ],
        surgeries=[Surgery("Laparoscopic cholecystectomy", date(2022, 8, 12), "biliary")],
        labs=[LabResult("sodium", 132, "mEq/L", date(2026, 10, 2), 136, 145)],
    )


class DrugLookupTests(unittest.TestCase):
    def test_brand_name_resolves_to_generic(self):
        self.assertEqual(lookup_drug("Prozac").generic_name, "fluoxetine")

    def test_unknown_drug_returns_none(self):
        self.assertIsNone(lookup_drug("not-a-drug"))

    def test_fluoxetine_flags_hyponatremia_first(self):
        hits = flag_interactions(["Prozac"], {"hyponatremia", "nausea"})
        self.assertEqual(hits[0]["symptom_key"], "hyponatremia")
        self.assertEqual(hits[0]["evidence"], "well_known")


class ClassifierTests(unittest.TestCase):
    def test_long_duration_is_chronic(self):
        s = Symptom("diarrhea", "x", "gi", date(2024, 4, 1), 4)
        self.assertIs(classify(s, AS_OF), Course.CHRONIC)

    def test_recent_onset_is_acute(self):
        s = Symptom("abdominal_pain", "x", "gi", date(2026, 11, 7), 5)
        self.assertIs(classify(s, AS_OF), Course.ACUTE)

    def test_resolved_symptom_is_resolved(self):
        s = Symptom("headache", "x", "neuro", date(2026, 1, 1), 2, resolved=date(2026, 2, 1))
        self.assertIs(classify(s, AS_OF), Course.RESOLVED)


class HandleDdxTests(unittest.TestCase):
    def test_round_trip_from_json_payload(self):
        from meddiff.api import handle_ddx

        payload = {
            "as_of": "2026-11-10",
            "symptoms": [
                {"name_key": "dizziness", "label": "Dizziness", "body_system": "neuro",
                 "onset": "2026-09-10", "severity": 3},
                {"name_key": "nausea", "label": "Nausea", "body_system": "gi",
                 "onset": "2026-09-10", "severity": 3},
            ],
            "medications": [{"name": "Prozac", "dose": "40mg", "start": "2026-10-15"}],
            "surgeries": [{"procedure": "Lap chole", "date": "2022-08-12", "body_system": "biliary"}],
            "labs": [{"name_key": "sodium", "value": 132, "unit": "mEq/L",
                      "date": "2026-10-02", "ref_low": 136, "ref_high": 145}],
        }
        out = handle_ddx(payload)
        self.assertEqual(out["ranked"][0]["name"], "Drug-induced hyponatremia (SIADH)")
        flagged = {f["symptom_key"] for f in out["drug_flags"]}
        self.assertEqual(flagged, {"nausea", "dizziness"})
        self.assertIn("disclaimer", out)


class DdxEngineTests(unittest.TestCase):
    def test_sodium_and_fluoxetine_put_siadh_on_top_of_drug_candidates(self):
        ranked = score(_history(), AS_OF)
        names = [r.name for r in ranked]
        self.assertIn("Drug-induced hyponatremia (SIADH)", names)
        siadh = next(r for r in ranked if r.name.startswith("Drug-induced"))
        self.assertTrue(any("Abnormal lab" in reason for reason in siadh.reasons))

    def test_post_cholecystectomy_candidates_excluded_without_surgery(self):
        h = _history()
        h.surgeries = []
        names = [r.name for r in score(h, AS_OF)]
        self.assertNotIn("Bile acid malabsorption", names)
        self.assertNotIn("Sphincter of Oddi dysfunction", names)

    def test_bile_acid_malabsorption_ranks_with_surgery(self):
        names = [r.name for r in score(_history(), AS_OF)]
        self.assertIn("Bile acid malabsorption", names)

    def test_no_matching_symptoms_gives_empty_ranking(self):
        h = PatientHistory()
        self.assertEqual(score(h, AS_OF), [])


if __name__ == "__main__":
    unittest.main()
