---
name: privacy-check
description: Check staged changes for veterans' identifiers and unmarked examples before any commit in this repository. Use before every commit, and whenever a real case, decision letter, or medical record is mentioned.
---

# Privacy check

1. Run `python scripts/privacy_scan.py $(git diff --cached --name-only)`. Exit code 1 means look at each finding.
2. Read the staged diff yourself (`git diff --cached`); patterns miss names and free-text medical details.
3. Never commit: real names, Social Security or VA file numbers, dates of birth, addresses, phone numbers, emails,
   medical details, claim files, decision letters, or statements from a real person. Real cases live in `private/`
   (git ignores it). If a real case was staged, unstage it and move it to `private/`.
4. Everything new in `examples/` must be fictional and say "(sample)". Test placeholders such as 999-99-9999 are fine.
5. Before any real document goes to an outside AI, run `python -m vaclaims deid redact <file> --name "<names>"
   --out private/<file>.redacted.txt` and read the result; keep the key in `private/`.
