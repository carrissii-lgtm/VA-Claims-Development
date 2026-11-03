"""Versioned contract identifiers, canonical hashing, and safe path handling shared by every module."""

import hashlib
import json
from pathlib import Path

MANIFEST_FORMAT = "workflow-manifest/1.0"
REGISTRY_FORMAT = "skill-registry/1.0"
SOURCES_FORMAT = "source-manifest/1.0"
REQUEST_FORMAT = "model-request/1.0"
RESPONSE_FORMAT = "raw-response/1.0"
EVENT_FORMAT = "workflow-event/1.0"
REVIEW_FORMAT = "review-event/1.0"
HANDOFF_FORMAT = "accepted-handoff/1.0"
VALIDATOR_ADAPTER = "mock-evidence-validator-adapter/0.1"
CATALOG_ADAPTER = "mock-requirements-catalog-adapter/0.1"


class ControllerError(Exception):
    """A configuration or contract error the caller must fix; never silently worked around."""


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256(data) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    elif not isinstance(data, bytes):
        data = canonical(data).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def dump(obj) -> str:
    return json.dumps(obj, sort_keys=True, indent=1, ensure_ascii=False) + "\n"


def read_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def safe_join(root: Path, relative: str) -> Path:
    """Resolve a supplied relative path inside root. Absolute paths, '..' segments, and symlinks that lead outside the
    root are rejected rather than followed."""
    if not relative or Path(relative).is_absolute() or ".." in Path(relative).parts or relative.startswith("~"):
        raise ControllerError(f"Path {relative!r} must be relative and stay inside {root.name}/.")
    root = root.resolve()
    target = (root / relative).resolve()
    if root != target and root not in target.parents:
        raise ControllerError(f"Path {relative!r} escapes {root.name}/ (through a link or otherwise).")
    return target
