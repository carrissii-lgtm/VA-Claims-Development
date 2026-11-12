"""Scan files about to be committed for identifiers and unmarked examples. Usage:
    python scripts/privacy_scan.py $(git diff --cached --name-only)
Exit code 1 when something needs a look. Test-only placeholders (999-99-9999 and other all-9 numbers, 000-000-0000,
example.com, Jan. 1, 1900) are allowed.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vaclaims.deid import PATTERNS  # noqa: E402

ALLOWED = re.compile(r"999-99-9999|\b0{3}[-.\s]0{3}[-.\s]0{4}\b|\(000\) 000-0000|@example\.com|\b0{8}\b|ZZ 00000|"
                     r"01/01/1900|1 Main Street|9(?:[ .-]?9){6,9}|January 1,? 1900|1 January 1900|1900-01-01|1-1-00\b|"
                     r"WI 53547-4444|P\.O\. Box 4444|\b(?:Doe|Sample|Example)\b")
# WI 53547-4444 and P.O. Box 4444: VA Evidence Intake Center (public). Doe/Sample/Example: fictional example names.
SKIP = ("data/", "private/")
TEXT = (".py", ".md", ".txt", ".json", ".yml", ".yaml", ".csv")


def scan(paths: list[str]) -> list[str]:
    findings = []
    for name in paths:
        path = ROOT / name
        if name.startswith(SKIP) or not path.is_file() or path.suffix not in TEXT:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for kind, pattern in PATTERNS:
            if kind in ("ADDRESS", "ZIP", "PHONE", "NAME") and name.startswith(("vaclaims/", "tests/", "scripts/")):
                continue  # code holds the patterns themselves
            if kind == "NAME" and path.suffix in (".yml", ".yaml"):
                continue  # YAML "name:" keys
            for m in re.finditer(pattern, text):
                if not ALLOWED.search(m.group(0)):
                    findings.append(f"{name}: possible {kind}: {m.group(0)!r}")
        if name.startswith("examples/") and "sample" not in text.lower():
            findings.append(f"{name}: example not marked (sample)")
    return findings


if __name__ == "__main__":
    found = scan(sys.argv[1:])
    print("\n".join(found) if found else "No identifiers found. Still read the diff: patterns are not perfect.")
    sys.exit(1 if found else 0)
