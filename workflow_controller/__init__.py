"""Standalone, offline controller for approved processing steps: load the exact approved skill and the permitted
source material, preserve every request and raw response, run validation, and wait for an independent review before
passing accepted findings onward. Standard library only. See README.md and READY-FOR-ATLAS-REVIEW.md.

This first build uses fictional documents and a mock executor. It never calls a local or cloud model and has no
dashboard integration.
"""

CONTROLLER_VERSION = "0.1.0"
