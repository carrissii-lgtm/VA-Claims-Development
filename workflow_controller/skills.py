"""Approved skills. A step runs only the exact skill version the approval registry lists as approved, with its
instruction and resource files unchanged since approval. A skill file on disk is not approval. Draft and revoked
skills never run; development-only skills run only in a development-mode workflow, and their results cannot be
handed off.

The registry used here is a FICTIONAL test registry. Who may approve skills in production is outside this build.
"""

from pathlib import Path

from .contracts import REGISTRY_FORMAT, ControllerError, read_json, safe_join, sha256


def fingerprint(instructions_sha: str, resources: dict[str, str]) -> str:
    return sha256({"instructions": instructions_sha, "resources": dict(sorted(resources.items()))})


class Registry:
    def __init__(self, path: str | Path, skills_root: str | Path):
        self.path = Path(path)
        self.root = Path(skills_root)
        self.data = read_json(self.path)
        if self.data.get("registry_format") != REGISTRY_FORMAT:
            raise ControllerError(f"registry_format must be {REGISTRY_FORMAT!r}.")

    @property
    def version(self) -> str:
        return self.data.get("registry_version", "")

    def entry(self, skill_id: str, version: str) -> dict | None:
        return next((s for s in self.data.get("skills", [])
                     if s.get("skill_id") == skill_id and s.get("version") == version), None)

    def load(self, skill_id: str, version: str, mode: str) -> tuple[dict | None, list[dict]]:
        """(loaded skill, blockers). The skill is returned only when there are no blockers."""
        e = self.entry(skill_id, version)
        ref = f"{skill_id}@{version}"
        if e is None:
            on_disk = (self.root / skill_id / version).exists()
            return None, [{"code": "skill_not_approved", "detail": f"{ref} is not in the approval registry"
                           + (" (a skill folder exists on disk, but that is not approval)." if on_disk else ".")}]
        status = e.get("status")
        if status in ("draft", "revoked"):
            return None, [{"code": f"skill_{status}", "detail": f"{ref} is {status} and cannot run."}]
        if status == "development_only" and mode != "development":
            return None, [{"code": "skill_development_only", "detail": f"{ref} is development-only; this workflow "
                           "runs in production mode."}]
        if status not in ("approved", "development_only"):
            return None, [{"code": "skill_status_unknown", "detail": f"{ref} has status {status!r}."}]
        blockers, files = [], {}
        try:
            ipath = safe_join(self.root, e["instructions"])
            rpaths = {r: safe_join(self.root, r) for r in e.get("resources", [])}
        except ControllerError as err:
            return None, [{"code": "skill_path_rejected", "detail": str(err)}]
        for rel, path in [(e["instructions"], ipath), *rpaths.items()]:
            if not path.is_file():
                blockers.append({"code": "skill_file_missing", "detail": f"{ref}: {rel} is missing."})
            else:
                files[rel] = path.read_text(encoding="utf-8")
        if blockers:
            return None, blockers
        isha = sha256(files[e["instructions"]])
        rshas = {r: sha256(files[r]) for r in rpaths}
        fp = fingerprint(isha, rshas)
        if fp != e.get("fingerprint"):
            return None, [{"code": "skill_changed", "detail": f"{ref}: its files changed after approval (fingerprint "
                           "mismatch); it cannot run until re-approved."}]
        return {"skill_id": skill_id, "version": version, "status": status, "fingerprint": fp,
                "instructions": files[e["instructions"]], "instructions_sha256": isha,
                "resources": {r: files[r] for r in rpaths}, "resources_sha256": rshas,
                "approved_by": e.get("approved_by"), "registry_version": self.version}, []
