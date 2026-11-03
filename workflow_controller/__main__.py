"""Command line. Every command reads the manifest and the run store; changes are appended to the store's event log.

  python -m workflow_controller demo [--out DIR]
  python -m workflow_controller validate MANIFEST
  python -m workflow_controller run MANIFEST --store DIR --responses MOCK.json [--reviewers KEYS.json]
  python -m workflow_controller status MANIFEST --store DIR
  python -m workflow_controller review-template MANIFEST --store DIR STEP
  python -m workflow_controller sign-review EVENT.json --reviewers KEYS.json     (fictional authority only)
  python -m workflow_controller review MANIFEST --store DIR EVENT.json --reviewers KEYS.json
  python -m workflow_controller retry MANIFEST --store DIR STEP --reason TEXT
  python -m workflow_controller reconcile MANIFEST --store DIR ATTEMPT_ID --resolution abandoned|failed --note TEXT
  python -m workflow_controller register-source MANIFEST --store DIR DOCUMENT_ID --by NAME --note TEXT
  python -m workflow_controller pause|resume|cancel MANIFEST --store DIR [--note TEXT]

Exit codes: 0 ok; 1 refused (invalid manifest, refused review); 2 error; 3 the run was interrupted (simulated crash).
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from . import demo, manifest
from .contracts import ControllerError, dump, read_json
from .controller import Controller
from .executor import MockExecutor, SimulatedCrash
from .review import FictionalReviewAuthority


def _controller(a) -> Controller:
    executor = MockExecutor(a.responses) if getattr(a, "responses", None) else None
    authority = FictionalReviewAuthority.from_file(a.reviewers) if getattr(a, "reviewers", None) else None
    return Controller(a.manifest, a.store, executor, authority)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="workflow_controller", description="Approved-skill workflow controller.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("demo")
    s.add_argument("--out")
    s = sub.add_parser("validate")
    s.add_argument("manifest")
    for name in ("run", "status", "review-template", "review", "retry", "reconcile", "register-source", "pause",
                 "resume", "cancel"):
        s = sub.add_parser(name)
        s.add_argument("manifest")
        s.add_argument("--store", required=True)
        if name == "run":
            s.add_argument("--responses", required=True)
            s.add_argument("--reviewers")
        if name == "review-template":
            s.add_argument("step")
        if name == "review":
            s.add_argument("event")
            s.add_argument("--reviewers", required=True)
        if name == "retry":
            s.add_argument("step")
            s.add_argument("--reason", required=True)
        if name == "reconcile":
            s.add_argument("attempt")
            s.add_argument("--resolution", required=True, choices=["abandoned", "failed"])
            s.add_argument("--note", required=True)
        if name == "register-source":
            s.add_argument("document_id")
            s.add_argument("--by", required=True)
            s.add_argument("--note", required=True)
        if name in ("pause", "resume", "cancel"):
            s.add_argument("--note", default="")
    s = sub.add_parser("sign-review")
    s.add_argument("event")
    s.add_argument("--reviewers", required=True)
    a = p.parse_args(argv)
    try:
        if a.cmd == "demo":
            out = Path(a.out) if a.out else Path(tempfile.mkdtemp(prefix="workflow-demo-"))
            demo.run(out)
            print(f"\nDemo files: {out}")
        elif a.cmd == "validate":
            errors = manifest.validate(read_json(a.manifest))
            print("Manifest is valid." if not errors else "Invalid manifest:\n- " + "\n- ".join(errors))
            return 1 if errors else 0
        elif a.cmd == "sign-review":
            ev = read_json(a.event)
            ev["signature"] = FictionalReviewAuthority.from_file(a.reviewers).sign(ev)
            Path(a.event).write_text(dump(ev), encoding="utf-8")
            print(f"Signed with the {FictionalReviewAuthority.label}.")
        else:
            c = _controller(a)
            if a.cmd == "run":
                try:
                    print(json.dumps(c.run(), indent=1))
                except SimulatedCrash as e:
                    print(f"Interrupted: {e} The attempt is now uncertain; reconcile it before retrying.")
                    return 3
            elif a.cmd == "status":
                print(json.dumps(c.status(), indent=1))
            elif a.cmd == "review-template":
                print(dump(c.review_template(a.step)), end="")
            elif a.cmd == "review":
                ok, problems = c.review(read_json(a.event))
                print("Review recorded." if ok else "Review refused (recorded):\n- " + "\n- ".join(problems))
                return 0 if ok else 1
            elif a.cmd == "retry":
                print(json.dumps(c.retry(a.step, a.reason)))
            elif a.cmd == "register-source":
                print(json.dumps(c.register_source(a.document_id, a.by, a.note)))
            elif a.cmd == "reconcile":
                print(json.dumps(c.reconcile(a.attempt, a.resolution, a.note)))
            else:
                print(json.dumps(getattr(c, a.cmd)(a.note)))
    except ControllerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
