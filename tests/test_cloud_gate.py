"""Proof that nothing identifying reaches a cloud model: every format is redacted, every cloud call goes through
`vaclaims.cloud_gate`, and the gate cannot be skipped. All values here are fictional placeholders."""

import json
import re
import unittest
from pathlib import Path

from vaclaims import cloud_gate, letter
from vaclaims.deid import deidentify, leftovers, reidentify

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"

# (text, the identifying value that must disappear)
IDENTIFIERS = [
    ("SSN 999-99-9999", "999-99-9999"),
    ("SSN 999 99 9999", "999 99 9999"),
    ("SSN: 999999999", "999999999"),
    ("Social Security Number 999.99.9999", "999.99.9999"),
    ("ssn#999-99-9999", "999-99-9999"),
    ("VA File No. 99999999", "99999999"),
    ("C-file 99 999 999", "99 999 999"),
    ("C-99999999", "C-99999999"),
    ("Claim number 999999999", "999999999"),
    ("EDIPI 9999999999", "9999999999"),
    ("DoD ID: 9999999999", "9999999999"),
    ("Service number RA99999999", "RA99999999"),
    ("MRN 99999999", "99999999"),
    ("ICN 9999999999V999999", "9999999999V999999"),
    ("DOB: 01/01/1900", "01/01/1900"),
    ("DOB 1-1-00", "1-1-00"),
    ("D.O.B. 1900-01-01", "1900-01-01"),
    ("Date of Birth: 1 January 1900", "1 January 1900"),
    ("born on January 1, 1900", "January 1, 1900"),
    ("Phone (000) 000-0000", "000-0000"),
    ("call +1 000 000 0000", "000 000 0000"),
    ("email vet@example.com", "vet@example.com"),
    ("lives at 1 N Main Street, Anytown, ZZ 00000", "Main Street"),
    ("1 Oak Hollow Trail", "Oak Hollow"),
    ("1 5th Avenue, Apt 9", "5th Avenue"),
    ("PO Box 9", "Box 9"),
    ("Veteran: SAMPLE, ALEX Q", "SAMPLE"),
    ("Patient Name: Alex Sample", "Alex Sample"),
    ("Dear Alex Sample:", "Alex Sample"),
    ("Dr. Example evaluated the veteran", "Example"),
    ("SGT Sample was on the convoy", "Sample"),
]

# Medical and legal facts the drafting needs must survive untouched.
KEEP = ("Veteran reports knee pain since 2008. Diagnostic code 5260, rated 10 percent under 38 C.F.R. § 4.71a. "
        "Flexion limited to 45 degrees on the March 14, 2022 exam. Patient Health Questionnaire score 14. AHI 24.")


class _Block:
    def __init__(self, text):
        self.type, self.text = "text", text


class _Client:
    """Records exactly what would have gone over the network."""

    def __init__(self, reply="", stop_reason="end_turn"):
        self.calls = []
        client = self

        class _Messages:
            def create(self, **kwargs):
                client.calls.append(kwargs)
                return type("R", (), {"content": [_Block(reply(kwargs) if callable(reply) else reply)],
                                      "stop_reason": stop_reason})()

        self.beta = type("Beta", (), {"messages": _Messages()})()

    def sent(self) -> str:
        return json.dumps(self.calls, default=str)


class RedactionFormatTests(unittest.TestCase):
    def test_every_format_is_redacted_and_restored(self):
        for text, value in IDENTIFIERS:
            with self.subTest(text=text):
                red, key = deidentify(text)
                self.assertNotIn(value, red)
                self.assertEqual(leftovers(red), [])
                self.assertEqual(reidentify(red, key), text)

    def test_found_names_are_redacted_everywhere(self):
        red, _ = deidentify("Veteran: Alex Sample\nAlex reports that SAMPLE was injured. Mr. Sample agrees.")
        self.assertNotRegex(red, r"(?i)alex|sample")

    def test_medical_facts_are_kept(self):
        self.assertEqual(deidentify(KEEP)[0], KEEP)

    def test_gate_refuses_identifiers_it_cannot_redact(self):
        with self.assertRaises(cloud_gate.IdentifierBlocked) as e:
            cloud_gate.check("SSN 999-99-9999")
        self.assertNotIn("999", str(e.exception))  # the error never repeats the value


class CloudCallTests(unittest.TestCase):
    def test_nexus_draft_sends_no_identifiers_and_restores_them(self):
        intake = letter.Intake.from_json(EXAMPLES / "nexus_intake_secondary.json")
        intake.veteran_name = "Alex Q. Sample"
        intake.lay_statements = ["Spouse Jamie Sample (phone (000) 000-0000, SSN 999-99-9999) saw the apneas."]
        echo = lambda kw: letter.BANNER + "\n" + kw["messages"][0]["content"]
        client = _Client(echo)
        text = letter.ai_draft(intake, client=client)
        sent = client.sent()
        for value in ("Alex", "Sample", "Jamie", "000-0000", "999-99-9999"):
            self.assertNotIn(value, sent)
        self.assertIn("[[NAME_", sent)
        self.assertIn("Alex Q. Sample", text)  # restored locally
        self.assertIn("999-99-9999", text)
        self.assertIn("AHI 24", sent)  # medical facts still go

    def test_decision_letter_reader_sends_no_identifiers(self):
        text = (EXAMPLES / "decision_letter_sample.txt").read_text()
        text = text.replace("March 1, 2026\n", "March 1, 2026\nVA File No. 99999999\n1 N Main Street, Anytown, ZZ 00000\n")
        client = _Client(lambda kw: json.dumps({
            "decision_date": "March 1, 2026", "issues": [],
            "favorable_findings": ["We found that you have a current diagnosis of obstructive sleep apnea."],
            "reasons": [], "problems": []}))
        from vaclaims.decision_letter import ai_read

        reading = ai_read(text, client=client)
        sent = client.sent()
        for value in ("John Doe", "99999999", "Main Street", "ZZ 00000"):
            self.assertNotIn(value, sent)
        self.assertEqual(len(reading.favorable_findings), 1)

    def test_placeholders_in_the_reply_are_restored_before_checking(self):
        from vaclaims.decision_letter import ai_read

        text = "Dear Alex Sample:\nFavorable Findings\nWe found that Alex Sample served in combat.\n"

        def reply(kw):
            ph = re.search(r"\[\[NAME_\d+\]\]", kw["messages"][0]["content"]).group(0)
            return json.dumps({"decision_date": None, "issues": [], "reasons": [], "problems": [],
                               "favorable_findings": [f"We found that {ph} served in combat."]})

        reading = ai_read(text, client=_Client(reply))
        self.assertEqual(reading.favorable_findings, ["We found that Alex Sample served in combat."])

    def test_send_will_not_take_raw_messages(self):
        with self.assertRaises(TypeError):
            cloud_gate.send(_Client(), system="x", user="y", messages=[{"role": "user", "content": "SSN 999-99-9999"}])

    def test_identifier_in_system_prompt_is_blocked(self):
        client = _Client()
        with self.assertRaises(cloud_gate.IdentifierBlocked):
            cloud_gate.send(client, system="Veteran SSN 999-99-9999", user="hello", model="m", max_tokens=1)
        self.assertEqual(client.calls, [])


class ChatToolOutputTests(unittest.TestCase):
    def test_audit_tool_output_is_redacted(self):
        from vaclaims.chat_tools import call_tool

        letter_text = (EXAMPLES / "decision_letter_sample.txt").read_text().replace(
            "March 1, 2026\n", "March 1, 2026\nSSN 999-99-9999\nVeteran: Alex Sample\n")
        out = call_tool("audit_decision", {"letter_text": letter_text})
        self.assertNotIn("999-99-9999", out)
        self.assertNotIn("Alex Sample", out)

    def test_rebuttal_tool_output_hides_the_veteran_name(self):
        from vaclaims.rebuttal import RebuttalInput
        from vaclaims.rebuttal_session import call_tool, start

        inp = RebuttalInput.from_json(EXAMPLES / "rebuttal_input_sample.json")
        name = inp.veteran_name
        session = start(inp)
        out = call_tool(session, "render_memo", {})
        self.assertNotIn(name.split()[0], out)


class NoBypassTests(unittest.TestCase):
    """Static checks over the source: a new cloud feature must use the gate, and only government data hosts are
    contacted directly."""

    SOURCES = sorted(p for d in ("vaclaims", "evidence_validation") for p in (ROOT / d).rglob("*.py"))

    def _users(self, pattern: str) -> set[str]:
        return {p.relative_to(ROOT).as_posix() for p in self.SOURCES if re.search(pattern, p.read_text(encoding="utf-8"))}

    def test_only_the_gate_calls_a_model(self):
        self.assertEqual(self._users(r"\.messages\.create\(|\.completions\.create\(|\.responses\.create\(|"
                                     r"\.generate_content\("), {"vaclaims/cloud_gate.py"})

    def test_model_clients_are_only_built_where_the_gate_is_used(self):
        builders = self._users(r"anthropic\.Anthropic\(|\bOpenAI\(|import openai|from openai|google\.generativeai")
        for path in builders:
            self.assertIn("cloud_gate.send(", (ROOT / path).read_text(encoding="utf-8"), path)

    def test_network_access_is_limited_to_regulation_downloads(self):
        users = self._users(r"urllib\.request|http\.client|import requests|import httpx|socket\.")
        self.assertEqual(users, {"vaclaims/__main__.py", "vaclaims/review_options.py"})
        for path in users:
            urls = re.findall(r"https?://[^\s\"'/]+", (ROOT / path).read_text(encoding="utf-8"))
            for host in urls:
                self.assertRegex(host, r"(ecfr|govinfo)\.gov$|va\.gov$", path)


if __name__ == "__main__":
    unittest.main()
