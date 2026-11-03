"""Read-only benchmark review viewer: inspect saved AI benchmark results offline, from a failure to its source lines
and the raw model output. Standard library only. See README.md.

It never runs a model, repairs output, makes network calls, or writes to the files it reads.
"""

BUNDLE_FORMAT = "benchmark-review-bundle/1.0"
VIEWER_VERSION = "1.0.0"
