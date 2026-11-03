"""Command line for the requirements catalog. Every command that changes the catalog writes a new snapshot.

  python -m requirements_catalog init DIR --catalog-id ID
  python -m requirements_catalog import DIR INVENTORY.json
  python -m requirements_catalog import-vaclaims DIR CITATIONS.json   (output of: python -m vaclaims citations --format json)
  python -m requirements_catalog propose DIR ITEM_ID --kind not_applicable --reason TEXT --by REF [--scope JSON]
  python -m requirements_catalog draft-decision DIR PROPOSAL_ID --decision approve --reason TEXT --reviewer REF
  python -m requirements_catalog sign DECISION.json --reviewers KEYS.json        (run by the reviewer)
  python -m requirements_catalog decide DIR DECISION.json --reviewers KEYS.json
  python -m requirements_catalog diff DIR OLD NEW
  python -m requirements_catalog export DIR OUTDIR [--version N]
  python -m requirements_catalog adapt DIR --condition C [--pathway P] [--document-type D] [--assessment-scope S]
  python -m requirements_catalog show DIR [--version N]
Add --now ISO-TIMESTAMP to any changing command for reproducible snapshots.
"""

import argparse
import json
import sys
from pathlib import Path

from .catalog import Catalog, CatalogError, import_inventory
from .model import dump
from .reviews import HmacReviewerRegistry, draft_decision, payload, propose, record_decision
from .views import definitions, diff, ledger


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="requirements_catalog", description="Versioned requirements catalog.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init"); s.add_argument("dir"); s.add_argument("--catalog-id", required=True); s.add_argument("--now")
    s = sub.add_parser("import"); s.add_argument("dir"); s.add_argument("inventory"); s.add_argument("--now")
    s = sub.add_parser("import-vaclaims"); s.add_argument("dir"); s.add_argument("citations"); s.add_argument("--now")
    s.add_argument("--accessed-at", help="date the citation list was produced (YYYY-MM-DD); left unresolved if omitted")
    s = sub.add_parser("propose"); s.add_argument("dir"); s.add_argument("item_id")
    s.add_argument("--kind", required=True, choices=["omit", "merge", "not_applicable"])
    s.add_argument("--reason", required=True); s.add_argument("--by", required=True); s.add_argument("--merge-into")
    s.add_argument("--scope", help='JSON, e.g. {"document_type": "treatment_note"}'); s.add_argument("--now")
    s = sub.add_parser("draft-decision"); s.add_argument("dir"); s.add_argument("proposal_id")
    s.add_argument("--decision", required=True, choices=["approve", "reject"]); s.add_argument("--reason", required=True)
    s.add_argument("--reviewer", required=True); s.add_argument("--signed-at", required=True); s.add_argument("--out")
    s = sub.add_parser("sign"); s.add_argument("decision"); s.add_argument("--reviewers", required=True)
    s = sub.add_parser("decide"); s.add_argument("dir"); s.add_argument("decision"); s.add_argument("--reviewers", required=True)
    s.add_argument("--now")
    s = sub.add_parser("diff"); s.add_argument("dir"); s.add_argument("old", type=int); s.add_argument("new", type=int)
    s = sub.add_parser("export"); s.add_argument("dir"); s.add_argument("outdir"); s.add_argument("--version", type=int)
    s = sub.add_parser("adapt"); s.add_argument("dir"); s.add_argument("--version", type=int)
    for k in ("condition", "pathway", "document-type", "assessment-scope"):
        s.add_argument(f"--{k}")
    s.add_argument("--out")
    s = sub.add_parser("show"); s.add_argument("dir"); s.add_argument("--version", type=int)
    a = p.parse_args(argv)
    try:
        if a.cmd == "init":
            Catalog.init(a.dir, a.catalog_id, a.now)
            print(f"Created catalog {a.catalog_id} at {a.dir} (version 1).")
        elif a.cmd in ("import", "import-vaclaims"):
            if a.cmd == "import":
                inventory = _read(a.inventory)
            else:
                from .inventory_vaclaims import from_citations
                inventory = from_citations(_read(a.citations), a.accessed_at)
            snap, report = import_inventory(Catalog(a.dir), inventory, a.now)
            print(dump({"version": snap["version"], "report": report}), end="")
        elif a.cmd == "propose":
            snap, prop = propose(Catalog(a.dir), a.item_id, a.kind, a.reason, a.by, a.merge_into,
                                 json.loads(a.scope) if a.scope else None, a.now)
            print(f"Proposal {prop['proposal_id']} recorded in version {snap['version']}; pending independent review.")
        elif a.cmd == "draft-decision":
            d = draft_decision(Catalog(a.dir).load(), a.proposal_id, a.decision, a.reason, a.reviewer, a.signed_at)
            text = dump(d)
            Path(a.out).write_text(text, encoding="utf-8") if a.out else print(text, end="")
        elif a.cmd == "sign":
            d = _read(a.decision)
            d["signature"] = HmacReviewerRegistry.from_file(a.reviewers).sign(d["reviewer_ref"], payload(d))
            Path(a.decision).write_text(dump(d), encoding="utf-8")
            print(f"Signed {a.decision} as {d['reviewer_ref']}.")
        elif a.cmd == "decide":
            snap, problems = record_decision(Catalog(a.dir), _read(a.decision),
                                             HmacReviewerRegistry.from_file(a.reviewers), a.now)
            if problems:
                print(f"Decision rejected (attempt recorded in version {snap['version']}):", *problems, sep="\n  - ")
                return 1
            print(f"Decision recorded in version {snap['version']}.")
        elif a.cmd == "diff":
            cat = Catalog(a.dir)
            print(dump(diff(cat.load(a.old), cat.load(a.new))), end="")
        elif a.cmd == "export":
            snap = Catalog(a.dir).load(a.version)
            out = Path(a.outdir)
            out.mkdir(parents=True, exist_ok=True)
            (out / "checklist_definitions.json").write_text(dump(definitions(snap)), encoding="utf-8")
            (out / "review_ledger.json").write_text(dump(ledger(snap)), encoding="utf-8")
            print(f"Exported version {snap['version']} to {out}.")
        elif a.cmd == "adapt":
            from .adapters.evidence_validation import to_validation_fragment
            context = {k: v for k, v in (("condition", a.condition), ("pathway", a.pathway),
                                         ("document_type", a.document_type), ("assessment_scope", a.assessment_scope))
                       if v}
            text = dump(to_validation_fragment(Catalog(a.dir).load(a.version), context))
            Path(a.out).write_text(text, encoding="utf-8") if a.out else print(text, end="")
        elif a.cmd == "show":
            snap = Catalog(a.dir).load(a.version)
            led = ledger(snap)
            print(f"{snap['catalog_id']} version {snap['version']} ({snap['created_at']}): {len(snap['items'])} items, "
                  f"{len(snap['sources'])} sources, {len(snap['proposals'])} proposals; open issues: {led['counts']}")
    except CatalogError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
