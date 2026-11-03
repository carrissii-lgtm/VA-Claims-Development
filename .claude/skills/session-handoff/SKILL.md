---
name: session-handoff
description: Wrap up a working session on this repository so the next one starts cleanly. Use when usage is running low, when the owner says they are stopping, or when asked to plan work for after a usage reset.
---

# Session handoff

1. Make sure every change is committed, pushed, and in a pull request; nothing left only in the container.
2. Update `ROADMAP.md`: mark what was built (with module names) and write a short "Next session" note naming the
   first item to pick up and any decision the owner must make.
3. Ship the roadmap change with the `new-feature` skill's ship steps.
4. If the owner wants work to resume at their usage reset, schedule it for their stated time in their time zone
   (America/Chicago unless they say otherwise) with a self-contained message: what was approved, what to build, and
   the shipping steps. Confirm the time and that it is AM or PM.
5. Tell the owner: what merged (PR links), what is pending, and what needs their input.
