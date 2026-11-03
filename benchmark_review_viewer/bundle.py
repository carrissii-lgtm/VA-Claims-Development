"""Load explicitly selected review bundles, check them, and report every problem without changing anything.

Nothing here repairs a bundle: a missing source, a stale hash, or a broken reference is reported and the affected
finding is shown with that warning.
"""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import BUNDLE_FORMAT

SCOPES = {
    "baseline_16q": {"label": "Sixteen-question baseline", "expected_items": 16, "unit": "question"},
    "diagnostic_3record": {"label": "Three-record diagnostic", "expected_items": 3, "unit": "record"},
    "offline_software_test": {"label": "Offline software tests", "expected_items": None, "unit": "test"},
}
COMPLETION = ("complete", "truncated", "empty", "error", "timeout")
FACT_STATUS = ("accepted", "rejected", "omitted")
REFERENCE_STATUS = ("correct", "incorrect")
TEST_OUTCOMES = ("pass", "fail", "error", "skip")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def text_hash(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


@dataclass
class Problem:
    code: str
    message: str
    bundle: str
    item_id: str | None = None
    source_id: str | None = None

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v is not None}


@dataclass
class Source:
    source_id: str
    document: str
    pages: list[list[str]]  # pages[page-1][line-1]
    recorded_sha256: str | None
    current_sha256: str | None
    origin: str  # "inline" or the path given
    status: str  # "ok", "missing", "stale"

    def lines(self, page: int, start: int, end: int | None = None) -> list[str] | None:
        if not (1 <= page <= len(self.pages)):
            return None
        rows = self.pages[page - 1]
        end = end or start
        if not (1 <= start <= end <= len(rows)):
            return None
        return rows[start - 1:end]


@dataclass
class Bundle:
    path: str
    file_sha256: str
    data: dict
    sources: dict[str, Source] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)

    @property
    def name(self) -> str:
        return Path(self.path).name

    @property
    def run(self) -> dict:
        return self.data.get("run") or {}


def _pages(text: str) -> list[list[str]]:
    return [page.split("\n") for page in text.split("\f")]


def _load_source(entry: dict, base: Path, b: Bundle) -> Source:
    sid = entry.get("source_id", "?")
    recorded = entry.get("sha256")
    if "pages" in entry:
        pages = [list(p.get("lines", [])) for p in entry["pages"]]
        current, origin = text_hash("\f".join("\n".join(p) for p in pages)), "inline"
    elif entry.get("path"):
        origin = entry["path"]
        path = base / entry["path"]
        if not path.is_file():
            b.problems.append(Problem("source_missing", f"Source file {entry['path']!r} was not found.", b.name,
                                      source_id=sid))
            return Source(sid, entry.get("document", sid), [], recorded, None, origin, "missing")
        data = path.read_bytes()
        pages, current = _pages(data.decode("utf-8", errors="replace")), sha256_bytes(data)
    else:
        b.problems.append(Problem("source_missing", "Source has neither inline pages nor a path.", b.name,
                                  source_id=sid))
        return Source(sid, entry.get("document", sid), [], recorded, None, "none", "missing")
    status = "ok"
    if not recorded:
        b.problems.append(Problem("source_hash_missing", "No hash recorded for this source.", b.name, source_id=sid))
    elif recorded != current:
        status = "stale"
        b.problems.append(Problem("source_hash_stale", "The source differs from the version the run used (hash "
                                  "mismatch); lines shown may not be what the model saw.", b.name, source_id=sid))
    return Source(sid, entry.get("document", sid), pages, recorded, current, origin, status)


def _check_ref(b: Bundle, ref: dict | None, item_id: str, what: str) -> None:
    if not ref:
        b.problems.append(Problem("reference_missing", f"{what} has no source reference.", b.name, item_id))
        return
    s = b.sources.get(ref.get("source_id"))
    if s is None:
        b.problems.append(Problem("reference_broken", f"{what} cites unknown source {ref.get('source_id')!r}.", b.name,
                                  item_id))
    elif s.status != "missing" and s.lines(ref.get("page", 0), ref.get("line_start", 0), ref.get("line_end")) is None:
        b.problems.append(Problem("reference_broken", f"{what} cites page {ref.get('page')} lines "
                                  f"{ref.get('line_start')}-{ref.get('line_end') or ref.get('line_start')}, which do "
                                  f"not exist in {s.document!r}.", b.name, item_id, s.source_id))


def load(path: str | Path) -> Bundle:
    """Read one explicitly selected bundle. The file is only read, never written."""
    path = Path(path)
    data_bytes = path.read_bytes()
    b = Bundle(str(path), sha256_bytes(data_bytes), {})
    try:
        b.data = json.loads(data_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        b.problems.append(Problem("bundle_unreadable", f"Not valid UTF-8 JSON: {e}", b.name))
        return b
    if b.data.get("bundle_format") != BUNDLE_FORMAT:
        b.problems.append(Problem("bundle_format_unsupported", f"bundle_format must be {BUNDLE_FORMAT!r}, got "
                                  f"{b.data.get('bundle_format')!r}.", b.name))
    run = b.run
    for key in ("run_id", "model", "task", "settings", "scope", "completion"):
        if key not in run:
            b.problems.append(Problem("run_field_missing", f"run.{key} is missing.", b.name))
    scope = (run.get("scope") or {}).get("kind")
    if scope not in SCOPES:
        b.problems.append(Problem("scope_unknown", f"run.scope.kind {scope!r} is not one of {list(SCOPES)}.", b.name))
    for entry in b.data.get("sources") or []:
        s = _load_source(entry, path.parent, b)
        b.sources[s.source_id] = s
    items = b.data.get("items") or []
    expected = SCOPES.get(scope, {}).get("expected_items")
    if expected is not None and len(items) != expected:
        b.problems.append(Problem("scope_item_count_mismatch", f"A {SCOPES[scope]['label'].lower()} has {expected} "
                                  f"items; this bundle has {len(items)}.", b.name))
    for item in items:
        _check_item(b, item, scope)
    return b


def _check_item(b: Bundle, item: dict, scope: str | None) -> None:
    iid = item.get("item_id", "?")
    if scope == "offline_software_test":
        if item.get("outcome") not in TEST_OUTCOMES:
            b.problems.append(Problem("test_outcome_invalid", f"outcome must be one of {list(TEST_OUTCOMES)}.", b.name,
                                      iid))
        return
    resp = item.get("response") or {}
    raw = resp.get("raw_output")
    if raw is None:
        b.problems.append(Problem("raw_output_missing", "No raw model output stored for this item.", b.name, iid))
    elif resp.get("raw_sha256") and text_hash(raw) != resp["raw_sha256"]:
        b.problems.append(Problem("raw_output_hash_mismatch", "The stored output does not match its recorded hash; it "
                                  "may have been altered.", b.name, iid))
    elif not resp.get("raw_sha256"):
        b.problems.append(Problem("raw_output_hash_missing", "No hash recorded for the raw output.", b.name, iid))
    if resp.get("completion") not in COMPLETION:
        b.problems.append(Problem("completion_invalid", f"response.completion must be one of {list(COMPLETION)}.",
                                  b.name, iid))
    facts = {f.get("fact_id"): f for f in (item.get("expected") or {}).get("facts") or []}
    for fid, f in facts.items():
        _check_ref(b, f.get("source_ref"), iid, f"Expected fact {fid}")
    for review in item.get("reviews") or []:
        if not review.get("reviewer"):
            b.problems.append(Problem("review_unattributed", "A review names no reviewer.", b.name, iid))
        for fd in review.get("findings") or []:
            fid = fd.get("finding_id", "?")
            if fd.get("kind") == "fact":
                if fd.get("fact_id") not in facts:
                    b.problems.append(Problem("reference_broken", f"Finding {fid} names unknown fact "
                                              f"{fd.get('fact_id')!r}.", b.name, iid))
                if fd.get("status") not in FACT_STATUS:
                    b.problems.append(Problem("finding_status_invalid", f"Finding {fid}: status must be one of "
                                              f"{list(FACT_STATUS)}.", b.name, iid))
            elif fd.get("kind") == "reference":
                if fd.get("status") not in REFERENCE_STATUS:
                    b.problems.append(Problem("finding_status_invalid", f"Finding {fid}: status must be one of "
                                              f"{list(REFERENCE_STATUS)}.", b.name, iid))
            else:
                b.problems.append(Problem("finding_kind_invalid", f"Finding {fid}: kind must be fact or reference.",
                                          b.name, iid))
            _check_ref(b, fd.get("source_ref") or facts.get(fd.get("fact_id"), {}).get("source_ref"), iid,
                       f"Finding {fid}")
            span = fd.get("output_span")
            if fd.get("status") == "omitted" and (span or fd.get("actual_quote")):
                b.problems.append(Problem("omission_with_quotation", f"Finding {fid} is an omission but quotes model "
                                          "output; an omission has no model text.", b.name, iid))
            if span and raw is not None and not (0 <= span.get("start", -1) < span.get("end", -1) <= len(raw)):
                b.problems.append(Problem("reference_broken", f"Finding {fid}: output span {span} is outside the "
                                          f"raw output ({len(raw)} characters).", b.name, iid))
            if fd.get("actual_quote") and raw is not None and fd["actual_quote"] not in raw:
                b.problems.append(Problem("quotation_not_in_output", f"Finding {fid} quotes text that is not in the "
                                          "raw output.", b.name, iid))
    for obs in item.get("derived") or []:
        span = obs.get("derived_from")
        if not span or raw is None or not (0 <= span.get("start", -1) < span.get("end", -1) <= len(raw)):
            b.problems.append(Problem("reference_broken", "A derived observation does not point into the raw "
                                      "output.", b.name, iid))
