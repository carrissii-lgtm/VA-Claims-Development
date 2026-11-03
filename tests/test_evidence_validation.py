"""Tests for the evidence_validation package: every fictional case against its hand-written expected results, the
documented schemas, the history, the command line, and the local integration example."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from evidence_validation import validate_file
from evidence_validation.history import History
from evidence_validation.schemas import make_schemas

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "evidence_validation"
CASES = sorted((PKG / "examples" / "cases").glob("*.json"))


def conforms(value, schema, path="$") -> list[str]:
    """A small JSON Schema subset (type, required, properties, items, enum, const, pattern), enough for our schemas."""
    errors = []
    types = schema.get("type")
    if types:
        names = types if isinstance(types, list) else [types]
        py = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float), "boolean": bool,
              "null": type(None)}
        if not any(isinstance(value, py[n]) and not (n in ("integer", "number") and isinstance(value, bool))
                   for n in names):
            return [f"{path}: expected {types}, got {type(value).__name__}"]
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in enum")
    if "pattern" in schema and isinstance(value, str) and not re.search(schema["pattern"], value):
        errors.append(f"{path}: does not match {schema['pattern']}")
    if isinstance(value, dict):
        errors += [f"{path}: missing {k!r}" for k in schema.get("required", []) if k not in value]
        for k, sub in schema.get("properties", {}).items():
            if k in value:
                errors += conforms(value[k], sub, f"{path}.{k}")
    if isinstance(value, list) and "items" in schema:
        for i, v in enumerate(value):
            errors += conforms(v, schema["items"], f"{path}[{i}]")
    return errors


class CaseTests(unittest.TestCase):
    def test_there_is_a_case_for_each_required_error(self):
        names = {p.stem for p in CASES}
        for required in ("repetition_missing", "wrong_testing_context", "knee_fact_on_tinnitus",
                         "favorable_finding_omitted", "invented_quotation", "conditional_imaging_completed",
                         "wrong_date", "stale_source", "citation_missing", "review_status_missing", "valid",
                         "valid_unreviewed", "repetition_marked_missing"):
            self.assertIn(required, names)

    def test_each_case_gives_its_expected_results(self):
        for path in CASES:
            with self.subTest(case=path.stem):
                expected = json.loads(path.read_text(encoding="utf-8"))["expected"]
                report = validate_file(path)
                self.assertEqual({f["finding_id"]: f["result"] for f in report["findings"]},
                                 expected["finding_results"])
                self.assertEqual(sorted({p["code"] for p in report["problems"]}), expected["problem_codes"])

    def test_valid_cases_raise_no_errors(self):
        for name in ("valid", "valid_unreviewed", "repetition_marked_missing"):
            report = validate_file(PKG / "examples" / "cases" / f"{name}.json")
            self.assertEqual([p for p in report["problems"] if p["severity"] == "error"], [], name)

    def test_every_problem_names_what_it_affects(self):
        for path in CASES:
            for p in validate_file(path)["problems"]:
                self.assertTrue(p.get("finding_id") or p.get("item_id") or p.get("source_id"), (path.stem, p))

    def test_no_score_in_any_report(self):
        for path in CASES:
            text = json.dumps(validate_file(path)).lower()
            self.assertNotRegex(text, r'"(?:score|strength|probability|likelihood)"', path.stem)

    def test_cases_are_regenerated_identically(self):
        from evidence_validation.examples.make_cases import build

        with tempfile.TemporaryDirectory() as tmp:
            for made in build(Path(tmp)):
                self.assertEqual(made.read_text(encoding="utf-8"),
                                 (PKG / "examples" / "cases" / made.name).read_text(encoding="utf-8"), made.name)

    def test_sources_are_marked_sample(self):
        for path in (PKG / "examples" / "sources").glob("*.txt"):
            self.assertIn("SAMPLE", path.read_text(encoding="utf-8"), path.name)


class SchemaTests(unittest.TestCase):
    def test_schema_files_match_the_code(self):
        self.assertEqual(json.loads((PKG / "schemas" / "input.schema.json").read_text()), make_schemas.input_schema())
        self.assertEqual(json.loads((PKG / "schemas" / "output.schema.json").read_text()),
                         make_schemas.output_schema())

    def test_inputs_and_reports_conform(self):
        inp, out = make_schemas.input_schema(), make_schemas.output_schema()
        for path in CASES:
            bundle = json.loads(path.read_text(encoding="utf-8"))
            if path.stem not in ("citation_missing", "review_status_missing"):  # these break the input on purpose
                self.assertEqual(conforms(bundle, inp), [], path.stem)
            self.assertEqual(conforms(validate_file(path), out), [], path.stem)


class HistoryTests(unittest.TestCase):
    def test_append_only_versions_and_reviews(self):
        bundle = json.loads((PKG / "examples" / "cases" / "valid_unreviewed.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            h = History(Path(tmp) / "h.jsonl")
            h.record_bundle(bundle)
            h.record_review("F1", "verified", "Reviewer A (sample)", "ok", bundle["sources"][0]["sha256"])
            with self.assertRaises(ValueError):
                h.record_review("F2", "verified", "", "no reviewer", "x")
            reviewed = h.apply_reviews(bundle)
            self.assertEqual(bundle["findings"][0]["review"], {"status": "unreviewed"})  # original untouched
            self.assertEqual(reviewed["findings"][0]["review"]["status"], "verified")
            self.assertEqual([e["version"] for e in h.entries()], [1, 2])
            self.assertTrue(h.chain_intact())
            lines = h.path.read_text(encoding="utf-8").splitlines()
            lines[0] = lines[0].replace("sample-alex-left-knee", "edited")
            h.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            self.assertFalse(h.chain_intact())


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "evidence_validation", *args], cwd=ROOT, capture_output=True,
                              text=True)

    def test_exit_codes(self):
        self.assertEqual(self.run_cli(str(PKG / "examples" / "cases" / "valid.json")).returncode, 0)
        self.assertEqual(self.run_cli(str(PKG / "examples" / "cases" / "invented_quotation.json")).returncode, 1)
        self.assertEqual(self.run_cli(str(PKG / "examples" / "cases" / "no_such_file.json")).returncode, 2)


class IntegrationTests(unittest.TestCase):
    def test_reader_to_validator_to_review(self):
        import contextlib
        import io

        from evidence_validation.integration_example import main

        with contextlib.redirect_stdout(io.StringIO()) as out:
            report = main()
        self.assertEqual(report["summary"]["findings"]["verified"], 5)
        self.assertIn("failed': 5", out.getvalue())  # the edited letter voids the verified results
        self.assertIn("chain intact: True", out.getvalue())


if __name__ == "__main__":
    unittest.main()
