"""The only door to a cloud model. Every request to an outside AI goes through `send`, which redacts identifiers
locally first (with `vaclaims.deid`), refuses to send anything that still looks like an identifier, and keeps the key
that restores them on this machine. Callers put the real values back with `restore` after the reply arrives.

There is no switch to turn redaction off. A test fails if any other module in the package calls a model client
directly, so a new cloud feature cannot skip this step by accident.

Redaction is pattern-based and catches the common formats (see `deid.PATTERNS`) plus every name passed in. It does
not remove medical facts or dates of treatment, which the drafting needs; those are not identifying on their own once
names and numbers are gone, but a rare condition plus a small town can still point to a person.
"""

from __future__ import annotations

from typing import Any

from .deid import Key, deidentify, leftovers, reidentify

PLACEHOLDER_RULE = ("Identifiers in the input were replaced with placeholders such as [[NAME_1]] or [[SSN_1]]. Copy "
                    "each placeholder exactly where it belongs; never guess, expand, or invent the real value.")


class IdentifierBlocked(RuntimeError):
    """Raised instead of sending when text bound for a cloud model still contains something shaped like an
    identifier. The message names the kinds found, never the values."""


def redact(text: str, names: list[str] | tuple[str, ...] = (), key: Key | None = None) -> tuple[str, Key]:
    """Redact `text` and confirm nothing identifier-shaped is left. Raises IdentifierBlocked otherwise."""
    out, key = deidentify(text, [n for n in names if n and n.strip()], key)
    check(out)
    return out, key


def check(text: str) -> None:
    """Refuse text that still has an identifier in it."""
    found = leftovers(text)
    if found:
        raise IdentifierBlocked(f"Not sent: {len(found)} item(s) still look like identifiers after redaction. "
                                "Redact them by hand and try again.")


def restore(value: Any, key: Key) -> Any:
    """Put the real values back into a reply (a string, or the strings inside parsed JSON)."""
    if isinstance(value, str):
        return reidentify(value, key)
    if isinstance(value, list):
        return [restore(v, key) for v in value]
    if isinstance(value, dict):
        return {k: restore(v, key) for k, v in value.items()}
    return value


def send(client, *, system: str, user: str, names: list[str] | tuple[str, ...] = (), **kwargs) -> tuple[Any, Key]:
    """Redact `user`, check `system`, and send one message to a Claude-style client. Returns (response, key).

    Only plain text goes out: the caller cannot pass a ready-made `messages` list around the redaction."""
    if "messages" in kwargs:
        raise TypeError("Pass the text as `user`; cloud_gate.send builds the messages itself so it can redact them.")
    redacted, key = redact(user, names)
    check(system)
    response = client.beta.messages.create(
        system=system + "\n\n" + PLACEHOLDER_RULE,
        messages=[{"role": "user", "content": redacted}],
        **kwargs,
    )
    return response, key


def scrub(text: str, names: list[str] | tuple[str, ...] = ()) -> str:
    """Redact a tool result before it is handed back to a chat model. There is no key: the chat only shows it."""
    return deidentify(text, [n for n in names if n and n.strip()])[0]
