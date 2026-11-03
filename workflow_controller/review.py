"""Independent review. A finding is accepted only by a review event that:
- is verified by the review authority (a signature over the exact event content);
- comes from a reviewer authorized for the step's review role who is not the executor or a model;
- is bound to the exact sources, skill, request, raw output, parsed output, and validation reports of one attempt.
An "approved": true field in a model's output, a document, or a hand-written file is never an approval.

FictionalReviewAuthority is a clearly labelled test stand-in (shared HMAC keys from a fixture). Production reviewer
authentication is NOT implemented in this build.
"""

import hashlib
import hmac
from pathlib import Path
from typing import Protocol

from .contracts import REVIEW_FORMAT, canonical, read_json

SIGNED_FIELDS = ("review_format", "review_id", "step_id", "attempt_id", "reviewer_id", "role", "decided_at",
                 "bindings", "decisions")
DECISIONS = ("accept", "reject", "approve_exclusion", "reject_exclusion")


class ReviewAuthority(Protocol):
    label: str

    def verify(self, event: dict) -> list[str]: ...


def payload(event: dict) -> bytes:
    return canonical({k: event.get(k) for k in SIGNED_FIELDS}).encode("utf-8")


class FictionalReviewAuthority:
    label = "FICTIONAL REVIEW AUTHORITY (test keys only; not production authentication)"

    def __init__(self, keys: dict):
        self.reviewers = keys

    @classmethod
    def from_file(cls, path: str | Path) -> "FictionalReviewAuthority":
        return cls(read_json(path)["reviewers"])

    def sign(self, event: dict) -> str:
        r = self.reviewers[event["reviewer_id"]]
        return hmac.new(r["key"].encode(), payload(event), hashlib.sha256).hexdigest()

    def verify(self, event: dict) -> list[str]:
        r = self.reviewers.get(event.get("reviewer_id"))
        if r is None:
            return [f"Reviewer {event.get('reviewer_id')!r} is not known to the {self.label}."]
        problems = []
        if event.get("role") not in r.get("roles", []):
            problems.append(f"Reviewer {event['reviewer_id']!r} is not authorized for role {event.get('role')!r}.")
        if not isinstance(event.get("signature"), str) or not hmac.compare_digest(self.sign(event),
                                                                                  event["signature"]):
            problems.append("The signature does not verify; an approval flag or unsigned file is not a review.")
        return problems


def draft(review_id: str, step_id: str, attempt_id: str, reviewer_id: str, role: str, decided_at: str,
          bindings: dict, decisions: list[dict]) -> dict:
    return {"review_format": REVIEW_FORMAT, "review_id": review_id, "step_id": step_id, "attempt_id": attempt_id,
            "reviewer_id": reviewer_id, "role": role, "decided_at": decided_at, "bindings": bindings,
            "decisions": decisions}
