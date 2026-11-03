"""Evidence validation: check a reader's extracted findings against their sources before an analyzer, chat, or
document generator uses them. Standard library only. See README.md in this folder.

It catches the defined errors its rules describe. It does not prove that a reading is correct, does not score claim
strength, and does not draw legal conclusions.
"""

from .model import SCHEMA_VERSION, VALIDATOR_VERSION
from .validator import validate, validate_file

__all__ = ["SCHEMA_VERSION", "VALIDATOR_VERSION", "validate", "validate_file"]
