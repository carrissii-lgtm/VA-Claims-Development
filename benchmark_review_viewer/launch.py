"""Double-click launcher (or: python benchmark_review_viewer/launch.py). Opens a file dialog to pick review bundles,
builds the offline report, and opens it in the browser. Without a file dialog it opens the fictional demo report."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from benchmark_review_viewer.__main__ import launch  # noqa: E402

if __name__ == "__main__":
    sys.exit(launch())
