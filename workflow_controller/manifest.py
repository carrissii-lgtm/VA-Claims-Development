"""The workflow manifest: steps, their dependencies, inputs, outputs, and review requirements. Invalid references and
cycles are errors with a clear message; nothing is guessed."""

from .contracts import MANIFEST_FORMAT, ControllerError

STEP_KINDS = ("model", "validation", "catalog", "handoff")
USES = ("accepted", "completed")


def validate(manifest: dict) -> list[str]:
    """Every problem in the manifest; an empty list means it is usable."""
    errors = []
    if manifest.get("manifest_format") != MANIFEST_FORMAT:
        errors.append(f"manifest_format must be {MANIFEST_FORMAT!r}.")
    for key in ("workflow_id", "workflow_version", "case_id", "steps"):
        if not manifest.get(key):
            errors.append(f"Manifest is missing {key!r}.")
    if manifest.get("mode", "production") not in ("production", "development"):
        errors.append("mode must be production or development.")
    steps = manifest.get("steps") or []
    ids = [s.get("step_id") for s in steps]
    for sid in ids:
        if not sid:
            errors.append("A step has no step_id.")
        elif ids.count(sid) > 1:
            errors.append(f"Step id {sid!r} is used more than once.")
    known = set(ids)
    for s in steps:
        sid = s.get("step_id")
        if s.get("kind") not in STEP_KINDS:
            errors.append(f"Step {sid!r}: kind must be one of {list(STEP_KINDS)}.")
        if s.get("kind") == "model":
            skill = s.get("skill") or {}
            if not skill.get("skill_id") or not skill.get("version"):
                errors.append(f"Step {sid!r}: a model step must name an exact skill_id and version.")
            if not s.get("outputs"):
                errors.append(f"Step {sid!r}: declare the outputs it produces.")
        if s.get("kind") == "validation" and s.get("validates") not in known:
            errors.append(f"Step {sid!r}: validates {s.get('validates')!r}, which is not a step.")
        for dep in s.get("depends_on") or []:
            if dep not in known:
                errors.append(f"Step {sid!r} depends on {dep!r}, which is not a step.")
            if dep == sid:
                errors.append(f"Step {sid!r} depends on itself.")
        for up in (s.get("inputs") or {}).get("upstream") or []:
            if up.get("step_id") not in (s.get("depends_on") or []):
                errors.append(f"Step {sid!r} uses {up.get('step_id')!r} but does not list it in depends_on.")
            if up.get("use") not in USES:
                errors.append(f"Step {sid!r}: upstream use must be one of {list(USES)}.")
        review = s.get("review") or {}
        if review.get("required") and not review.get("role"):
            errors.append(f"Step {sid!r}: a required review must name the reviewer role.")
    cycle = find_cycle(steps)
    if cycle:
        errors.append("Dependency cycle: " + " -> ".join(cycle))
    return errors


def find_cycle(steps: list[dict]) -> list[str] | None:
    graph = {s.get("step_id"): [d for d in s.get("depends_on") or []] for s in steps}
    state, stack = {}, []

    def visit(n):
        state[n] = "open"
        stack.append(n)
        for d in graph.get(n, []):
            if state.get(d) == "open":
                return stack[stack.index(d):] + [d]
            if d in graph and state.get(d) is None:
                found = visit(d)
                if found:
                    return found
        stack.pop()
        state[n] = "done"
        return None

    for n in graph:
        if state.get(n) is None:
            found = visit(n)
            if found:
                return found
    return None


def order(manifest: dict) -> list[dict]:
    """Steps in dependency order (stable by manifest position). Raises on an invalid manifest."""
    errors = validate(manifest)
    if errors:
        raise ControllerError("Invalid manifest:\n- " + "\n- ".join(errors))
    steps = manifest["steps"]
    done, out = set(), []
    while len(out) < len(steps):
        for s in steps:
            if s["step_id"] not in done and all(d in done for d in s.get("depends_on") or []):
                out.append(s)
                done.add(s["step_id"])
                break
    return out
