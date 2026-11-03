"""Versioned requirements catalog: what must be checked, where each requirement came from, and what still needs
review. Standard library only; offline. See README.md in this folder.

It records requirements and their provenance. It does not decide whether a requirement is legally applicable, does
not score claims, and its contents are only as complete as the inventories imported into it.
"""

from .model import CATALOG_SCHEMA_VERSION, PACKAGE_VERSION

__all__ = ["CATALOG_SCHEMA_VERSION", "PACKAGE_VERSION"]
