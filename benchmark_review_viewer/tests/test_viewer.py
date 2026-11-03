"""Tests for the benchmark review viewer. Offline; fictional fixtures only.
Run from the repository root: python -m unittest discover -s benchmark_review_viewer/tests -t .
The browser test runs when Node and Playwright are installed and is skipped otherwise.
"""

import contextlib
import hashlib
import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from benchmark_review_viewer.__main__ import build, main
from benchmark_review_viewer.bundle import load
from benchmark_review_viewer.render import SCRIPT, embed_json, render
from benchmark_review_viewer.review import compare, entries, measures

PKG = Path(__file__).resolve().parent.parent
EX = PKG / "examples"
BUNDLES = EX / "bundles"
NOW = "2026-11-03T12:00:00+00:00"


def B(name):
    return load(BUNDLES / name)


def entry(bundle, item_id, status=None):
    found = [e for e in entries([bundle]) if e["item_id"] == item_id and (status is None or e["status"] == status)]
    return found[0]


def file_hashes():
    return {p: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in list(BUNDLES.glob("*.json")) + list((EX / "sources").glob("*"))}


class ResultTests(unittest.TestCase):
    def test_correct_and_incorrect_results(self):
        a, b = B("baseline_model_a.json"), B("baseline_model_b.json")
        self.assertEqual(entry(b, "Q03")["status"], "accepted")
        wrong = entry(a, "Q03", "rejected")
        self.assertEqual([s["text"] for s in wrong["output"]["segments"] if s["mark"]], ["0 to 100 degrees"])
        self.assertEqual([ln["line"] for ln in wrong["source"]["lines"] if ln["cited"]], [4])
        self.assertIn("after three repetitions", wrong["explanation"])

    def test_measures_are_separate(self):
        m = measures(B("baseline_model_a.json"))
        self.assertEqual(m["completion"]["display"], "15 of 16")  # Q07 truncated
        fa = m["factual_acceptance"]
        self.assertEqual((fa["numerator"], fa["denominator"], fa["rejected"], fa["omitted"], fa["not_reviewed"]),
                         (9, 14, 4, 1, 2))
        self.assertEqual(m["reference_accuracy"]["display"], "8 of 10")
        self.assertEqual(m["time"]["run_seconds"], 21.0)
        self.assertIn("not factual acceptance", m["automatic_checks"]["note"])

    def test_valid_json_and_exact_quote_do_not_mean_correct(self):
        e = entry(B("baseline_model_a.json"), "Q08")
        self.assertEqual({c["check_id"]: c["result"] for c in e["auto_checks"]},
                         {"json_valid": "pass", "quote_exact": "pass"})
        self.assertEqual(e["status"], "rejected")
        m = measures(B("baseline_model_a.json"))
        self.assertGreater(m["automatic_checks"]["pass"], m["factual_acceptance"]["numerator"])

    def test_omitted_fact_points_to_source_without_a_quotation(self):
        e = entry(B("baseline_model_a.json"), "Q05", "omitted")
        self.assertIsNone(e["actual"])
        self.assertEqual(e["output"]["status"], "omission")
        self.assertFalse(any(s["mark"] for s in e["output"]["segments"]))
        self.assertEqual([ln["text"] for ln in e["source"]["lines"] if ln["cited"]],
                         ["After three repetitions, abduction was 0 to 100 degrees."])

    def test_truncated_output_stays_incomplete(self):
        e = entry(B("baseline_model_a.json"), "Q07")
        self.assertEqual(e["completion"], "truncated")
        self.assertEqual("".join(s["text"] for s in e["output"]["segments"]), '{"answer": "naproxen 500 mg tw')
        diag = measures(B("diagnostic_three_records.json"))
        self.assertEqual(diag["completion"]["display"], "2 of 3")  # R3 timed out

    def test_missing_reviews_stay_not_reviewed(self):
        a = B("baseline_model_a.json")
        self.assertEqual(entry(a, "Q09")["status"], "not_reviewed")
        self.assertIsNone(entry(a, "Q09")["reviewer"])
        self.assertEqual(entry(a, "Q16", "not_reviewed")["status"], "not_reviewed")  # reviewed item, fact undecided
        self.assertEqual(measures(B("baseline_model_b.json"))["factual_acceptance"]["not_reviewed"], 1)


class ReferenceTests(unittest.TestCase):
    def test_invalid_references_and_sources_are_reported(self):
        b = B("broken_references.json")
        codes = {p.code for p in b.problems}
        self.assertTrue({"source_missing", "source_hash_stale", "reference_broken", "raw_output_hash_mismatch",
                         "omission_with_quotation", "quotation_not_in_output", "scope_item_count_mismatch"} <= codes)
        self.assertEqual(entry(b, "Q01")["source"]["status"], "reference_broken")
        self.assertEqual([e for e in entries([b]) if e["item_id"] == "Q01"][0]["source"]["lines"], [])

    def test_clean_bundles_have_no_problems(self):
        for name in ("baseline_model_a.json", "baseline_model_b.json", "baseline_model_a_old_task.json",
                     "diagnostic_three_records.json", "software_tests.json"):
            self.assertEqual([p.to_dict() for p in B(name).problems], [], name)


class ScopeTests(unittest.TestCase):
    def test_incompatible_scopes_are_not_compared_or_pooled(self):
        all_b = [load(p) for p in sorted(BUNDLES.glob("*.json"))]
        result = compare(all_b)
        for g in result["groups"]:
            self.assertEqual(len({r["scope_kind"] for r in g["runs"]}), 1)
        baseline = next(g for g in result["groups"] if g["task_version"] == "2026.10" and len(g["runs"]) == 2)
        self.assertEqual({r["run_id"] for r in baseline["runs"]}, {"baseline-A-001", "baseline-B-001"})
        reasons = " ".join(r for n in result["not_compared"] for r in n["reasons"])
        self.assertIn("different task versions (2026.10 vs 2026.09)", reasons)
        self.assertIn("their denominators are never combined", reasons)

    def test_each_scope_keeps_its_own_denominators(self):
        self.assertEqual(measures(B("baseline_model_a.json"))["completion"]["denominator"], 16)
        self.assertEqual(measures(B("diagnostic_three_records.json"))["completion"]["denominator"], 3)
        soft = measures(B("software_tests.json"))
        self.assertEqual((soft["completion"]["display"], soft["tests_passed"]["display"], soft["skipped"]),
                         ("5 of 6", "3 of 5", 1))
        self.assertNotIn("factual_acceptance", soft)


class InputPreservationTests(unittest.TestCase):
    def test_inputs_are_never_changed(self):
        before = file_hashes()
        with tempfile.TemporaryDirectory() as tmp:
            build([str(p) for p in sorted(BUNDLES.glob("*.json"))], str(Path(tmp) / "r.html"), NOW)
            with contextlib.redirect_stdout(io.StringIO()):
                main(["check", str(BUNDLES / "broken_references.json")])
        self.assertEqual(file_hashes(), before)

    def test_bundle_file_hash_is_reported(self):
        b = B("baseline_model_a.json")
        self.assertEqual(b.file_sha256, hashlib.sha256((BUNDLES / "baseline_model_a.json").read_bytes()).hexdigest())

    def test_only_explicit_files_are_imported(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                build([str(BUNDLES)], str(Path(tmp) / "r.html"))
            copy = Path(tmp) / "a.json"
            shutil.copy(BUNDLES / "software_tests.json", copy)
            with self.assertRaises(SystemExit):
                build([str(copy)], str(copy))  # would overwrite the input

    def test_fixtures_and_demo_are_reproducible(self):
        from benchmark_review_viewer.examples import make_fixtures

        before = {p.name: p.read_bytes() for p in BUNDLES.glob("*.json")}
        demo = (EX / "demo_report.html").read_bytes()
        with contextlib.redirect_stdout(io.StringIO()):
            make_fixtures.main()
        self.assertEqual({p.name: p.read_bytes() for p in BUNDLES.glob("*.json")}, before)
        self.assertEqual((EX / "demo_report.html").read_bytes(), demo)


class PortabilityTests(unittest.TestCase):
    def test_report_is_the_same_from_any_folder_and_embeds_no_local_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            for sub in ("bundles", "sources"):
                shutil.copytree(EX / sub, Path(tmp) / sub)
            names = [p.name for p in sorted(BUNDLES.glob("*.json"))]
            order = ["baseline_model_a.json", "baseline_model_b.json", "baseline_model_a_old_task.json",
                     "diagnostic_three_records.json", "software_tests.json", "broken_references.json"]
            self.assertEqual(sorted(order), names)
            html = render([load(Path(tmp) / "bundles" / n) for n in order], NOW)
        self.assertEqual(html.encode("utf-8"), (EX / "demo_report.html").read_bytes())
        for local in (str(PKG.parent), tmp, "/home/", "/tmp/", "C:\\\\Users"):
            self.assertNotIn(local, html)


class SafetyTests(unittest.TestCase):
    def test_script_like_text_is_escaped_in_the_page(self):
        html = render([B("baseline_model_a.json")], NOW)
        self.assertNotIn("<script>window.__pwned", html)
        self.assertNotIn("<img src=x", html)
        self.assertIn("\\u003cscript\\u003ewindow.__pwned", html)
        self.assertEqual(len(re.findall(r"<script", html)), 2)  # the data block and the viewer's own script
        self.assertEqual(json.loads(embed_json({"t": "</script><b>&"}))["t"], "</script><b>&")

    def test_content_security_policy_blocks_network_and_other_scripts(self):
        html = render([B("software_tests.json")], NOW)
        csp = re.search(r'Content-Security-Policy" content="([^"]+)"', html).group(1)
        for part in ("default-src 'none'", "connect-src 'none'", "img-src 'none'", "form-action 'none'"):
            self.assertIn(part, csp)
        self.assertIn("script-src 'sha256-", csp)
        self.assertNotIn("unsafe-inline", csp)

    def test_viewer_script_never_parses_html_or_calls_out(self):
        for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "Function(",
                       "fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "localStorage", "import("):
            self.assertNotIn(banned, SCRIPT, banned)


class SchemaTests(unittest.TestCase):
    def conforms(self, value, schema, path="$"):
        errors, t = [], schema.get("type")
        if t:
            names = t if isinstance(t, list) else [t]
            py = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float),
                  "boolean": bool, "null": type(None)}
            if not any(isinstance(value, py[n]) and not (n in ("integer", "number") and isinstance(value, bool))
                       for n in names):
                return [f"{path}: expected {t}"]
        if "const" in schema and value != schema["const"]:
            errors.append(f"{path}: const")
        if "enum" in schema and value not in schema["enum"]:
            errors.append(f"{path}: {value!r} not in enum")
        if isinstance(value, dict):
            errors += [f"{path}: missing {k}" for k in schema.get("required", []) if k not in value]
            for k, sub in schema.get("properties", {}).items():
                if k in value:
                    errors += self.conforms(value[k], sub, f"{path}.{k}")
        if isinstance(value, list) and "items" in schema:
            for i, v in enumerate(value):
                errors += self.conforms(v, schema["items"], f"{path}[{i}]")
        return errors

    def test_fixtures_conform_to_the_documented_schema(self):
        schema = json.loads((PKG / "schema" / "bundle.schema.json").read_text(encoding="utf-8"))
        for path in BUNDLES.glob("*.json"):
            self.assertEqual(self.conforms(json.loads(path.read_text(encoding="utf-8")), schema), [], path.name)


class BrowserTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_viewer_in_a_real_browser(self):
        probe = subprocess.run(["node", "-e", "require('playwright')"], capture_output=True)
        if probe.returncode:
            self.skipTest("Playwright for Node is not installed")
        r = subprocess.run(["node", str(PKG / "tests" / "browser_check.js"), str(EX / "demo_report.html")],
                           capture_output=True, text=True, timeout=180)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertTrue(out["arrow_moves_selection"] and out["focused_is_option"] and out["slash_focuses_search"])
        self.assertTrue(all(out["incorrect"][k] for k in ("shows_source_line_4", "explanation")))
        self.assertEqual(out["incorrect"]["highlighted_output"], "0 to 100 degrees")
        self.assertTrue(all(out["correct"].values()))
        self.assertEqual((out["omission"]["note"], out["omission"]["marks"], out["omission"]["source_line_6"]),
                         (True, 0, True))
        self.assertTrue(all(out["truncated"].values()) and all(out["not_reviewed"].values()))
        self.assertTrue(all(out["valid_json_not_correct"].values()))
        self.assertEqual(out["script_text"], {"shown_as_text": True, "executed": False, "img_elements": 0})
        self.assertEqual(len(out["import_report"]), 6)
        self.assertTrue(out["broken_reference_panel"] and out["not_compared"])
        self.assertFalse(out["narrow"]["page_scrolls_sideways"])
        self.assertEqual((out["network_requests"], out["file_requests"], out["errors"]), (0, 1, []))


if __name__ == "__main__":
    unittest.main()
