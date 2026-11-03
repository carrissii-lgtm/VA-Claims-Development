import re
import unittest
from datetime import date

from pathlib import Path

from vaclaims import bva, changes, claim, cp_prep, letter, nexus, review_options, schedule, statements
from vaclaims.cfr import clean, default_cfr, paragraph_paths, parse_citation
from vaclaims.evidence import Evidence, weigh, weigh_element
from vaclaims.ratings import Disability, combine, combine_pair, combined_rating
from vaclaims.service_connection import THEORIES, assess, find_presumptions, listed_conditions


class CitationTests(unittest.TestCase):
    def setUp(self):
        self.cfr = default_cfr()

    def test_parse_citation_forms(self):
        for text in ("3.310(b)", "§ 3.310(b)", "38 CFR 3.310(b)", "38 C.F.R. § 3.310(b)"):
            self.assertEqual(parse_citation(text), ("3.310", ["b"]))

    def test_quote_narrows_to_nested_paragraph(self):
        text = self.cfr.quote("3.159(c)(4)(i)")
        self.assertTrue(text.startswith("(4) Providing medical examinations"))
        self.assertIn("(C) Indicates that the claimed disability", text)
        self.assertNotIn("(ii) Paragraph (4)(i)(C)", text)

    def test_authority_notes_do_not_hide_paragraph_labels(self):
        paths = paragraph_paths(self.cfr.get("3.310").paragraphs)
        self.assertIn(["c"], paths)

    def test_missing_section_raises(self):
        with self.assertRaises(KeyError):
            self.cfr.get("3.99999")

    def test_search_reaches_rating_tables(self):
        self.assertIn("4.87", [s.number for s, _ in self.cfr.search("tinnitus", part=4)])


class CombinedRatingTests(unittest.TestCase):
    def test_formula_matches_every_cell_of_table_one(self):
        table = re.findall(r"<TABLE.*?</TABLE>", default_cfr().get("4.25").raw, re.S)[0]
        rows = [[clean(c) for c in re.findall(r"<T[DH][^>]*>(.*?)</T[DH]>", r, re.S)] for r in re.findall(r"<TR>(.*?)</TR>", table, re.S)]
        columns = [int(c) for c in rows[0][1:]]
        checked = 0
        for row in rows[1:]:
            if not row or not row[0].isdigit():
                continue
            for column, value in zip(columns, row[1:]):
                if value.isdigit():
                    self.assertEqual(combine_pair(int(row[0]), column), int(value), (row[0], column))
                    checked += 1
        self.assertGreater(checked, 600)

    def test_regulation_examples(self):
        self.assertEqual(combine([50, 30]), 70)  # § 4.25(a)
        self.assertEqual(combine([40, 20]), 50)  # § 4.25(a)
        self.assertEqual(combine([60, 30]), 70)  # 72 → 70

    def test_bilateral_factor_example(self):
        result = combined_rating([Disability(60), Disability(20), Disability(10, side="left", extremity="leg"),
                                  Disability(10, side="right", extremity="leg")])
        self.assertEqual(result.order_of_severity, [60, 21, 20])  # § 4.26 worked example
        self.assertEqual(result.combined_value, 74)
        self.assertEqual(result.final_rating, 70)

    def test_bilateral_requires_both_sides_compensable(self):
        result = combined_rating([Disability(10, side="left", extremity="arm"), Disability(0, side="right", extremity="arm")])
        self.assertIsNone(result.bilateral_value)

    def test_rejects_non_schedular_values(self):
        with self.assertRaises(ValueError):
            Disability(15)


class ScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.codes = schedule.build()

    def test_known_codes(self):
        knee = self.codes["5260"]
        self.assertEqual(knee.possible_ratings, [30, 20, 10, 0])
        self.assertEqual(self.codes["6260"].possible_ratings, [10])
        self.assertEqual(self.codes["5201"].criteria[0].ratings, {"Major": 40, "Minor": 30})

    def test_shared_formulas(self):
        self.assertIn("General Rating Formula for Mental Disorders", self.codes["9411"].formulas)
        self.assertEqual(self.codes["9411"].possible_ratings, [100, 70, 50, 30, 10, 0])
        self.assertTrue(self.codes["5237"].formulas[0].startswith("General Rating Formula for Diseases and Injuries of the Spine"))
        self.assertEqual(len(self.codes["5243"].formulas), 2)
        self.assertTrue(self.codes["6000"].formulas[0].startswith("General Rating Formula for Diseases of the Eye"))
        self.assertTrue(self.codes["7005"].formulas[0].upper().startswith("GENERAL RATING FORMULA FOR DISEASES OF THE HEART"))

    def test_nerve_codes_point_to_paralysis_scale(self):
        self.assertEqual(self.codes["8520"].full_title, "Sciatic nerve, paralysis of")
        self.assertEqual(self.codes["8620"].refers_to, ["8520"])
        self.assertEqual(self.codes["8720"].refers_to, ["8520"])

    def test_lists_of_alternatives_are_not_ranges(self):
        self.assertEqual(self.codes["5257"].instructions, [])

    def test_hearing_loss_is_flagged_as_image_only(self):
        self.assertIn("images", " ".join(self.codes["6100"].notes))

    def test_saved_json_round_trips(self):
        loaded = schedule.load()
        self.assertEqual(set(loaded), set(self.codes))
        self.assertEqual(loaded["5260"].possible_ratings, self.codes["5260"].possible_ratings)


class ServiceConnectionTests(unittest.TestCase):
    def test_every_citation_exists(self):
        cfr = default_cfr()
        for theory in THEORIES.values():
            for citation in (theory.citation, *theory.list_citations, *(e.citation for e in theory.elements)):
                self.assertTrue(cfr.exists(citation), f"{theory.key}: {citation}")

    def test_presumptive_lists(self):
        self.assertIn("Prostate cancer", listed_conditions("3.309(e)"))
        self.assertEqual(len(listed_conditions("3.309(f)")), 8)
        self.assertEqual([t.key for t, _ in find_presumptions("asthma")], ["particulate_matter"])

    def test_assess_reports_gaps(self):
        result = assess("direct", {})
        self.assertFalse(result.met)
        self.assertEqual({s.status for s in result.elements}, {"no evidence"})

    def test_assess_rejects_unknown_elements(self):
        with self.assertRaises(KeyError):
            assess("direct", {"stressor": []})


class EvidenceTests(unittest.TestCase):
    strong = {"competence": "strong", "factual_accuracy": "strong", "rationale": "strong", "certainty": "strong", "consistency": "strong"}

    def test_incompetent_evidence_has_no_weight(self):
        self.assertEqual(weigh(Evidence("lay diagnosis", "lay_statement", True, {"competence": "absent"})).weight, 0)

    def test_inaccurate_premise_has_no_weight(self):
        self.assertEqual(weigh(Evidence("opinion", "medical_opinion", True, {"factual_accuracy": "absent"})).weight, 0)

    def test_approximate_balance_favors_veteran(self):
        result = weigh_element([Evidence("pos", "medical_opinion", True, self.strong), Evidence("neg", "medical_opinion", False, self.strong)])
        self.assertEqual(result.outcome, "established")
        self.assertIn("3.102", result.explanation)

    def test_persuasive_unfavorable_evidence_defeats_element(self):
        weak = {**self.strong, "rationale": "weak", "certainty": "weak"}
        result = weigh_element([Evidence("pos", "medical_opinion", True, weak), Evidence("neg", "medical_opinion", False, self.strong)])
        self.assertEqual(result.outcome, "not established")

    def test_unrated_factors_are_reported(self):
        self.assertTrue(weigh(Evidence("opinion", "medical_opinion", True)).gaps)


class CorpusTests(unittest.TestCase):
    def test_both_corpus_formats_load(self):
        self.assertEqual(len(bva.load()), 75)
        self.assertGreater(len(bva.sentences("ReasoningSentence")), 900)

    def test_factor_examples(self):
        for factor in bva.FACTOR_PATTERNS:
            self.assertTrue(bva.factor_examples(factor, 1), factor)


class ChangeTrackingTests(unittest.TestCase):
    def test_detects_amended_section_and_affected_features(self):
        old = changes.snapshot(default_cfr())
        new = {"sections": dict(old["sections"])}
        new["sections"]["3.310"] = {**new["sections"]["3.310"], "sha256": "different"}
        del new["sections"]["4.26"]
        result = changes.diff(old, new)
        self.assertEqual(result.changed, ["3.310"])
        self.assertEqual(result.removed, ["4.26"])
        hit = changes.affected(result, changes.watched_citations())
        self.assertIn("secondary.causation_or_aggravation", hit["3.310"])
        self.assertIn("ratings.bilateral", hit["4.26"])


EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class NexusTests(unittest.TestCase):
    def test_checklist_items_cite_existing_regulations(self):
        cfr = default_cfr()
        for theory in nexus.ALL:
            for item in nexus.checklist(theory):
                for source in item.authority:
                    if source.startswith("38 C.F.R."):
                        self.assertTrue(cfr.exists(source.split("§ ")[1]), source)

    def test_theory_specific_items(self):
        keys = {i.key for i in nexus.checklist("secondary")}
        self.assertTrue({"causation_and_aggravation", "baseline"} <= keys)
        self.assertNotIn("dsm5", keys)
        self.assertIn("dsm5", {i.key for i in nexus.checklist("ptsd")})
        with self.assertRaises(KeyError):
            nexus.checklist("herbicide")

    def test_weak_draft_is_flagged(self):
        result = nexus.review((EXAMPLES / "nexus_letter_draft.txt").read_text(), "secondary")
        problems = {f.item.key: f.status for f in result.problems}
        self.assertEqual(problems["standard"], "missing")
        self.assertEqual(problems["no_speculation"], "weak")
        self.assertEqual(problems["causation_and_aggravation"], "missing")
        self.assertIsNone(result.favorable)

    def test_strong_letter_passes_and_quoted_negative_opinion_is_ignored(self):
        result = nexus.review((EXAMPLES / "nexus_letter_strong.txt").read_text(), "secondary")
        self.assertTrue(result.favorable)
        self.assertEqual([f.item.key for f in result.problems], ["baseline"])
        self.assertEqual(set(result.suggested_ratings.values()), {"strong"})

    def test_own_negative_conclusion_is_unfavorable(self):
        result = nexus.review("It is less likely than not that the condition was caused by service.", "direct")
        self.assertFalse(result.favorable)

    def test_credentials_are_case_sensitive(self):
        result = nexus.review("I do not agree.", "direct")
        self.assertEqual(result.findings[0].status, "missing")


class _FakeBlock:
    def __init__(self, text):
        self.type, self.text = "text", text


class _FakeResponse:
    def __init__(self, text, stop_reason="end_turn"):
        self.content, self.stop_reason = [_FakeBlock(text)], stop_reason


class _FakeClient:
    def __init__(self, text, stop_reason="end_turn"):
        self.calls = []
        response = _FakeResponse(text, stop_reason)
        client = self

        class _Messages:
            def create(self, **kwargs):
                client.calls.append(kwargs)
                return response

        self.beta = type("Beta", (), {"messages": _Messages()})()


class LetterTests(unittest.TestCase):
    def setUp(self):
        self.intake = letter.Intake.from_json(EXAMPLES / "nexus_intake_secondary.json")

    def test_template_leaves_medical_judgment_to_the_clinician(self):
        result = letter.draft(self.intake)
        self.assertTrue(result.text.startswith(letter.BANNER))
        open_items = " ".join(result.not_yet_met)
        for needed in ("credentials", "medical reasoning", "literature", "evidence against", "baseline"):
            self.assertIn(needed, open_items)
        self.assertNotIn("et al", nexus.PLACEHOLDER.sub("", result.text))

    def test_template_uses_only_intake_facts(self):
        text = letter.template_draft(self.intake)
        self.assertIn("AHI 24", text)
        self.assertIn("[DOCTOR: full name and credentials]", text)

    def test_missing_theory_fact_is_rejected(self):
        with self.assertRaises(ValueError):
            letter.Intake(theory="secondary", veteran_name="x", condition="y")

    def test_every_theory_drafts(self):
        facts = {"in_service_event": "a 2008 knee injury", "service_connected_condition": "PTSD",
                 "stressor": "a 2008 IED blast", "preexisting_condition": "asthma"}
        for theory in nexus.ALL:
            text = letter.template_draft(letter.Intake(theory=theory, veteran_name="x", condition="y", **facts))
            self.assertIsNotNone(nexus.review(text, theory))

    def test_ai_request_shape_and_banner(self):
        client = _FakeClient("Re: polished letter without the banner")
        text = letter.ai_draft(self.intake, client=client)
        call = client.calls[0]
        self.assertEqual(call["model"], "claude-opus-5-5")
        self.assertEqual(call["fallbacks"], "default")
        self.assertIn("server-side-fallback-2026-07-01", call["betas"])
        self.assertIn("Template draft to rewrite", call["messages"][0]["content"])
        self.assertTrue(text.startswith(letter.BANNER))

    def test_ai_invented_citation_is_flagged(self):
        text = letter.ai_draft(self.intake, client=_FakeClient(letter.BANNER + " Smith et al. (2019) showed this."))
        self.assertIn("Verify or delete every citation", text)

    def test_ai_refusal_raises(self):
        with self.assertRaises(letter.DraftRefused):
            letter.ai_draft(self.intake, client=_FakeClient("", stop_reason="refusal"))


class ReviewOptionTests(unittest.TestCase):
    def test_weak_evidence_points_to_supplemental_claim(self):
        situation = review_options.Situation("initial", date(2026, 3, 1), ["weak_medical_opinion"], today=date(2026, 11, 3))
        best = review_options.choose(situation)[0]
        self.assertEqual(best.key, "supplemental")
        self.assertEqual(best.form, "VA Form 20-0995")

    def test_record_error_points_to_higher_level_review(self):
        situation = review_options.Situation("initial", date(2026, 3, 1), ["law_misapplied"], today=date(2026, 11, 3))
        self.assertEqual(review_options.choose(situation)[0].key, "higher_level_review")

    def test_no_second_higher_level_review(self):
        situation = review_options.Situation("higher_level_review", date(2026, 3, 1), today=date(2026, 11, 3))
        self.assertNotIn("higher_level_review", [o.key for o in review_options.choose(situation)])

    def test_after_one_year_only_supplemental_remains_and_cue_is_suggested(self):
        situation = review_options.Situation("initial", date(2024, 1, 1), ["law_misapplied"], today=date(2026, 11, 3))
        available = [o.key for o in review_options.choose(situation) if o.available]
        self.assertEqual(available, ["supplemental"])
        self.assertIn("clear and unmistakable error", review_options.cue_hint(situation))

    def test_all_option_citations_exist(self):
        cfr = default_cfr()
        for lane in review_options.LANES.values():
            self.assertTrue(cfr.exists(lane["citation"]), lane["citation"])
        for cite in (*review_options.ONE_YEAR.values(), *review_options.CUE_EXCLUDED.values()):
            self.assertTrue(cfr.exists(cite), cite)

    def test_cue_screen(self):
        good = review_options.CueAllegation("wrong DC", "law_misapplied", True, True, True)
        self.assertTrue(review_options.cue_screen("initial", True, good).viable)
        self.assertFalse(review_options.cue_screen("initial", False, good).viable)
        weighing = review_options.CueAllegation("weighed wrong", "weighing", True, True, True)
        result = review_options.cue_screen("board", True, weighing)
        self.assertFalse(result.viable)
        self.assertIn("20.1403(d)(3)", " ".join(result.reasons))

    def test_point_in_time_law_starts_in_2017(self):
        with self.assertRaises(ValueError):
            review_options.law_at("3.310", date(2010, 1, 1))


class PrepTests(unittest.TestCase):
    def test_rule_sections_exist(self):
        cfr = default_cfr()
        for numbers in (*cp_prep.RULES_BY_SECTION.values(), cp_prep.GENERAL_RULES):
            for number in numbers:
                self.assertTrue(cfr.exists(number), number)

    def test_knee_sheet(self):
        sheet = cp_prep.prep_sheet("5260")
        self.assertEqual([r for r, _ in sheet.tiers], [30, 20, 10, 0])
        self.assertIn("Flexion, measured in degrees with a goniometer", sheet.measures)
        self.assertIn("4.59", [n for n, _, _ in sheet.rules])
        self.assertIn("flare-ups", " ".join(sheet.prep))

    def test_mental_and_skin_sheets(self):
        self.assertIn("4.126", [n for n, _, _ in cp_prep.prep_sheet("9411").rules])
        self.assertIn("Percent of the entire body and of exposed areas affected", cp_prep.prep_sheet("7806").measures)

    def test_code_without_criteria_explains_how_it_is_rated(self):
        text = cp_prep.markdown(cp_prep.prep_sheet("8620"))
        self.assertIn("How it is rated", text)
        self.assertIn("DC 8520", text)

    def test_unknown_code(self):
        with self.assertRaises(KeyError):
            cp_prep.prep_sheet("0000")


class ClaimPipelineTests(unittest.TestCase):
    def setUp(self):
        self.report = claim.run(claim.Claim.from_json(EXAMPLES / "claim_sleep_apnea.json"), today=date(2026, 11, 3))

    def test_weak_letter_feeds_the_assessment(self):
        statuses = {s.element.key: s.status for s in self.report.assessment.elements}
        self.assertEqual(statuses["causation_or_aggravation"], "not established")
        self.assertEqual(statuses["current_disability"], "established")

    def test_findings_become_review_problems(self):
        self.assertEqual(self.report.problems, ["missing_evidence", "weak_medical_opinion", "inadequate_exam"])
        self.assertEqual(self.report.options[0].key, "supplemental")

    def test_weak_letter_triggers_new_draft_and_next_steps(self):
        self.assertIsNotNone(self.report.letter_draft)
        steps = " ".join(self.report.next_steps)
        self.assertIn("nexus_draft.txt", steps)
        self.assertIn("by March 1, 2027", steps)

    def test_rating_outlook(self):
        self.assertEqual(self.report.current_combined, 50)
        self.assertIn((50, 80), self.report.outlook)

    def test_strong_letter_needs_no_new_draft(self):
        c = claim.Claim.from_json(EXAMPLES / "claim_sleep_apnea.json")
        c.nexus_letter = "nexus_letter_strong.txt"
        report = claim.run(c, today=date(2026, 11, 3))
        self.assertIsNone(report.letter_draft)
        self.assertNotIn("weak_medical_opinion", report.problems)

    def test_write_outputs(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            names = {p.name for p in claim.write(self.report, tmp)}
        self.assertEqual(names, {"report.md", "nexus_draft.txt", "nexus_checklist.md", "cp_prep.md"})


class StatementTests(unittest.TestCase):
    def setUp(self):
        self.intake = statements.StatementIntake.from_json(EXAMPLES / "statement_intake_spouse.json")
        self.text = statements.draft(self.intake)
        self.memo = statements.memo(self.intake, self.text)

    def test_regulation_quotes_match_the_text(self):
        cfr = default_cfr()
        for cite, text in statements.REGULATION_AUTHORITIES:
            for quoted in re.findall(r'"([^"]+)"', text):
                self.assertIn(quoted.rstrip(".,"), " ".join(cfr.quote(cite).split()), cite)

    def test_memo_has_authority_certification_and_no_identifiers(self):
        self.assertIn("Authority for considering this statement", self.memo)
        self.assertIn(statements.CERTIFICATION, self.memo)
        self.assertNotRegex(self.memo, r"\d{3}-\d{2}-\d{4}")
        self.assertEqual(statements.review(self.memo).problems, [])

    def test_uncertified_statement_is_not_counted(self):
        weighed = statements.weigh_statement(self.text, "current_disability")
        self.assertIsNone(weighed.evidence)
        self.assertIn("3.200(b)", weighed.reasons[0])
        self.assertIsNotNone(statements.weigh_statement(self.text, "current_disability", on_form=True).evidence)

    def test_competence_depends_on_the_element(self):
        lay = statements.weigh_statement(self.memo, "current_disability", record_onset="2015").weight
        medical = statements.weigh_statement(self.memo, "causation_or_aggravation", record_onset="2015").weight
        self.assertGreater(lay, medical)

    def test_date_mismatch_lowers_weight(self):
        match = statements.weigh_statement(self.memo, "current_disability", record_onset="2015")
        mismatch = statements.weigh_statement(self.memo, "current_disability", record_onset="2019")
        self.assertGreater(match.weight, mismatch.weight)
        self.assertEqual(mismatch.evidence.ratings["factual_accuracy"], "weak")

    def test_authority_years_do_not_count_as_observation_dates(self):
        bare = statements.memo(self.intake, "Claimed issue: x\n\nI saw him snore.\n")
        self.assertEqual(statements.weigh_statement(bare, "current_disability").evidence.ratings["contemporaneity"], "weak")

    def test_weak_statement_is_flagged(self):
        problems = {f.check.key for f in statements.review("He has PTSD caused by his service. He told me so.").problems}
        self.assertTrue({"no_medical_conclusions", "hearsay", "firsthand", "specifics", "certification"} <= problems)

    def test_veteran_form_rejects_witness(self):
        with self.assertRaises(ValueError):
            statements.StatementIntake(form="21-4138", author_name="a", veteran_name="b", claimed_issue="c",
                                       relationship="family_friend")


class PrivacyTests(unittest.TestCase):
    def test_no_identifiers_in_code_or_examples(self):
        root = Path(__file__).resolve().parent.parent
        ssn = re.compile(r"\b(?!999-99-9999)\d{3}-\d{2}-\d{4}\b")
        for folder in ("vaclaims", "examples", "tests"):
            for path in (root / folder).rglob("*"):
                if path.suffix in {".py", ".json", ".md", ".txt"}:
                    self.assertIsNone(ssn.search(path.read_text(encoding="utf-8")), path)

    def test_example_people_are_marked_as_samples(self):
        root = Path(__file__).resolve().parent.parent / "examples"
        for path in root.glob("*.json"):
            text = path.read_text(encoding="utf-8")
            for key in ("veteran_name", "author_name"):
                for name in re.findall(rf'"{key}":\s*"([^"]+)"', text):
                    self.assertIn("(sample)", name, path)


class LetterAndSpecialTests(unittest.TestCase):
    def test_reads_sample_letter(self):
        from vaclaims.decision_letter import read

        r = read((EXAMPLES / "decision_letter_sample.txt").read_text())
        self.assertEqual(r.decision_date, "March 1, 2026")
        self.assertEqual([(i.outcome, i.percent) for i in r.issues], [("denied", None), ("continued", 50)])
        self.assertEqual(len(r.favorable_findings), 2)
        self.assertEqual(set(r.problems), {"missing_evidence", "inadequate_exam"})

    def test_special_rating_screen(self):
        from vaclaims.ratings import Disability
        from vaclaims.special_ratings import Facts, screen

        names = lambda f: {(l.name.split(":")[0], l.status) for l in screen(f)}
        self.assertIn(("TDIU", "likely"), names(Facts([Disability(70), Disability(30)], unable_to_work=True)))
        self.assertIn(("TDIU (extraschedular)", "possible"), names(Facts([Disability(50)], unable_to_work=True)))
        self.assertIn(("SMC-K", "likely"), names(Facts([Disability(20)], losses=["loss_of_creative_organ"])))
        self.assertIn(("SMC-S", "possible"), names(Facts([Disability(100), Disability(60)])))

    def test_special_citations_exist(self):
        cfr = default_cfr()
        for cite in ("4.16(a)", "4.16(b)", "4.29", "4.30(a)", "3.321(b)(1)", "3.350(a)", "3.352(a)", "3.104(c)"):
            self.assertTrue(cfr.exists(cite), cite)


class DeadlineTests(unittest.TestCase):
    def test_effective_dates(self):
        from vaclaims.deadlines import effective_date

        within = effective_date(date(2025, 6, 1), separation=date(2025, 1, 15))
        self.assertEqual(within.estimate, date(2025, 1, 16))
        itf = effective_date(date(2026, 5, 1), separation=date(2020, 1, 1), intent_to_file=date(2025, 8, 1))
        self.assertEqual(itf.estimate, date(2025, 8, 1))
        late = effective_date(date(2026, 5, 1), separation=date(2020, 1, 1))
        self.assertEqual(late.estimate, date(2026, 5, 1))
        increase = effective_date(date(2026, 5, 1), entitlement_arose=date(2025, 9, 1), increase=True)
        self.assertEqual(increase.estimate, date(2025, 9, 1))

    def test_deadline_list_and_calendar(self):
        from vaclaims.deadlines import deadlines, ics

        items = deadlines(date(2026, 11, 3), intent_to_file=date(2026, 2, 1), decision_notice=date(2026, 3, 1),
                          board_evidence_nod=date(2026, 10, 1))
        self.assertEqual(items[0].due, date(2026, 12, 30))
        self.assertTrue(all(default_cfr().exists(i.citation) for i in items))
        self.assertEqual(ics(items).count("BEGIN:VEVENT"), len(items))


class DiscoveryTests(unittest.TestCase):
    def test_exposures_and_dates(self):
        from vaclaims.discovery import Service, discover

        keys = lambda h: {e.citation for e in discover(h)}
        self.assertEqual(keys([Service("Republic of Vietnam", date(1968, 1, 1), date(1968, 12, 31))]), {"3.307(a)(6)(iii)"})
        self.assertEqual(keys([Service("Vietnam", date(1980, 1, 1), date(1981, 1, 1))]), set())
        self.assertEqual(keys([Service("Korea", date(1969, 1, 1), date(1969, 6, 1), korean_dmz_unit=True)]), {"3.307(a)(6)(iv)"})
        self.assertEqual(keys([Service("Camp Lejeune", date(1980, 1, 1), date(1980, 1, 20))]), set())
        self.assertEqual(keys([Service("Camp Lejeune", date(1980, 1, 1), date(1980, 3, 1))]), {"3.307(a)(7)(iii)"})
        self.assertEqual(keys([Service("Iraq", date(2004, 1, 1), date(2004, 12, 31))]), {"3.317(e)(2)", "3.320(a)(5)(i)"})
        self.assertEqual(keys([Service("Afghanistan", date(2010, 1, 1), date(2010, 9, 1))]), {"3.320(a)(5)(ii)"})
        thailand = discover([Service("Thailand", date(1970, 1, 1), date(1970, 6, 1))])
        self.assertIn("verify", thailand[0].caution)

    def test_conditions_and_citations(self):
        from vaclaims.discovery import Service, discover

        vietnam = discover([Service("Vietnam", date(1968, 1, 1), date(1968, 6, 1))])[0]
        self.assertIn("Prostate cancer", vietnam.conditions)
        cfr = default_cfr()
        for cite in ("3.307(a)(6)(iii)", "3.307(a)(6)(iv)", "3.307(a)(6)(v)", "3.307(a)(7)(iii)", "3.317(e)(2)",
                     "3.320(a)(5)(i)", "3.320(a)(5)(ii)", "3.309(c)"):
            self.assertTrue(cfr.exists(cite), cite)
        for phrase in ("January 9, 1962, and ending on May 7, 1975", "April 1, 1968, and August 31, 1971",
                       "August 1, 1953, and ending on December 31, 1987"):
            self.assertIn(phrase, " ".join(cfr.quote("3.307(a)").split()))
        self.assertIn("on or after September 19, 2001", cfr.quote("3.320(a)(5)"))


class CaseLawTests(unittest.TestCase):
    def test_every_cited_case_is_listed(self):
        root = Path(__file__).resolve().parent.parent
        listed = (root / "CASE_LAW.md").read_text(encoding="utf-8")
        for path in (root / "vaclaims").glob("*.py"):
            for case in re.findall(r"\b([A-Z][A-Za-z-]+ v\. [A-Z][A-Za-z]+)\b", path.read_text(encoding="utf-8")):
                self.assertIn(case, listed, f"{case} in {path.name}")


class CitationListTests(unittest.TestCase):
    def test_lists_regulations_and_cases(self):
        import json

        from vaclaims.citations import collect, to_json

        items = collect()
        regs = {c.cite: c for c in items if c.kind == "regulation"}
        self.assertGreater(len(regs), 100)
        self.assertTrue(all(c.status == "resolves" for c in regs.values()))
        self.assertNotIn("1.1", regs)
        self.assertIn("ratings", regs["4.26"].modules)
        cases = {c.cite.split(",")[0]: c for c in items if c.kind == "case"}
        self.assertEqual(cases["Bloom v. West"].status, "not verified")
        self.assertEqual(cases["Buchanan v. Nicholson"].status, "verified")
        self.assertEqual(len(json.loads(to_json(items))["citations"]), len(items))


class ExamAndRebuttalTests(unittest.TestCase):
    def test_exam_defects(self):
        from vaclaims.exam_review import DEFECTS, review_exam

        keys = {d.key for d in review_exam((EXAMPLES / "exam_report_sample.txt").read_text(), "secondary")}
        self.assertEqual(keys, {"no_rationale", "lay_evidence_ignored", "aggravation_not_addressed"})
        joint = {d.key for d in review_exam("Flexion 90 degrees.", "direct", "4.71a")}
        self.assertTrue({"no_flare_up_estimate", "no_repetitive_use_or_pain"} <= joint)
        self.assertIn("speculation", {d.key for d in review_exam("An opinion cannot be provided without resort to speculation.")})
        cfr = default_cfr()
        for d in DEFECTS.values():
            for a in d.authority:
                if a.startswith("38 C.F.R."):
                    self.assertTrue(cfr.exists(a.split("§ ")[1]), a)

    def test_rebuttal_memo(self):
        from vaclaims.rebuttal import RebuttalInput, memo

        inp = RebuttalInput.from_json(EXAMPLES / "rebuttal_input_sample.json")
        text = memo(inp)
        self.assertIn("Favorable findings that bind VA", text)
        self.assertIn("page 14", text)
        self.assertIn("aggravation", text)
        self.assertNotIn("3.159(c)(4)(i)", text)
        inp.lane = "higher_level_review"
        hlr = memo(inp)
        self.assertIn("cannot consider new evidence", hlr)
        self.assertNotIn("Private nexus opinion", hlr.split("[WRITER: before submitting")[0])

    def test_exam_owed_and_surgery_points(self):
        from vaclaims.rebuttal import RebuttalInput, build

        inp = RebuttalInput.from_json(EXAMPLES / "rebuttal_input_sample.json")
        inp.exam_report, inp.in_service_surgery = None, True
        authorities = " ".join(a for p in build(inp)[1] for a in p.authority)
        self.assertIn("3.159(c)(4)(i)", authorities)
        self.assertIn("4.118", authorities)
        for cite in ("3.159(c)(4)(i)", "3.159(c)(2)", "3.2601(f)", "3.2601(g)", "3.2601(h)", "3.2601(i)", "4.118", "3.2501"):
            self.assertTrue(default_cfr().exists(cite), cite)


class IntakeTests(unittest.TestCase):
    def test_classifies_and_weighs_samples(self):
        from vaclaims.intake import intake

        cases = {"str_sample.txt": ("str", ["in_service"]), "exam_report_sample.txt": ("cp_exam", None),
                 "nexus_letter_strong.txt": ("nexus_opinion", ["causation_or_aggravation"]),
                 "statement_spouse_memo.txt": ("lay_statement", None), "decision_letter_sample.txt": ("decision_letter", [])}
        for name, (key, elements) in cases.items():
            theory = "direct" if name == "str_sample.txt" else "secondary"
            r = intake(EXAMPLES / name, theory, "2015")
            self.assertEqual(r.doc_type.key, key, name)
            if elements is not None:
                self.assertEqual(r.elements, elements, name)
        exam = intake(EXAMPLES / "exam_report_sample.txt", "secondary")
        self.assertFalse(exam.evidence.favorable)
        self.assertLess(exam.weight, intake(EXAMPLES / "nexus_letter_strong.txt", "secondary").weight)

    def test_doc_type_citations_exist(self):
        from vaclaims.intake import DOC_TYPES

        cfr = default_cfr()
        for t in DOC_TYPES:
            for cite in t.authority:
                self.assertTrue(cfr.exists(cite), cite)


class InventoryTests(unittest.TestCase):
    def test_inventory_from_samples(self):
        from vaclaims.inventory import from_files

        files = [EXAMPLES / n for n in ("exam_report_sample.txt", "nexus_letter_strong.txt", "statement_spouse_memo.txt")]
        rows = {r.key: r for r in from_files("secondary", files, "2015")}
        self.assertEqual(rows["causation_or_aggravation"].status, "established")
        self.assertEqual(rows["service_connected"].status, "no evidence")
        self.assertTrue(rows["service_connected"].requests)
        self.assertFalse(rows["causation_or_aggravation"].requests)

    def test_personal_assault_sources_and_citations(self):
        from vaclaims.inventory import SOURCES, from_files

        rows = {r.key: r for r in from_files("ptsd", [], personal_assault=True)}
        self.assertTrue(any("3.304(f)(5)" == c for _, _, c in rows["stressor"].requests))
        self.assertIn("pregnancy tests", default_cfr().quote("3.304(f)(5)").lower())
        for _, _, cite in SOURCES.values():
            self.assertTrue(default_cfr().exists(cite), cite)


class PackageTests(unittest.TestCase):
    def test_pre_submission_check_catches_problems(self):
        import tempfile

        from vaclaims.package import build, write

        docs = [EXAMPLES / n for n in ("nexus_letter_strong.txt", "statement_spouse_memo.txt", "nexus_draft_secondary.txt")]
        pkg = build(EXAMPLES / "claim_sleep_apnea.json", docs, records_release=True)
        failed = {c.item for c in pkg.checks if not c.passed}
        self.assertFalse(pkg.ready)
        self.assertTrue(any("nexus_draft_secondary.txt" in f and "DOCTOR" in f for f in failed))
        self.assertTrue(any("statement_spouse_memo.txt" in f and "WRITER" in f for f in failed))
        self.assertTrue(any("21-4142" in f for f, _ in pkg.forms))
        with tempfile.TemporaryDirectory() as tmp:
            names = {p.name for p in write(pkg, tmp)}
        self.assertEqual(names, {"evidence_index.md", "cover_memo.txt", "pre_submission_check.md"})


class ProtectionTests(unittest.TestCase):
    def test_protections_and_deadlines(self):
        from vaclaims.protection import RatedDisability, protections, reduction_deadlines

        p = protections([RatedDisability("PTSD", 50, date(2013, 1, 1), date(2013, 1, 1))], date(2026, 11, 3))[0]
        self.assertEqual({c for c in ("3.344(c)", "3.957") if any(c in s for s in p.status)}, {"3.344(c)", "3.957"})
        self.assertEqual(p.upcoming[0][:1], (date(2033, 1, 1),))
        deadlines = reduction_deadlines(date(2026, 11, 1))
        self.assertEqual([d for d, _, _ in deadlines], [date(2026, 12, 1), date(2026, 12, 31)])
        cfr = default_cfr()
        self.assertIn("within 30 days", cfr.quote("3.105(i)(1)"))
        self.assertIn("60 days", cfr.quote("3.105(e)"))
        for cite in ("3.344(c)", "3.957", "3.951(b)", "4.14", "4.68"):
            self.assertTrue(cfr.exists(cite), cite)

    def test_overlap_and_amputation(self):
        from vaclaims.protection import amputation_cap, overlap_flags

        self.assertEqual([f.codes for f in overlap_flags(["9411", "9434", "5260"])], [["9411", "9434"]])
        self.assertEqual(amputation_cap([30, 20], "5165"), (44, 40, True))
        self.assertIn("40 percent evaluation, diagnostic code 5165", " ".join(default_cfr().quote("4.68").split()))


class FailureToReportTests(unittest.TestCase):
    def test_prep_sheet_warns_about_missing_the_exam(self):
        sheet = cp_prep.prep_sheet("5260")
        self.assertTrue(any("3.655" in p for p in sheet.prep))
        text = " ".join(default_cfr().quote("3.655(b)").split())
        self.assertIn("rated based on the evidence of record", text)
        self.assertIn("the claim shall be denied", text)


class LetterAITests(unittest.TestCase):
    def test_ai_reading_is_checked_against_the_letter(self):
        import json

        from vaclaims.decision_letter import ai_read

        letter = (EXAMPLES / "decision_letter_sample.txt").read_text()
        reply = json.dumps({
            "decision_date": "March 1, 2026",
            "issues": [{"text": "Service connection for obstructive sleep apnea", "outcome": "denied", "percent": None}],
            "favorable_findings": ["We found that you have a current diagnosis of obstructive sleep apnea.",
                                   "We found that the veteran served in combat."],
            "reasons": ["The VA examiner did not address whether your sleep apnea was aggravated by your PTSD medication."],
            "problems": ["inadequate_exam", "made_up_problem"]})
        client = _FakeClient(reply)
        r = ai_read(letter, client=client)
        self.assertEqual(r.decision_date, "March 1, 2026")
        self.assertEqual(len(r.favorable_findings), 1)
        self.assertEqual(r.problems, ["inadequate_exam"])
        self.assertEqual(client.calls[0]["fallbacks"], "default")
        with self.assertRaises(RuntimeError):
            ai_read(letter, client=_FakeClient("", stop_reason="refusal"))


class HearingTests(unittest.TestCase):
    def test_tables_are_complete_and_consistent(self):
        from vaclaims.hearing import ROMAN, TABLE_VI, TABLE_VII, table_vi, table_via, table_vii

        self.assertTrue(all(len(TABLE_VII[r]) == 11 - ROMAN.index(r) for r in TABLE_VII))
        self.assertTrue(all(len(cells.split()) == 9 for _, cells in TABLE_VI))
        for disc in (95, 86, 80, 70, 62, 55, 47, 40, 20):
            numerals = [ROMAN.index(table_vi(p, disc)) for p in range(0, 110)]
            self.assertEqual(numerals, sorted(numerals), disc)
        self.assertEqual([table_vii("XI", "XI"), table_vii("I", "I"), table_vii("V", "II")], [100, 0, 10])
        self.assertEqual(table_via(60), "IV")

    def test_exceptional_patterns_and_unconnected_ear(self):
        from vaclaims.hearing import Ear, designate, rate

        flat = designate(Ear({1000: 60, 2000: 60, 3000: 65, 4000: 70}, 96))
        self.assertEqual(flat.numeral, "V")  # Table VIa (V) beats Table VI (II) under § 4.86(a)
        steep = designate(Ear({1000: 25, 2000: 70, 3000: 75, 4000: 80}, 76))
        self.assertEqual(steep.numeral, "VI")  # average 62.5 rounds to 63: Table VIa V, raised one under § 4.86(b)
        percent, steps = rate(Ear({1000: 70, 2000: 75, 3000: 80, 4000: 85}, 50), None)
        self.assertIn("assigned I", " ".join(steps))
        self.assertEqual(percent, 0)  # Table VII: IX in the poorer ear with I in the better ear is 0%
        for cite in ("4.85(b)", "4.85(c)", "4.85(d)", "4.85(e)", "4.85(f)", "4.86(a)", "4.86(b)"):
            self.assertTrue(default_cfr().exists(cite), cite)


class RebuttalSessionTests(unittest.TestCase):
    def setUp(self):
        from vaclaims.rebuttal import RebuttalInput
        from vaclaims.rebuttal_session import start

        self.session = start(RebuttalInput.from_json(EXAMPLES / "rebuttal_input_sample.json"))

    def test_only_confirmed_points_reach_the_memo(self):
        import json

        from vaclaims.rebuttal_session import call_tool

        s = self.session
        self.assertIn("error", json.loads(call_tool(s, "answer_question", {"id": "p1", "confirm": True})))
        call_tool(s, "answer_question", {"id": "p1", "confirm": True, "document": "Service treatment records",
                                         "page": "22", "shows": "knee surgery in 2008"})
        call_tool(s, "answer_question", {"id": "p2", "confirm": False})
        text = call_tool(s, "render_memo", {})
        self.assertIn("page 22", text)
        self.assertNotIn("duty-to-assist", text.split("[WRITER: before")[0])
        self.assertIn("Unanswered points left out", text)

    def test_user_points_are_matched_and_saved(self):
        import tempfile

        from vaclaims.rebuttal_session import Session, TOOLS, add_user_point, call_tool

        exam = add_user_point(self.session, "The examiner spent five minutes with me.")
        weighing = add_user_point(self.session, "They gave the VA opinion too much weight.")
        self.assertEqual((exam.kind, weighing.kind), ("exam:user", "weighing"))
        self.assertIn("20.1403(d)(3)", weighing.question)
        with tempfile.TemporaryDirectory() as tmp:
            path = self.session.save(Path(tmp) / "s.json")
            self.assertEqual(len(Session.load(path).candidates), len(self.session.candidates))
        self.assertEqual({t["name"] for t in TOOLS}, {"next_question", "answer_question", "add_user_point", "render_memo"})
        self.assertIn("error", call_tool(self.session, "no_such_tool", {}))


class ChatGPTTests(unittest.TestCase):
    def test_external_reading_is_verified(self):
        from vaclaims.decision_letter import verify_reading

        letter = (EXAMPLES / "decision_letter_sample.txt").read_text()
        r = verify_reading(letter, {"decision_date": "March 1, 2026",
                                    "favorable_findings": ["We found that you are service connected for posttraumatic "
                                                           "stress disorder.", "We found something not in the letter."],
                                    "reasons": [], "problems": ["missing_evidence", "invented"]})
        self.assertEqual(len(r.favorable_findings), 1)
        self.assertEqual(r.problems, ["missing_evidence"])

    def test_openai_tool_format(self):
        from vaclaims.rebuttal_session import TOOLS, openai_tools

        tools = openai_tools()
        self.assertEqual([t["function"]["name"] for t in tools], [t["name"] for t in TOOLS])
        self.assertTrue(all(t["type"] == "function" and "parameters" in t["function"] for t in tools))

    def test_prompts_match_the_code(self):
        from vaclaims.decision_letter import AI_SYSTEM
        from vaclaims.letter import BANNER, SYSTEM_PROMPT

        prompts = Path(__file__).resolve().parent.parent / "prompts"
        self.assertIn(AI_SYSTEM, (prompts / "decision_letter_reader.md").read_text())
        polish = (prompts / "nexus_letter_polish.md").read_text()
        self.assertIn(SYSTEM_PROMPT, polish)
        self.assertIn(BANNER, polish)
        self.assertIn("Never confirm a point on your own judgment", (prompts / "rebuttal_session.md").read_text())


class ArchitectureDocTests(unittest.TestCase):
    def test_every_regulation_cited_resolves(self):
        root = Path(__file__).resolve().parent.parent
        cfr = default_cfr()
        for name in ("docs/ARCHITECTURE.md", "ROADMAP.md"):
            text = (root / name).read_text(encoding="utf-8")
            for group in re.findall(r"§§? ((?:\d+\.\d+[a-z]?(?:\([a-z0-9]+\))*(?:, )?)+)", text):
                for cite in re.findall(r"\d+\.\d+[a-z]?(?:\([a-z0-9]+\))*", group):
                    self.assertTrue(cfr.exists(cite), f"{cite} in {name}")


class DiaryTests(unittest.TestCase):
    def test_summary_rates_and_criteria(self):
        from vaclaims.diary import Diary, criteria_view, markdown, summarize

        d = Diary.load(EXAMPLES / "diary_migraine_sample.json")
        s = summarize(d)
        self.assertEqual(s.episodes, 9)
        self.assertEqual(s.prostrating_per_month, 0.9)
        rows = {rating: rate for rating, _, rate in criteria_view(d, s)}
        self.assertIn("0.9 per month", rows[30])
        self.assertIsNone(rows[0])
        text = markdown(d)
        self.assertIn("they are not a rating", text)
        self.assertIn("3.200(b)", text)

    def test_incapacitating_weeks_and_bed_rest_note(self):
        from vaclaims.diary import Diary, Entry, markdown, summarize

        d = Diary("x (sample)", "6513")
        d.add(Entry("2026-01-01", "sinus infection", incapacitating=True, duration_hours=24 * 14))
        d.add(Entry("2026-12-31", "sinus infection", incapacitating=True, bed_rest_prescribed=True, duration_hours=24 * 7))
        s = summarize(d)
        self.assertEqual((s.incapacitating_per_year, s.incapacitating_with_bed_rest), (2.0, 1))
        self.assertIn("bed rest prescribed by a physician", markdown(d))
        with self.assertRaises(ValueError):
            d.add(Entry("not a date", "x"))


class StrengthTests(unittest.TestCase):
    def test_weakest_element_decides(self):
        from vaclaims.strength import measure

        weak = measure(EXAMPLES / "claim_sleep_apnea.json",
                       [EXAMPLES / "exam_report_sample.txt", EXAMPLES / "statement_spouse_memo.txt"], date(2026, 11, 3))
        strong = measure(EXAMPLES / "claim_sleep_apnea.json",
                         [EXAMPLES / "nexus_letter_strong.txt", EXAMPLES / "statement_spouse_memo.txt"], date(2026, 11, 3))
        self.assertEqual(weak.headline["granted"], "weak")
        self.assertEqual(strong.headline["granted"], "strong")
        meters = {m.key: m for m in weak.meters}
        self.assertEqual(meters["element:current_disability"].level, "strong")  # the exam's diagnosis still counts
        self.assertIn("medical opinion", meters["element:causation_or_aggravation"].next_step)
        self.assertEqual(meters["readiness"].level, "adequate")

    def test_no_win_percentage(self):
        from vaclaims.strength import markdown, measure

        text = markdown(measure(EXAMPLES / "claim_sleep_apnea.json", [], date(2026, 11, 3)))
        self.assertNotRegex(text, r"\d+% (?:chance|likely|probability)")
        self.assertIn("not a prediction", text)


class IncreaseAndTdiuStrengthTests(unittest.TestCase):
    def test_increase_meters(self):
        from vaclaims.strength import markdown, measure_file

        s = measure_file(EXAMPLES / "increase_sleep_apnea_sample.json", [], date(2026, 11, 3))
        meters = {m.key: m for m in s.meters}
        self.assertEqual(s.claim_type, "increased_rating")
        self.assertEqual(meters["element:worsening"].level, "strong")
        self.assertEqual(meters["element:criteria"].level, "strong")
        self.assertIn("50%", meters["element:criteria"].detail)
        self.assertEqual(meters["element:function"].level, "adequate")  # lay statement only
        self.assertEqual(meters["effective_date"].level, "strong")
        self.assertEqual(s.headline["worth"]["target_rating"], "50%")
        self.assertIn("not a prediction", markdown(s))

    def test_increase_without_evidence(self):
        from vaclaims.strength import measure_increase

        s = measure_increase({"diagnostic_code": "6847", "current_rating": 30}, date(2026, 11, 3))
        self.assertEqual(s.headline["granted"], "missing")
        self.assertEqual(s.headline["ready"], "adequate")  # last decision date missing

    def test_tdiu_meters(self):
        from vaclaims.strength import measure_file, measure_tdiu

        s = measure_file(EXAMPLES / "tdiu_sample.json", [], date(2026, 11, 3))
        meters = {m.key: m for m in s.meters}
        self.assertEqual(meters["element:percentage"].level, "weak")  # 50, 20, 10: no 40% plus 70% combined
        self.assertIn("4.16(b)", meters["element:percentage"].authority[0])
        self.assertEqual(meters["element:unemployability"].level, "strong")
        self.assertEqual(meters["element:employment_history"].level, "adequate")
        self.assertEqual(s.headline["granted"], "weak")  # capped below the percentages
        self.assertEqual(s.headline["ready"], "weak")  # 21-8940 not done
        met = measure_tdiu({"disabilities": [{"name": "x", "rating": 70}], "evidence": [
            {"kind": "medical_opinion", "shows": ["unemployability", "service_connected_cause"]},
            {"kind": "employer_statement", "shows": ["employment_history"]}], "forms": {"21-8940": True}})
        self.assertEqual(met.headline["granted"], "strong")

    def test_strength_citations_exist(self):
        from vaclaims.strength import measure_file

        cfr = default_cfr()
        for name in ("increase_sleep_apnea_sample.json", "tdiu_sample.json"):
            for m in measure_file(EXAMPLES / name, [], date(2026, 11, 3)).meters:
                for a in m.authority:
                    cfr.quote(a.removeprefix("38 C.F.R. § "))


class DecisionAuditTests(unittest.TestCase):
    def test_sample_letter(self):
        from vaclaims.decision_audit import from_files, markdown

        a = from_files(EXAMPLES / "decision_letter_sample.txt", EXAMPLES / "audit_context_sample.json",
                       date(2026, 11, 3))
        checks = {c.key: c for c in a.checks}
        self.assertEqual(checks["staged_ratings"].status, "problem")
        self.assertEqual(checks["lay_evidence"].status, "problem")
        self.assertIn("tinnitus", checks["all_decided"].detail)
        self.assertEqual(checks["benefit_of_doubt"].status, "check")
        self.assertEqual(checks["favorable_findings"].status, "ok")
        self.assertFalse(a.final)
        self.assertTrue(any(s.startswith("Higher-Level Review") for s in a.next_steps))
        self.assertIn("not legal advice", markdown(a))

    def test_clean_letter_and_final_decision(self):
        from vaclaims.decision_audit import audit

        letter = ("January 5, 2024\nWhat We Decided\nEvaluation of left knee strain is increased to 20 percent "
                  "effective March 1, 2023.\nEvidence considered: VA exam; treatment records.\nWe considered pain, "
                  "flare-ups, and functional loss. The disability picture more nearly approximates 20 percent; the "
                  "next higher evaluation requires flexion limited to 30 degrees. Giving you the benefit of the doubt, "
                  "we granted 20 percent. Your combined evaluation is 30 percent.\nReview options: Higher-Level "
                  "Review, Supplemental Claim, or Board Appeal.")
        a = audit(letter, {"ratings": [20, 10], "claim_date": "2023-03-01", "claimed": ["left knee"]},
                  date(2026, 11, 3))
        checks = {c.key: c.status for c in a.checks}
        for key in ("notice", "benefit_of_doubt", "higher_of_two", "functional_loss", "effective_date",
                    "combined_math", "all_decided"):
            self.assertEqual(checks[key], "ok", key)
        self.assertTrue(a.final)

    def test_final_decision_points_to_cue(self):
        from vaclaims.decision_audit import from_files

        a = from_files(EXAMPLES / "decision_letter_sample.txt", EXAMPLES / "audit_context_sample.json",
                       date(2027, 6, 1))
        self.assertTrue(any("Clear and unmistakable error" in s for s in a.next_steps))

    def test_citations_exist(self):
        from vaclaims.decision_audit import CUE_PATH, PATHS, audit

        cfr = default_cfr()
        for c in audit("", {}).checks:
            for cite in c.authority:
                if " v. " not in cite:
                    self.assertTrue(cfr.exists(cite), cite)
        for _, cite, _ in [*PATHS.values(), CUE_PATH]:
            self.assertTrue(cfr.exists(cite), cite)


class ChatToolsTests(unittest.TestCase):
    def test_tools_run_and_convert(self):
        import json

        from vaclaims.chat_tools import call_tool, openai_tools

        names = [t["function"]["name"] for t in openai_tools()]
        self.assertIn("audit_decision", names)
        self.assertIn("render_memo", names)  # rebuttal-session tools are included
        letter = (EXAMPLES / "decision_letter_sample.txt").read_text(encoding="utf-8")
        out = call_tool("audit_decision", {"letter_text": letter, "claimed": ["tinnitus"]}, date(2026, 11, 3))
        self.assertIn("Claimed but not decided: tinnitus", out)
        data = json.loads((EXAMPLES / "tdiu_sample.json").read_text(encoding="utf-8"))
        self.assertIn("Claim strength (tdiu)", call_tool("measure_strength", data, date(2026, 11, 3)))
        self.assertIn("error", call_tool("measure_strength", {"claim_type": "other"}))
        self.assertIn("error", call_tool("audit_decision", {}))

    def test_audit_links_to_review_options(self):
        from vaclaims.decision_audit import from_files

        a = from_files(EXAMPLES / "decision_letter_sample.txt", EXAMPLES / "audit_context_sample.json",
                       date(2026, 11, 3))
        self.assertIn("law_misapplied", a.review_problems)
        self.assertTrue(a.best_review.startswith("Higher-Level Review"))


class WhatIfAndSecondaryTests(unittest.TestCase):
    def test_whatif_orders_by_gain(self):
        from vaclaims.ratings import Disability
        from vaclaims.whatif import markdown, plan

        base, scenarios = plan([Disability(50), Disability(30), Disability(10)], {"sleep apnea": Disability(50)},
                               {1: 50})
        self.assertEqual((base.combined, base.combined_value), (70, 69))
        self.assertEqual(scenarios[0].label, "all of the above")
        gains = {s.label: s.gain for s in scenarios}
        self.assertEqual(gains["add sleep apnea at 50%"], 20)
        self.assertEqual(gains["raise rating #2 from 30% to 50%"], 10)
        self.assertIn("6 more point(s)", markdown(base, scenarios))

    def test_secondary_from_regulation_only(self):
        from vaclaims.secondary import find

        tbi = find("8045")
        self.assertEqual(len(tbi.presumed), 5)
        self.assertTrue(any("seizures" in p.condition for p in tbi.presumed))
        spine = find("5243")
        self.assertTrue(any("neurologic abnormalities" in p.basis for p in spine.rate_separately))
        self.assertTrue(find("7913").rate_separately)
        self.assertFalse(find("6260").presumed)  # tinnitus: nothing presumed
        cfr = default_cfr()
        for r in (tbi, spine, find("5162")):
            for p in r.presumed + r.rate_separately:
                self.assertTrue(cfr.exists(p.citation), p.citation)


class SkillsTests(unittest.TestCase):
    def test_skills_reference_real_commands_and_citations(self):
        import re

        root = Path(__file__).resolve().parent.parent
        main = (root / "vaclaims" / "__main__.py").read_text(encoding="utf-8")
        commands = set(re.findall(r'add_parser\("([a-z-]+)"', main))
        cfr = default_cfr()
        skills = sorted((root / ".claude" / "skills").glob("*/SKILL.md"))
        self.assertGreaterEqual(len(skills), 15)
        for path in skills:
            text = path.read_text(encoding="utf-8")
            self.assertRegex(text, rf"(?m)^name: {path.parent.name}$", path)
            self.assertRegex(text, r"(?m)^description: .{40,}", path)
            for cmd in re.findall(r"python -m vaclaims ([a-z][a-z-]*)", text):
                self.assertIn(cmd, commands, f"{path.parent.name}: {cmd}")
            for cite in re.findall(r"§§? (\d+\.\d+(?:\([a-z0-9]+\))*)", text):
                self.assertTrue(cfr.exists(cite), f"{path.parent.name}: {cite}")
            for ref in re.findall(r"`((?:examples|scripts|prompts)/[\w./-]+)`", text):
                self.assertTrue((root / ref).exists(), f"{path.parent.name}: {ref}")

    def test_scripts(self):
        import subprocess
        import sys

        root = Path(__file__).resolve().parent.parent
        derived = str(root / "data" / "derived" / "diagnostic_codes.json")
        out = subprocess.run([sys.executable, str(root / "scripts" / "diff_derived.py"), derived, derived],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0)
        self.assertIn("ratings_changed: []", out.stdout)
        sys.path.insert(0, str(root / "scripts"))
        from privacy_scan import scan

        self.assertEqual(scan(["examples/statement_spouse_memo.txt", "vaclaims/deid.py"]), [])


def _make_pdf(pages: list[str]) -> bytes:
    """A minimal PDF with one line of Helvetica text per page; an empty string makes a page with no text layer."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for text in pages:
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET" if text else ""
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objs)} 0 R "
                    "/Resources << /Font << /F1 3 0 R >> >> >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for n, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


class DocumentsTests(unittest.TestCase):
    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_text_pages_split_on_form_feed(self):
        from vaclaims.documents import load

        path = self.dir / "letter.txt"
        path.write_text("Page one text.\fWe found that you have a current diagnosis of tinnitus.", encoding="utf-8")
        doc = load(path)
        self.assertEqual((doc.method, len(doc.pages)), ("text", 2))
        self.assertEqual(doc.page_of("current   diagnosis of tinnitus"), 2)
        self.assertEqual(doc.cite("We found that you have a current diagnosis of tinnitus."), " (p. 2)")
        self.assertEqual(load(EXAMPLES / "decision_letter_sample.txt").text,
                         (EXAMPLES / "decision_letter_sample.txt").read_text(encoding="utf-8"))

    @unittest.skipUnless(__import__("importlib").util.find_spec("pypdf"), "pypdf not installed")
    def test_pdf_pages_and_tracing(self):
        from vaclaims.documents import load
        from vaclaims.intake import intake

        path = self.dir / "letter.pdf"
        path.write_bytes(_make_pdf(["SAMPLE What We Decided: service connection is granted.",
                                    "Favorable Findings: We found that you were injured in service."]))
        doc = load(path)
        self.assertEqual((doc.method, len(doc.pages)), ("pdf", 2))
        self.assertEqual(doc.page_of("We found that you were injured in service"), 2)
        self.assertIn("2 page(s)", doc.summary())
        result = intake(path, "direct")
        self.assertEqual(result.doc_type.key, "decision_letter")
        self.assertTrue(any("Read from PDF" in n for n in result.notes))

    @unittest.skipUnless(__import__("importlib").util.find_spec("pypdf"), "pypdf not installed")
    def test_scanned_pdf_page_without_ocr_says_how_to_install(self):
        from vaclaims.documents import load, ocr_available

        if ocr_available():
            self.skipTest("OCR is installed; this checks the message when it is not")
        path = self.dir / "scan.pdf"
        path.write_bytes(_make_pdf(["SAMPLE first page has a text layer.", ""]))
        doc = load(path)
        self.assertEqual(doc.ocr_pages, [])
        self.assertTrue(any("Page 2 has no text layer" in n and "pytesseract" in n for n in doc.notes))

    def test_image_without_ocr_raises_with_instructions(self):
        from vaclaims.documents import load, ocr_available

        if ocr_available():
            self.skipTest("OCR is installed")
        path = self.dir / "scan.png"
        path.write_bytes(b"not really an image")
        with self.assertRaises(RuntimeError) as ctx:
            load(path)
        self.assertIn("tesseract", str(ctx.exception).lower())

    def test_wrapped_reason_is_not_a_second_issue(self):
        from vaclaims.decision_letter import read

        letter = ("What We Decided\n2. Service connection for tinnitus is denied.\nReasons for Decision\n"
                  "Tinnitus: Service connection for tinnitus is denied\nbecause the evidence does not show a link.")
        self.assertEqual([(i.text, i.outcome) for i in read(letter).issues],
                         [("Service connection for tinnitus", "denied")])

    @unittest.skipUnless(__import__("importlib").util.find_spec("pypdf"), "pypdf not installed")
    def test_ocr_scanned_pdf_end_to_end(self):
        import shutil

        from vaclaims.documents import load, ocr_available

        if not (ocr_available() and shutil.which("pdftoppm")):
            self.skipTest("Tesseract OCR or pdftoppm not installed")
        from PIL import Image, ImageDraw, ImageFont

        path = self.dir / "scan.pdf"
        image = Image.new("RGB", (2550, 3300), "white")
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", 40)
        except OSError:
            font = ImageFont.load_default(size=40)
        ImageDraw.Draw(image).text((150, 200), "SAMPLE We found that you have a current diagnosis of tinnitus.",
                                   fill="black", font=font)
        image.save(path, resolution=300)
        doc = load(path)
        self.assertEqual((doc.method, doc.ocr_pages), ("ocr", [1]))
        self.assertIn("diagnosis of tinnitus", doc.text)
        self.assertEqual(doc.cite("current diagnosis of tinnitus"), " (p. 1, OCR)")

    def test_ocr_reads_an_image(self):
        from vaclaims.documents import load, ocr_available

        if not ocr_available():
            self.skipTest("Tesseract OCR not installed")
        from PIL import Image, ImageDraw

        path = self.dir / "scan.png"
        image = Image.new("RGB", (1200, 200), "white")
        ImageDraw.Draw(image).text((20, 80), "SAMPLE LEFT KNEE SPRAIN", fill="black")
        image.resize((3600, 600)).save(path)
        doc = load(path)
        self.assertEqual(doc.method, "ocr")
        self.assertIn("KNEE", doc.text.upper())


class DeidTests(unittest.TestCase):
    def test_redact_and_restore(self):
        from vaclaims.deid import deidentify, leftovers, reidentify

        text = ("Veteran: John Q. Sample, SSN 999-99-9999, VA file number 00000000, DOB: 01/01/1900. "
                "Lives at 1 Main Street, Anytown, ZZ 00000. Phone (000) 000-0000, email vet@example.com. "
                "Mr. Sample's spouse Jane Sample saw the episodes.")
        red, key = deidentify(text, ["John Q. Sample", "Jane Sample"])
        for value in ("999-99-9999", "00000000", "01/01/1900", "1 Main Street", "vet@example.com", "Sample"):
            self.assertNotIn(value, red)
        self.assertEqual(leftovers(red), [])
        self.assertEqual(reidentify(red, key), text)

    def test_same_value_same_placeholder(self):
        from vaclaims.deid import deidentify

        red, key = deidentify("Doe saw Doe.", ["Doe"])
        self.assertEqual(red, "[[NAME_1]] saw [[NAME_1]].")


class SurvivorTests(unittest.TestCase):
    def test_survivor_theories(self):
        from vaclaims.inventory import from_files
        from vaclaims.service_connection import THEORIES, assess

        self.assertEqual([e.key for e in THEORIES["cause_of_death"].elements],
                         ["death_record", "service_connected", "principal_or_contributory"])
        result = assess("dic_total_disability", {})
        self.assertFalse(result.met)
        rows = {r.key: r for r in from_files("cause_of_death", [])}
        self.assertTrue(any("Death certificate" in w for w, _, _ in rows["death_record"].requests))
        cfr = default_cfr()
        self.assertIn("substantially or materially", " ".join(cfr.quote("3.312(c)(1)").split()))
        self.assertIn("former prisoner of war", cfr.quote("3.22(a)(2)"))


class EvaluateTests(unittest.TestCase):
    def test_sample_cases_pass_and_misses_are_reported(self):
        import json
        import tempfile

        from vaclaims.evaluate import report, run, run_case

        results = run(EXAMPLES / "eval")
        self.assertEqual(len(results), 6)
        self.assertTrue(all(r.passed for r in results), report(results))
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp) / "wrong.json"
            case.write_text(json.dumps({"document": str(EXAMPLES / "str_sample.txt"), "kind": "intake",
                                        "expected": {"type": "dd214"}}))
            result = run_case(case)
        self.assertFalse(result.passed)
        self.assertIn("expected 'dd214'", report([result]))


if __name__ == "__main__":
    unittest.main()


class CliHelpTests(unittest.TestCase):
    def test_help_lists_commands(self):
        import contextlib, io
        from vaclaims.__main__ import main
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            main(["-h"])
        self.assertIn("special", out.getvalue())
