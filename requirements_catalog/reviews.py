"""Proposals to omit, merge, or mark an item not applicable, and the independent reviews that decide them.

A proposal stays pending until a decision is recorded that:
- names the proposal, the exact item, the item's dependency hash (the item plus the sources it cites), and the
  catalog version the proposal was made in;
- comes from a reviewer other than the proposer;
- carries a signature that the trusted verifier accepts.
A field such as "approved": true supplied by a caller counts for nothing. If the item or any source it cites changes
later, the decision is stale and the proposal is pending again until it is reviewed anew.

Trusted reviewer verification interface (ReviewerVerifier): any object with
    verify(reviewer_ref: str, payload: bytes, signature: str) -> bool
    describe() -> str
The catalog stores only the reviewer reference and the signature; the verifier holds the trust. HmacReviewerRegistry
is a minimal local implementation (shared secrets kept outside the catalog, for example in private/); an
organization can supply its own verifier (digital signatures, a single sign-on service) without changing the catalog.
"""

import hashlib
import hmac
import json
from pathlib import Path
from typing import Protocol

from .catalog import Catalog, CatalogError
from .model import DECISIONS, PROPOSAL_KINDS, canonical, dependency_hash, item_hash

DECISION_FIELDS = ("proposal_id", "item_id", "dependency_hash", "catalog_version", "decision", "reason",
                   "reviewer_ref", "signed_at")


class ReviewerVerifier(Protocol):
    def verify(self, reviewer_ref: str, payload: bytes, signature: str) -> bool: ...

    def describe(self) -> str: ...


class HmacReviewerRegistry:
    """Reviewers identified by a shared secret each (HMAC-SHA256). Keep the key file outside the repository."""

    def __init__(self, keys: dict[str, str]):
        self._keys = dict(keys)

    @classmethod
    def from_file(cls, path: str | Path) -> "HmacReviewerRegistry":
        return cls(json.loads(Path(path).read_text(encoding="utf-8"))["reviewers"])

    def sign(self, reviewer_ref: str, payload: bytes) -> str:
        if reviewer_ref not in self._keys:
            raise CatalogError(f"Unknown reviewer {reviewer_ref!r}.")
        return hmac.new(self._keys[reviewer_ref].encode(), payload, hashlib.sha256).hexdigest()

    def verify(self, reviewer_ref: str, payload: bytes, signature: str) -> bool:
        if reviewer_ref not in self._keys or not isinstance(signature, str):
            return False
        return hmac.compare_digest(self.sign(reviewer_ref, payload), signature)

    def describe(self) -> str:
        return f"HMAC-SHA256 reviewer registry ({len(self._keys)} reviewer(s))"


def payload(decision: dict) -> bytes:
    """The exact bytes a reviewer signs."""
    return canonical({k: decision.get(k) for k in DECISION_FIELDS}).encode("utf-8")


def propose(catalog: Catalog, item_id: str, kind: str, reason: str, proposed_by: str, merge_into: str | None = None,
            scope: dict | None = None, now: str | None = None) -> tuple[dict, dict]:
    snap = catalog.load()
    if item_id not in snap["items"]:
        raise CatalogError(f"No item {item_id!r} in the catalog.")
    if kind not in PROPOSAL_KINDS:
        raise CatalogError(f"kind must be one of {list(PROPOSAL_KINDS)}.")
    if not reason or not proposed_by:
        raise CatalogError("A proposal needs a reason and the proposer's reference.")
    if kind == "merge" and merge_into not in snap["items"]:
        raise CatalogError("A merge proposal must name an existing item to merge into.")
    item = snap["items"][item_id]
    proposal = {"proposal_id": f"P{len(snap['proposals']) + 1:04d}", "item_id": item_id, "kind": kind,
                "reason": reason, "proposed_by": proposed_by, "merge_into": merge_into, "scope": scope,
                "catalog_version": snap["version"] + 1, "item_hash": item_hash(item),
                "dependency_hash": dependency_hash(item, snap["sources"]),
                "original_item": json.loads(canonical(item))}
    new = catalog.commit({**snap, "proposals": snap["proposals"] + [proposal]},
                         f"Proposal {proposal['proposal_id']}: {kind} {item_id}.", now)
    return new, proposal


def draft_decision(snapshot: dict, proposal_id: str, decision: str, reason: str, reviewer_ref: str,
                   signed_at: str) -> dict:
    """What a reviewer signs: the proposal, the item's current dependency hash, and the proposal's catalog version."""
    p = next((p for p in snapshot["proposals"] if p["proposal_id"] == proposal_id), None)
    if p is None:
        raise CatalogError(f"No proposal {proposal_id!r}.")
    item = snapshot["items"][p["item_id"]]
    return {"proposal_id": proposal_id, "item_id": p["item_id"],
            "dependency_hash": dependency_hash(item, snapshot["sources"]), "catalog_version": p["catalog_version"],
            "decision": decision, "reason": reason, "reviewer_ref": reviewer_ref, "signed_at": signed_at}


def check_decision(snapshot: dict, decision: dict, verifier: ReviewerVerifier) -> list[str]:
    """Why a decision cannot be accepted; an empty list means it can."""
    problems = []
    p = next((p for p in snapshot["proposals"] if p["proposal_id"] == decision.get("proposal_id")), None)
    if p is None:
        return [f"No proposal {decision.get('proposal_id')!r}."]
    state = proposal_states(snapshot)[p["proposal_id"]]["state"]
    if state in ("approved", "rejected"):
        problems.append(f"The proposal is already {state} and nothing it depends on has changed; a repeated or "
                        "replayed decision is not recorded.")
    if decision.get("decision") not in DECISIONS:
        problems.append(f"decision must be one of {list(DECISIONS)}.")
    if not decision.get("reason"):
        problems.append("A decision needs a reason.")
    if decision.get("item_id") != p["item_id"]:
        problems.append("The decision names a different item than the proposal.")
    if decision.get("catalog_version") != p["catalog_version"]:
        problems.append(f"The decision is for catalog version {decision.get('catalog_version')}, but the proposal "
                        f"was made in version {p['catalog_version']}.")
    item = snapshot["items"].get(p["item_id"])
    if item is None or decision.get("dependency_hash") != dependency_hash(item, snapshot["sources"]):
        problems.append("The item or a source it cites changed after the reviewer saw it; review the current version.")
    if not decision.get("reviewer_ref"):
        problems.append("The decision names no reviewer.")
    elif decision["reviewer_ref"] == p["proposed_by"]:
        problems.append("The reviewer proposed the change; the review must be independent.")
    if not verifier.verify(decision.get("reviewer_ref", ""), payload(decision), decision.get("signature")):
        problems.append(f"The signature does not verify ({verifier.describe()}); an approval flag alone is not "
                        "accepted.")
    return problems


def record_decision(catalog: Catalog, decision: dict, verifier: ReviewerVerifier,
                    now: str | None = None) -> tuple[dict, list[str]]:
    """Record a decision if it verifies; otherwise record the failed attempt. Either way a new snapshot is written."""
    snap = catalog.load()
    problems = check_decision(snap, decision, verifier)
    clean = {k: decision.get(k) for k in (*DECISION_FIELDS, "signature")}
    if problems:
        body = {**snap, "decision_attempts": snap["decision_attempts"] + [{"decision": clean, "problems": problems}]}
        new = catalog.commit(body, f"Rejected an invalid decision on {decision.get('proposal_id')}.", now)
    else:
        body = {**snap, "decisions": snap["decisions"] + [{**clean, "verified_by": verifier.describe()}]}
        new = catalog.commit(body, f"Decision on {decision['proposal_id']}: {decision['decision']}.", now)
    return new, problems


def proposal_states(snapshot: dict) -> dict[str, dict]:
    """For each proposal: pending, approved, rejected, or review_stale (approved or rejected, then the item or its
    sources changed)."""
    out = {}
    for p in snapshot["proposals"]:
        decisions = [d for d in snapshot["decisions"] if d["proposal_id"] == p["proposal_id"]]
        item = snapshot["items"].get(p["item_id"])
        current = dependency_hash(item, snapshot["sources"]) if item else None
        if not decisions:
            state = "pending"
        else:
            last = decisions[-1]
            state = "review_stale" if last["dependency_hash"] != current else \
                ("approved" if last["decision"] == "approve" else "rejected")
        out[p["proposal_id"]] = {"proposal": p, "state": state, "decisions": decisions}
    return out
