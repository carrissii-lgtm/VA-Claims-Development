"""Local integration example: the vaclaims decision-letter reader extracts findings, the validator checks them, a
reviewer's decisions go into the append-only history, and only verified findings are handed on.

Run from the repository root:  python -m evidence_validation.integration_example
Uses only the fictional sample letter in examples/full_claim_sample/. Writes its history to a temporary folder.
"""

import json
import re
import tempfile
from datetime import datetime
from pathlib import Path

from .history import History
from .sources import fingerprint
from .validator import validate, verified_findings

ROOT = Path(__file__).resolve().parent.parent
LETTER = ROOT / "examples" / "full_claim_sample" / "documents" / "06_decision_letter.txt"


def _condition(text: str) -> tuple[str, str]:
    side = next((s for s in ("left", "right") if re.search(rf"\b{s}\b", text, re.I)), "not_applicable")
    for word in ("knee", "hip", "tinnitus", "back", "shoulder", "ankle"):
        if word in text.lower():
            return (f"{side} {word}" if side != "not_applicable" else word), side
    return "not stated (reviewer to assign)", side


def bundle_from_reader(letter_path: Path) -> dict:
    """Adapter: turn the vaclaims reader's output into a validation bundle. Quotes are the letter's own lines."""
    from vaclaims.decision_letter import read

    text = letter_path.read_text(encoding="utf-8")
    reading = read(text)
    iso = datetime.strptime(reading.decision_date, "%B %d, %Y").date().isoformat()
    lines = [line.strip() for line in text.splitlines()]
    findings = []
    for n, issue in enumerate(reading.issues, 1):
        # The reader's issue name drops the outcome; cite the whole line so the citation shows the decision.
        line = next((ln for ln in lines if issue.text in ln and issue.outcome in ln.lower()), issue.text)
        condition, side = _condition(issue.text)
        findings.append({"finding_id": f"D{n}", "type": "decision", "condition": condition, "side": side,
                         "encounter_date": iso, "attribution": "va_adjudicator",
                         "citation": {"source_id": "LETTER", "page": 1, "quote": line},
                         "review": {"status": "unreviewed"}})
    for n, sentence in enumerate(reading.favorable_findings, 1):
        condition, side = _condition(sentence)
        findings.append({"finding_id": f"FF{n}", "type": "favorable_finding", "condition": condition, "side": side,
                         "encounter_date": iso, "attribution": "va_adjudicator",
                         "citation": {"source_id": "LETTER", "page": 1, "quote": sentence},
                         "review": {"status": "unreviewed"}})
    return {"schema_version": "1.0", "bundle_id": "integration-example (sample)",
            "sources": [{"source_id": "LETTER", "name": letter_path.name, "path": str(letter_path),
                         "kind": "decision_letter", "sha256": fingerprint(letter_path.read_bytes())}],
            "findings": findings}


def main() -> dict:
    bundle = bundle_from_reader(LETTER)
    print(f"1. The reader extracted {len(bundle['findings'])} findings from {LETTER.name}.")
    with tempfile.TemporaryDirectory() as tmp:
        history = History(Path(tmp) / "history.jsonl")
        history.record_bundle(bundle)
        report = validate(bundle, ROOT)
        history.record_report(report)
        print(f"2. First validation: {report['summary']['findings']} (nothing is verified until a person reviews it).")
        for p in report["problems"]:
            print(f"   - {p['code']}: {p.get('finding_id') or p.get('source_id')}: {p['message']}")

        sha = bundle["sources"][0]["sha256"]
        for f in bundle["findings"]:
            history.record_review(f["finding_id"], "verified", "Reviewer A (sample)",
                                  "Checked against the letter (sample).", sha)
        reviewed = history.apply_reviews(bundle)
        report = validate(reviewed, ROOT)
        history.record_report(report)
        passed = verified_findings(reviewed, report)
        print(f"3. After review: {report['summary']['findings']}.")
        print(f"4. Handed on to the analyzer: {[f['finding_id'] for f in passed]}")
        edited = Path(tmp) / LETTER.name
        edited.write_text(LETTER.read_text(encoding="utf-8").replace("10 percent", "20 percent"), encoding="utf-8")
        changed = json.loads(json.dumps(reviewed))
        changed["sources"][0]["path"] = str(edited)
        stale = validate(changed, ROOT)
        history.record_report(stale)
        print(f"5. The letter is edited after review: {stale['summary']['findings']}; verified results are void "
              "until the new version is read and reviewed.")
        print(f"6. History has {len(history.entries())} versions; chain intact: {history.chain_intact()}.")
    return report


if __name__ == "__main__":
    print(json.dumps(main()["summary"], indent=1))
