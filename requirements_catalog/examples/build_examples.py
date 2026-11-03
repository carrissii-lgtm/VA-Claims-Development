"""Build the example catalog and its exports from the fictional fixtures, with fixed timestamps so the output is
identical on every run. Run from the repository root: python -m requirements_catalog.examples.build_examples

Writes examples/catalog/ (the snapshots), examples/exports/ (definitions, ledger, diff, adapter fragments), and,
from this repository's own authority inventory, examples/vaclaims_authorities/.
"""

import json
import shutil
from pathlib import Path

from ..adapters.evidence_validation import to_validation_fragment
from ..catalog import Catalog, import_inventory
from ..inventory_vaclaims import from_citations
from ..model import dump
from ..reviews import HmacReviewerRegistry, draft_decision, payload, propose, record_decision
from ..views import definitions, diff, ledger

HERE = Path(__file__).resolve().parent
CONTEXTS = {
    "va_exam": {"condition": "left knee", "pathway": "increased_rating", "document_type": "va_exam",
                "assessment_scope": "examination"},
    "treatment_note": {"condition": "left knee", "pathway": "increased_rating", "document_type": "treatment_note",
                       "assessment_scope": "treatment"},
    "tinnitus_exam": {"condition": "tinnitus", "document_type": "va_exam", "assessment_scope": "examination"},
}


def t(n: int) -> str:
    return f"2026-11-03T12:{n:02d}:00+00:00"


def read(name: str) -> dict:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def build_sample(root: Path) -> dict:
    """The scripted sample history. Returns the version numbers of interest."""
    cat = Catalog.init(root, "sample-requirements-catalog", t(0))
    reg = HmacReviewerRegistry.from_file(HERE / "reviewers.example.json")
    import_inventory(cat, read("inventory_v1.json"), t(1))
    import_inventory(cat, read("other_inventory.json"), t(2))
    snap, p1 = propose(cat, "knee-rom-repetitive", "not_applicable",
                       "Repetition testing is not part of a treatment note (sample).", "proposer-1 (sample)",
                       scope={"document_type": "treatment_note"}, now=t(3))
    d = draft_decision(cat.load(), p1["proposal_id"], "approve", "Confirmed for treatment notes (sample).",
                       "reviewer-a (sample)", "2026-11-03")
    d["signature"] = reg.sign(d["reviewer_ref"], payload(d))
    record_decision(cat, d, reg, t(4))
    auto = next(i for i in cat.load()["items"] if i.startswith("auto-"))
    _, p2 = propose(cat, auto, "omit", "Covered by the examiner credentials item elsewhere (sample).",
                    "proposer-1 (sample)", now=t(5))
    record_decision(cat, {"proposal_id": p2["proposal_id"], "approved": True}, reg, t(6))  # flag only: rejected
    self_review = draft_decision(cat.load(), p2["proposal_id"], "approve", "Approving my own proposal (sample).",
                                 "proposer-1 (sample)", "2026-11-03")
    self_review["signature"] = reg.sign("proposer-1 (sample)", payload(self_review))
    record_decision(cat, self_review, reg, t(7))  # not independent: rejected
    propose(cat, "knee-pain-notes", "merge", "Same requirement as the second inventory's wording (sample).",
            "proposer-1 (sample)", merge_into="knee-rom-initial", now=t(8))
    before_update = cat.load()["version"]
    import_inventory(cat, read("inventory_v2.json"), t(9))
    return {"before_update": before_update, "latest": cat.load()["version"]}


def main(base: Path = HERE) -> None:
    root, out = base / "catalog", base / "exports"
    for path in (root, out):
        if path.exists():
            shutil.rmtree(path)
    versions = build_sample(root)
    cat = Catalog(root)
    latest = cat.load()
    out.mkdir()
    (out / "checklist_definitions.json").write_text(dump(definitions(latest)), encoding="utf-8")
    (out / "review_ledger.json").write_text(dump(ledger(latest)), encoding="utf-8")
    (out / "diff_before_and_after_update.json").write_text(
        dump(diff(cat.load(versions["before_update"]), latest)), encoding="utf-8")
    for name, context in CONTEXTS.items():
        (out / f"validation_fragment_{name}.json").write_text(dump(to_validation_fragment(latest, context)),
                                                              encoding="utf-8")
    authorities = base / "vaclaims_authorities"
    if authorities.exists():
        shutil.rmtree(authorities)
    citations = HERE / "vaclaims_citations.json"
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:  # only the exports are kept for this larger example
        acat = Catalog.init(Path(tmp) / "catalog", "vaclaims-authorities", t(0))
        import_inventory(acat, from_citations(read(citations.name), accessed_at="2026-11-03"), t(1))
        snap = acat.load()
    authorities.mkdir()
    (authorities / "checklist_definitions.json").write_text(dump(definitions(snap)), encoding="utf-8")
    (authorities / "review_ledger.json").write_text(dump(ledger(snap)), encoding="utf-8")
    print(f"Sample catalog: versions 1-{versions['latest']}; authority catalog: {len(snap['items'])} items.")


if __name__ == "__main__":
    main()
