"""Command line and launcher.

  python -m benchmark_review_viewer build BUNDLE.json [BUNDLE.json ...] --out report.html [--open]
  python -m benchmark_review_viewer check BUNDLE.json [...]          (problems and measures as JSON)
  python -m benchmark_review_viewer launch                           (pick bundles in a file dialog)
  python -m benchmark_review_viewer demo                             (open the fictional demo report)

Only the files named (or picked) are read; folders are refused. Input files are never written. The report is a
single offline HTML file; opening it makes no network requests.
"""

import argparse
import json
import sys
import tempfile
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

from .bundle import load
from .render import render
from .review import compare

HERE = Path(__file__).resolve().parent
DEMO = HERE / "examples" / "demo_report.html"


def _select(paths: list[str]) -> list[Path]:
    out = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            raise SystemExit(f"{p} is a folder; select bundle files explicitly.")
        if not path.is_file():
            raise SystemExit(f"{p} was not found.")
        out.append(path)
    return out


def build(paths: list[str], out: str, now: str | None = None) -> Path:
    selected = _select(paths)
    out_path = Path(out).resolve()
    if out_path in {p.resolve() for p in selected}:
        raise SystemExit("The report would overwrite an input bundle; choose another --out path.")
    bundles = [load(p) for p in selected]
    stamp = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    out_path.write_text(render(bundles, stamp), encoding="utf-8")
    return out_path


def _open(path: Path) -> None:
    webbrowser.open(path.resolve().as_uri())


def launch() -> int:
    try:
        from tkinter import Tk, filedialog
    except ImportError:
        print("No file dialog is available (tkinter is not installed). Opening the demo report instead.\n"
              "To view your own bundles: python -m benchmark_review_viewer build BUNDLE.json --out report.html --open")
        _open(DEMO)
        return 0
    root = Tk()
    root.withdraw()
    chosen = filedialog.askopenfilenames(title="Select review bundles (JSON)", filetypes=[("Review bundles", "*.json")])
    root.destroy()
    if not chosen:
        print("No bundles selected.")
        return 1
    out = Path(tempfile.mkdtemp(prefix="benchmark-review-")) / "report.html"
    _open(build(list(chosen), str(out)))
    print(f"Report written to {out}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="benchmark_review_viewer", description="Read-only benchmark review viewer.")
    sub = p.add_subparsers(dest="cmd")
    b = sub.add_parser("build")
    b.add_argument("bundles", nargs="+")
    b.add_argument("--out", required=True)
    b.add_argument("--open", action="store_true")
    b.add_argument("--now", help="timestamp to print in the report (for reproducible output)")
    c = sub.add_parser("check")
    c.add_argument("bundles", nargs="+")
    sub.add_parser("launch")
    sub.add_parser("demo")
    a = p.parse_args(argv)
    if a.cmd == "build":
        out = build(a.bundles, a.out, a.now)
        print(f"Wrote {out}")
        if a.open:
            _open(out)
    elif a.cmd == "check":
        bundles = [load(x) for x in _select(a.bundles)]
        print(json.dumps({"problems": [pr.to_dict() for bd in bundles for pr in bd.problems],
                          "comparison": compare(bundles)}, indent=1, ensure_ascii=False))
        return 1 if any(bd.problems for bd in bundles) else 0
    elif a.cmd == "demo":
        _open(DEMO)
    else:
        return launch()
    return 0


if __name__ == "__main__":
    sys.exit(main())
