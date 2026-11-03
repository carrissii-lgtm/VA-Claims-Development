"""Command line: python -m evidence_validation BUNDLE.json [--out REPORT.json] [--history HISTORY.jsonl]

Exit code 0 when no finding failed and no checklist item has an error; 1 otherwise; 2 for unreadable input.
"""

import argparse
import json
import sys

from .history import History
from .validator import validate_file


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="evidence_validation", description=__doc__.splitlines()[0])
    p.add_argument("bundle")
    p.add_argument("--out", help="write the JSON report here (default: print it)")
    p.add_argument("--history", help="append the bundle and this run to an append-only history file")
    args = p.parse_args(argv)
    try:
        bundle = json.load(open(args.bundle, encoding="utf-8"))
        report = validate_file(args.bundle)
    except (OSError, ValueError) as e:
        print(f"Could not read the bundle: {e}", file=sys.stderr)
        return 2
    if args.history:
        h = History(args.history)
        h.record_bundle(bundle)
        h.record_report(report)
    text = json.dumps(report, indent=1, ensure_ascii=False)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(text + "\n")
    else:
        print(text)
    s = report["summary"]["findings"]
    print(f"{s['verified']} verified, {s['pending_review']} pending review, {s['failed']} failed, "
          f"{s['rejected']} rejected; {len(report['problems'])} problem(s).", file=sys.stderr)
    failed = s["failed"] or any(c["result"] == "problem" for c in report["checklist"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
