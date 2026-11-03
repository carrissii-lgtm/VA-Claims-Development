"""Compare two builds of data/derived/diagnostic_codes.json and report what changed, so a parser or regulation change
cannot silently alter existing ratings. Usage:
    git show HEAD:data/derived/diagnostic_codes.json > /tmp/old.json
    python -m vaclaims build
    python scripts/diff_derived.py /tmp/old.json data/derived/diagnostic_codes.json
Exit code 1 when a rating value changed for a code that already had criteria (review those by hand).
"""

import json
import sys


def load(path: str) -> dict:
    data = json.load(open(path, encoding="utf-8"))
    return data.get("codes", data) if isinstance(data, dict) else {c["code"]: c for c in data}


def ratings(code: dict) -> list:
    return [sorted(c.get("ratings", {}).items()) for c in code.get("criteria", [])]


def diff(old: dict, new: dict) -> dict:
    shared = [k for k in old if k in new]
    return {
        "added": sorted(set(new) - set(old)),
        "removed": sorted(set(old) - set(new)),
        "ratings_changed": [k for k in shared if old[k].get("criteria") and ratings(old[k]) != ratings(new[k])],
        "criteria_text_changed": [k for k in shared if old[k].get("criteria")
                                  and old[k]["criteria"] != new[k].get("criteria")],
        "instructions_changed": [k for k in shared if old[k].get("instructions") != new[k].get("instructions")],
        "titles_changed": [k for k in shared if old[k].get("title") != new[k].get("title")],
        "needs_review": sorted(k for k, c in new.items() if c.get("needs_review")),
        "with_criteria": f"{sum(bool(c.get('criteria')) for c in old.values())} -> "
                         f"{sum(bool(c.get('criteria')) for c in new.values())}",
    }


def main(argv: list[str]) -> int:
    result = diff(load(argv[0]), load(argv[1]))
    for key, value in result.items():
        print(f"{key}: {value}")
    return 1 if result["ratings_changed"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
