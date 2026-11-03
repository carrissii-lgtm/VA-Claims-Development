"""The run store: an append-only, hash-chained event log plus write-once artifacts.

- events.jsonl: every action, in order; each event carries the hash of the previous one, so edits are detectable.
- artifacts/: requests, raw responses, parsed data, validation and catalogue reports, reviews, handoffs. Written once
  with exclusive creation; an existing artifact is never overwritten.
- claims/: one file per attempt, created atomically (O_EXCL). Two processes cannot claim the same attempt.
Nothing is deleted: superseded, failed, cancelled, and stale results stay in the history.
"""

import contextlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .contracts import EVENT_FORMAT, ControllerError, canonical, dump, read_json, sha256

try:
    import fcntl
except ImportError:  # Windows: fall back to an exclusive lock file
    fcntl = None


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class Store:
    def __init__(self, path: str | Path):
        self.dir = Path(path)
        self.events_path = self.dir / "events.jsonl"
        self.artifacts = self.dir / "artifacts"
        self.claims = self.dir / "claims"

    def init(self) -> None:
        for d in (self.dir, self.artifacts, self.claims):
            d.mkdir(parents=True, exist_ok=True)
        self.events_path.touch(exist_ok=True)

    @contextlib.contextmanager
    def _locked(self):
        lock = self.dir / "events.lock"
        if fcntl is not None:
            with open(lock, "a+") as fh:
                fcntl.flock(fh, fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(fh, fcntl.LOCK_UN)
        else:  # pragma: no cover - exercised on Windows only
            import time
            while True:
                try:
                    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    break
                except FileExistsError:
                    time.sleep(0.01)
            try:
                yield
            finally:
                os.close(fd)
                os.unlink(lock)

    def events(self) -> list[dict]:
        if not self.events_path.exists():
            return []
        return [json.loads(line) for line in
                self.events_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def append(self, etype: str, **data) -> dict:
        self.init()
        with self._locked():
            events = self.events()
            event = {"format": EVENT_FORMAT, "seq": len(events) + 1, "type": etype, "at": now(),
                     "prev_hash": events[-1]["hash"] if events else None, **data}
            event["hash"] = sha256({k: v for k, v in event.items() if k != "hash"})
            with self.events_path.open("a", encoding="utf-8") as fh:
                fh.write(canonical(event) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
        return event

    def chain_intact(self) -> bool:
        prev = None
        for e in self.events():
            if e.get("prev_hash") != prev or sha256({k: v for k, v in e.items() if k != "hash"}) != e["hash"]:
                return False
            prev = e["hash"]
        return True

    def put(self, kind: str, obj) -> tuple[str, str]:
        """Write an artifact once. Returns (relative path, sha256 of its exact bytes)."""
        text = obj if isinstance(obj, str) else dump(obj)
        digest = sha256(text)
        rel = f"artifacts/{kind}-{digest[:16]}.{'txt' if isinstance(obj, str) else 'json'}"
        path = self.dir / rel
        try:
            with open(path, "x", encoding="utf-8", newline="") as fh:
                fh.write(text)
        except FileExistsError:
            if sha256(path.read_text(encoding="utf-8")) != digest:
                raise ControllerError(f"Artifact {rel} exists with different content; refusing to overwrite.")
        return rel, digest

    def get_text(self, rel: str) -> str:
        return (self.dir / rel).read_text(encoding="utf-8")

    def get_json(self, rel: str):
        return read_json(self.dir / rel)

    def claim(self, attempt_id: str, owner: str) -> bool:
        """Atomically claim an attempt. False if another process already holds or held it."""
        self.init()
        path = self.claims / (attempt_id.replace("/", "_").replace("#", "__") + ".claim")
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w") as fh:
            fh.write(owner)
        return True
