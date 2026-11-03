"""Acceptance tests for the requirements catalog. Offline; fictional fixtures only.
Run from the repository root: python -m unittest discover -s requirements_catalog/tests -t .
"""

import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from requirements_catalog.adapters.evidence_validation import to_validation_fragment
from requirements_catalog.catalog import Catalog, CatalogError, import_inventory
from requirements_catalog.examples import build_examples
from requirements_catalog.inventory_vaclaims import from_citations
from requirements_catalog.model import dump, sha256
from requirements_catalog.reviews import (HmacReviewerRegistry, draft_decision, payload, proposal_states, propose,
                                          record_decision)
from requirements_catalog.schemas import make_schemas
from requirements_catalog.views import definitions, diff, item_status, ledger_entries

PKG = Path(__file__).resolve().parent.parent
EX = PKG / "examples"
REPO = PKG.parent
NOW = "2026-11-03T00:00:00+00:00"
EXAM = {"condition": "left knee", "pathway": "increased_rating", "document_type": "va_exam",
        "assessment_scope": "examination"}
NOTE = {"condition": "left knee", "pathway": "increased_rating", "document_type": "treatment_note",
        "assessment_scope": "treatment"}


def fixture(name):
    return json.loads((EX / name).read_text(encoding="utf-8"))


def issues(snapshot, **where):
    return {e["issue"] for e in ledger_entries(snapshot) if all(e.get(k) == v for k, v in where.items())}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "catalog"
        self.cat = Catalog.init(self.dir, "test-catalog", NOW)
        self.reg = HmacReviewerRegistry.from_file(EX / "reviewers.example.json")

    def tearDown(self):
        self.tmp.cleanup()

    def load_v1(self):
        return import_inventory(self.cat, fixture("inventory_v1.json"), NOW)

    def signed(self, proposal_id, decision="approve", reviewer="reviewer-a (sample)", snapshot=None):
        d = draft_decision(snapshot or self.cat.load(), proposal_id, decision, "Checked (sample).", reviewer,
                           "2026-11-03")
        d["signature"] = self.reg.sign(reviewer, payload(d))
        return d


class LosslessImportTests(Base):
    def test_every_entry_is_kept_exactly(self):
        inv = fixture("inventory_v1.json")
        snap, report = self.load_v1()
        self.assertEqual(snap["inventories"][0]["document"], inv)  # stored exactly as supplied
        defs = definitions(snap)
        traced = sorted((o["entry_index"], json.dumps(o["entry"], sort_keys=True))
                        for item in defs["items"] for o in item["origins"])
        expected = sorted((n, json.dumps(e, sort_keys=True)) for n, e in enumerate(inv["entries"]))
        self.assertEqual(traced, expected)  # every entry, including duplicates, traces back unchanged
        auto = next(i for i in defs["items"] if i["item_id"].startswith("auto-"))
        self.assertEqual(auto["origins"][0]["entry"]["legacy_note"], "kept exactly as supplied")
        self.assertEqual(report["entries"], len(inv["entries"]))

    def test_generated_ids_are_stable(self):
        a = self.load_v1()[0]
        other = Catalog.init(Path(self.tmp.name) / "other", "other", NOW)
        b = import_inventory(other, fixture("inventory_v1.json"), NOW)[0]
        self.assertEqual(sorted(a["items"]), sorted(b["items"]))
        self.assertTrue(any(i.startswith("auto-") for i in a["items"]))
        self.assertIn("id_generated", issues(a, item_id=next(i for i in a["items"] if i.startswith("auto-"))))

    def test_bad_inventory_is_refused_not_guessed(self):
        with self.assertRaises(CatalogError):
            import_inventory(self.cat, {"inventory_id": "x", "entries": []}, NOW)
        with self.assertRaises(CatalogError):
            import_inventory(self.cat, {"inventory_format": "requirements-inventory/1.0", "entries": []}, NOW)


class DuplicateAndConflictTests(Base):
    def test_duplicates_and_conflicts_are_kept_and_reported(self):
        snap, report = self.load_v1()
        dup = snap["items"]["knee-rom-initial"]
        self.assertEqual((len(dup["origins"]), len(dup["variants"])), (2, 1))
        self.assertIn("duplicate_entry", issues(snap, item_id="knee-rom-initial"))
        conflict = snap["items"]["knee-instability"]
        self.assertEqual(len(conflict["variants"]), 2)
        self.assertEqual({v["requirement"] for v in conflict["variants"]},
                         {"Record instability testing.", "Record instability testing and the tests used."})
        self.assertIn("id_conflict", issues(snap, item_id="knee-instability"))
        self.assertIn("knee-instability", report["conflicting_ids"])

    def test_conflict_across_inventories(self):
        self.load_v1()
        snap, _ = import_inventory(self.cat, fixture("other_inventory.json"), NOW)
        self.assertEqual(len(snap["items"]["knee-pain-notes"]["variants"]), 2)
        self.assertIn("id_conflict", issues(snap, item_id="knee-pain-notes"))
        self.assertIn("source_conflict", issues(snap, source_id="SRC-RULE-1"))
        self.assertEqual(len(snap["sources"]["SRC-RULE-1"]["variants"]), 2)


class UnresolvedTests(Base):
    def test_missing_dates_explanations_and_references_stay_visible(self):
        snap, _ = self.load_v1()
        self.assertTrue({"source_dates_unresolved", "source_hash_missing", "source_currency_unresolved",
                         "historical_applicability_unresolved"} <= issues(snap, source_id="SRC-REG-4.59"))
        self.assertIsNone(snap["sources"]["SRC-REG-4.59"]["record"]["revision_date"])  # not invented
        self.assertIn("explanation_missing", issues(snap, item_id="knee-flare-estimate"))
        self.assertIn("cross_reference_unresolved", issues(snap, item_id="knee-flare-estimate"))
        self.assertIn("knee-flare-estimate", snap["items"])  # still present
        self.assertIn("applicability_pending", issues(snap, item_id="tinnitus-onset"))

    def test_unsupported_mappings_are_reported(self):
        snap, _ = self.load_v1()
        frag = to_validation_fragment(snap, EXAM)
        rep = next(r for r in frag["report"]["unsupported_mappings"] if r["item_id"] == "knee-rom-repetitive")
        self.assertIn("evidence_expectation.minimum_repetitions", rep["fields"])
        self.assertIn("document_types", rep["fields"])
        entry = next(c for c in frag["fragment"]["checklist"] if c["item_id"] == "knee-rom-repetitive")
        self.assertNotIn("minimum_repetitions", entry["requires"])
        self.assertTrue(frag["compatibility"].startswith("unreviewed"))

    def test_authority_inventory_import_leaves_unknowns_unresolved(self):
        citations = {"citations": [
            {"kind": "regulation", "cite": "9.99(z)", "modules": ["sample"], "status": "resolves",
             "heading": "Sample heading (fictional)", "holding": "", "text": ""},
            {"kind": "case", "cite": "Sample v. Example, 1 Vet. App. 1 (2000)", "modules": ["sample"],
             "status": "unverified", "heading": "", "holding": "Fictional holding.", "text": ""}]}
        snap, _ = import_inventory(self.cat, from_citations(citations), NOW)
        reg, case = snap["sources"]["38-CFR-9.99(z)"], snap["sources"]["case-Sample-v.-Example"]
        self.assertIsNone(reg["record"]["url"])
        self.assertIsNone(reg["record"]["revision_date"])
        self.assertIn("source_type_unsupported", issues(snap, source_id="case-Sample-v.-Example"))
        self.assertEqual(case["record"]["source_type"], "case_law")
        self.assertIn("requirement_text_missing", issues(snap, item_id="authority:9.99(z)"))


class ScopeTests(Base):
    def test_exam_requirement_is_not_required_in_a_treatment_note(self):
        snap, _ = self.load_v1()
        exam, note = to_validation_fragment(snap, EXAM), to_validation_fragment(snap, NOTE)
        self.assertIn("knee-rom-repetitive", exam["fragment"]["required_items"])
        self.assertNotIn("knee-rom-repetitive", note["fragment"]["required_items"])
        self.assertIn("knee-rom-repetitive", [r["item_id"] for r in note["report"]["out_of_scope"]])
        self.assertIn("knee-pain-notes", note["fragment"]["required_items"])
        self.assertNotIn("knee-pain-notes", exam["fragment"]["required_items"])

    def test_condition_differences(self):
        snap, _ = self.load_v1()
        self.assertNotIn("tinnitus-onset", to_validation_fragment(snap, EXAM)["fragment"]["required_items"])
        tinnitus = to_validation_fragment(snap, {"condition": "tinnitus", "document_type": "va_exam",
                                                 "assessment_scope": "examination"})
        self.assertIn("tinnitus-onset", tinnitus["fragment"]["required_items"])
        self.assertNotIn("knee-rom-initial", tinnitus["fragment"]["required_items"])

    def test_uncertain_applicability_stays_required_and_pending(self):
        snap, _ = self.load_v1()
        frag = to_validation_fragment(snap, {"condition": "tinnitus", "document_type": "va_exam",
                                             "assessment_scope": "examination", "pathway": "initial"})
        self.assertIn("tinnitus-onset", frag["fragment"]["required_items"])
        entry = next(c for c in frag["fragment"]["checklist"] if c["item_id"] == "tinnitus-onset")
        self.assertEqual(entry["status"], "review_pending")
        self.assertIn("tinnitus-onset", [r["item_id"] for r in frag["report"]["applicability_pending"]])


class ExclusionTests(Base):
    def setUp(self):
        super().setUp()
        self.load_v1()
        self.snap, self.p = propose(self.cat, "knee-instability", "not_applicable", "Sample reason.",
                                    "proposer-1 (sample)", now=NOW)

    def test_pending_until_reviewed(self):
        self.assertEqual(item_status(self.snap, "knee-instability")[0], "pending_review")
        self.assertIn("proposal_pending", issues(self.snap, item_id="knee-instability"))
        self.assertEqual(self.snap["proposals"][0]["original_item"]["item_id"], "knee-instability")

    def test_flag_alone_is_refused_and_recorded(self):
        snap, problems = record_decision(self.cat, {"proposal_id": self.p["proposal_id"], "approved": True},
                                         self.reg, NOW)
        self.assertTrue(any("signature does not verify" in p for p in problems))
        self.assertEqual(len(snap["decision_attempts"]), 1)
        self.assertEqual(item_status(snap, "knee-instability")[0], "pending_review")

    def test_self_review_wrong_version_and_tampering_are_refused(self):
        _, problems = record_decision(self.cat, self.signed(self.p["proposal_id"], reviewer="proposer-1 (sample)"),
                                      self.reg, NOW)
        self.assertTrue(any("independent" in p for p in problems))
        d = self.signed(self.p["proposal_id"])
        d["catalog_version"] -= 1
        d["signature"] = self.reg.sign(d["reviewer_ref"], payload(d))
        _, problems = record_decision(self.cat, d, self.reg, NOW)
        self.assertTrue(any("catalog version" in p for p in problems))
        d = self.signed(self.p["proposal_id"])
        d["reason"] = "Changed after signing."
        _, problems = record_decision(self.cat, d, self.reg, NOW)
        self.assertTrue(any("signature does not verify" in p for p in problems))

    def test_valid_review_excludes_with_full_history(self):
        snap, problems = record_decision(self.cat, self.signed(self.p["proposal_id"]), self.reg, NOW)
        self.assertEqual(problems, [])
        self.assertEqual(item_status(snap, "knee-instability")[0], "not_applicable")
        self.assertIn("knee-instability", snap["items"])  # the original item is kept
        frag = to_validation_fragment(snap, EXAM)
        entry = next(c for c in frag["fragment"]["checklist"] if c["item_id"] == "knee-instability")
        self.assertEqual(entry["status"], "not_applicable")
        self.assertEqual(entry["decision"]["reviewer"], "reviewer-a (sample)")
        self.assertTrue(entry["decision"]["independent"])
        self.assertIn("knee-instability", frag["fragment"]["required_items"])


class StaleReviewAndVersionTests(Base):
    def test_change_after_review_requires_renewal(self):
        self.load_v1()
        _, p = propose(self.cat, "knee-rom-repetitive", "omit", "Sample.", "proposer-1 (sample)", now=NOW)
        reviewed, problems = record_decision(self.cat, self.signed(p["proposal_id"]), self.reg, NOW)
        self.assertEqual((problems, proposal_states(reviewed)[p["proposal_id"]]["state"]), ([], "approved"))
        updated, report = import_inventory(self.cat, fixture("inventory_v2.json"), NOW)
        self.assertEqual(proposal_states(updated)[p["proposal_id"]]["state"], "review_stale")
        self.assertEqual(item_status(updated, "knee-rom-repetitive")[0], "pending_review")
        self.assertEqual(diff(reviewed, updated)["reviews_needing_renewal"], [p["proposal_id"]])
        self.assertIn("review_stale", issues(updated, item_id="knee-rom-repetitive"))

    def test_source_change_also_makes_review_stale(self):
        self.load_v1()
        _, p = propose(self.cat, "knee-flare-estimate", "omit", "Sample.", "proposer-1 (sample)", now=NOW)
        record_decision(self.cat, self.signed(p["proposal_id"]), self.reg, NOW)
        inv = fixture("inventory_v1.json")
        next(s for s in inv["sources"] if s["source_id"] == "SRC-REG-4.59")["effective_date"] = "2026-01-01"
        snap, _ = import_inventory(self.cat, inv, NOW)
        self.assertEqual(proposal_states(snap)[p["proposal_id"]]["state"], "review_stale")

    def test_versions_show_added_changed_superseded_and_retained(self):
        v1, _ = self.load_v1()
        v2, report = import_inventory(self.cat, fixture("inventory_v2.json"), NOW)
        d = diff(v1, v2)
        self.assertEqual(d["items_added"], ["knee-flare-estimate-2", "knee-rom-repeated-over-time"])
        self.assertIn("knee-rom-repetitive", d["items_changed"])
        self.assertEqual(d["items_superseded"], ["knee-flare-estimate"])
        self.assertEqual(d["items_no_longer_in_inventory"], ["tinnitus-onset"])
        self.assertEqual(d["sources_changed"], ["SRC-REG-4.59"])
        self.assertIn("tinnitus-onset", v2["items"])  # not deleted
        self.assertEqual(item_status(v2, "knee-flare-estimate")[0], "superseded")
        retained = next(i for i in definitions(v2)["items"] if i["item_id"] == "tinnitus-onset")
        self.assertEqual(retained["origins"][0]["entry"]["requirement"], "Record when ringing began.")


class SnapshotPreservationTests(Base):
    def test_prior_snapshots_are_never_rewritten(self):
        self.load_v1()
        files = {p.name: p.read_bytes() for p in (self.dir / "snapshots").glob("*.json")}
        import_inventory(self.cat, fixture("inventory_v2.json"), NOW)
        propose(self.cat, "knee-instability", "omit", "Sample.", "proposer-1 (sample)", now=NOW)
        for name, data in files.items():
            self.assertEqual((self.dir / "snapshots" / name).read_bytes(), data, name)
        self.assertEqual(self.cat.versions(), [1, 2, 3, 4])
        with self.assertRaises(FileExistsError):
            self.cat._write(self.cat.load(2))

    def test_altered_snapshot_is_detected(self):
        self.load_v1()
        path = self.dir / "snapshots" / "v0002.json"
        path.write_text(path.read_text(encoding="utf-8").replace("Initial range", "Changed range"), encoding="utf-8")
        with self.assertRaises(CatalogError):
            self.cat.load(2)


class ExportTests(unittest.TestCase):
    def test_exports_are_deterministic_and_match_the_committed_examples(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            import contextlib
            import io

            with contextlib.redirect_stdout(io.StringIO()):
                build_examples.main(Path(a))
                build_examples.main(Path(b))
            for sub in ("exports", "vaclaims_authorities", "catalog/snapshots"):
                names = sorted(p.relative_to(Path(a)) for p in (Path(a) / sub).rglob("*.json"))
                self.assertTrue(names, sub)
                for rel in names:
                    one, two = (Path(a) / rel).read_bytes(), (Path(b) / rel).read_bytes()
                    self.assertEqual(one, two, f"not deterministic: {rel}")
                    self.assertEqual(one, (EX / rel).read_bytes(), f"committed example out of date: {rel}")

    def test_ledger_and_definitions_are_separate_and_complete(self):
        defs = json.loads((EX / "exports" / "checklist_definitions.json").read_text(encoding="utf-8"))
        led = json.loads((EX / "exports" / "review_ledger.json").read_text(encoding="utf-8"))
        self.assertEqual(defs["snapshot_sha256"], led["snapshot_sha256"])
        self.assertEqual({p["state"] for p in led["proposals"]}, {"review_stale", "pending"})
        self.assertEqual(led["counts"]["decision_attempt_rejected"], 2)
        self.assertNotRegex(json.dumps(defs).lower() + json.dumps(led).lower(), r'"(?:score|strength|probability)"')


class SchemaTests(unittest.TestCase):
    def conforms(self, value, schema, path="$"):
        errors, t = [], schema.get("type")
        if t:
            names = t if isinstance(t, list) else [t]
            py = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float),
                  "boolean": bool, "null": type(None)}
            if not any(isinstance(value, py[n]) and not (n == "integer" and isinstance(value, bool)) for n in names):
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

    def test_schema_files_match_the_code(self):
        for name, make in make_schemas.SCHEMAS.items():
            self.assertEqual(json.loads((PKG / "schemas" / name).read_text(encoding="utf-8")), make(), name)

    def test_fixtures_and_exports_conform(self):
        for name in ("inventory_v1.json", "inventory_v2.json", "other_inventory.json"):
            self.assertEqual(self.conforms(fixture(name), make_schemas.inventory()), [], name)
        out = EX / "exports"
        self.assertEqual(self.conforms(json.loads((out / "checklist_definitions.json").read_text()),
                                       make_schemas.definitions()), [])
        self.assertEqual(self.conforms(json.loads((out / "review_ledger.json").read_text()), make_schemas.ledger()),
                         [])
        for path in out.glob("validation_fragment_*.json"):
            self.assertEqual(self.conforms(json.loads(path.read_text()), make_schemas.fragment()), [], path.name)


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "requirements_catalog", *args], cwd=REPO, capture_output=True,
                              text=True)

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, keys = str(Path(tmp) / "cat"), str(EX / "reviewers.example.json")
            for args in (("init", d, "--catalog-id", "cli", "--now", NOW),
                         ("import", d, str(EX / "inventory_v1.json"), "--now", NOW),
                         ("propose", d, "knee-instability", "--kind", "omit", "--reason", "Sample.", "--by",
                          "proposer-1 (sample)", "--now", NOW),
                         ("draft-decision", d, "P0001", "--decision", "approve", "--reason", "Checked.",
                          "--reviewer", "reviewer-a (sample)", "--signed-at", "2026-11-03", "--out",
                          str(Path(tmp) / "decision.json")),
                         ("sign", str(Path(tmp) / "decision.json"), "--reviewers", keys),
                         ("decide", d, str(Path(tmp) / "decision.json"), "--reviewers", keys, "--now", NOW),
                         ("export", d, str(Path(tmp) / "out1")), ("export", d, str(Path(tmp) / "out2")),
                         ("adapt", d, "--condition", "left knee", "--document-type", "va_exam"),
                         ("diff", d, "2", "4"), ("show", d)):
                r = self.run_cli(*args)
                self.assertEqual(r.returncode, 0, (args[0], r.stdout, r.stderr))
            for name in ("checklist_definitions.json", "review_ledger.json"):
                self.assertEqual((Path(tmp) / "out1" / name).read_bytes(), (Path(tmp) / "out2" / name).read_bytes())
            led = json.loads((Path(tmp) / "out1" / "review_ledger.json").read_text())
            self.assertEqual(led["proposals"][0]["state"], "approved")
            r = self.run_cli("decide", d, str(Path(tmp) / "decision.json"), "--reviewers", keys)
            self.assertEqual(r.returncode, 1)  # replaying the same signed decision is refused
            self.assertIn("already approved", r.stdout)
            self.assertEqual(self.run_cli("show", str(Path(tmp) / "missing")).returncode, 2)


class EvidenceValidationShapeTests(unittest.TestCase):
    """Smoke check only: the fragment's checklist entries have the fields the candidate reads. This is not a claim
    of compatibility; Atlas reviews the interface."""

    @unittest.skipUnless(__import__("importlib").util.find_spec("evidence_validation"),
                         "evidence_validation candidate not present on this branch")
    def test_candidate_reads_the_fragment_without_structure_errors(self):
        from evidence_validation import validate

        frag = json.loads((EX / "exports" / "validation_fragment_va_exam.json").read_text())["fragment"]
        report = validate({"schema_version": "1.0", "sources": [], "findings": [], **copy.deepcopy(frag)})
        structural = {"checklist_status_missing", "item_id_invalid", "unsupported_schema_version"}
        self.assertFalse(structural & {p["code"] for p in report["problems"]})


class HashTests(unittest.TestCase):
    def test_canonical_hash_ignores_key_order(self):
        self.assertEqual(sha256({"a": 1, "b": [1, 2]}), sha256(json.loads('{"b": [1, 2], "a": 1}')))
        self.assertTrue(re.fullmatch(r"[0-9a-f]{64}", sha256(dump({"x": 1}).encode())))


if __name__ == "__main__":
    unittest.main()
