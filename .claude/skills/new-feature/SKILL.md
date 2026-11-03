---
name: new-feature
description: Checklist for adding a module or command to the vaclaims toolkit and shipping it as a pull request. Use when building any new feature, command, or claim type in this repository.
---

# New feature

Build:
1. Branch from main: `git fetch origin main && git checkout -B <branch> origin/main` (use the branch the session names).
2. Module in `vaclaims/<name>.py` with a docstring saying what it does and what it does not do. No third-party imports
   in the core; optional libraries are imported inside the function that needs them, with a clear error.
3. Command in `vaclaims/__main__.py`: a `cmd_<name>` function and a `sub.add_parser(...)` with help text. In help text
   write `%%` for a literal percent sign (argparse formats it).
4. Every legal rule goes through the `add-legal-rule` skill.
5. Fictional sample input in `examples/`, marked "(sample)", if the command reads a file.
6. Tests in `tests/test_vaclaims.py`: behavior on the sample, an edge case, and every citation resolving.
7. If a chat user would use it: a tool in `vaclaims/chat_tools.py` (definition and `call_tool` branch, with a test)
   and a line in the matching file under `prompts/`.

Docs (check each one):
8. README module table row and a usage line; ROADMAP status; `docs/ARCHITECTURE.md` if it changes the design.
9. `python -m vaclaims -h` still prints (catches help-text errors).

Ship:
10. `python -m unittest discover -s tests`, `python -m pyflakes vaclaims evidence_validation tests scripts`, and the `privacy-check`
    skill on the staged files.
11. Commit with a message that says what and why, ending with the session's attribution lines; no model names.
12. `git push -u origin <branch>`; open a draft PR (summary and test plan); then follow the owner's instruction for
    this session on marking it ready and merging. Never push to main.
