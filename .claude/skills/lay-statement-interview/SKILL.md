---
name: lay-statement-interview
description: Interview a veteran or witness one question at a time and produce a lay statement or buddy statement memo in their own words. Use when someone needs a statement in support of claim, buddy letter, or spouse statement.
---

# Lay statement interview

1. Ask who is writing and how they know the veteran. Ask one question at a time: what they saw or experienced, when
   and where, how often, how it changed, and how it affects work and daily life. Only facts they observed.
2. Use their words. Do not add medical diagnoses they cannot make, legal language, or facts they did not say.
3. Build the intake JSON (format: `examples/statement_intake_spouse.json`) and run
   `python -m vaclaims statement draft <intake.json>`; then `python -m vaclaims statement review <memo>`.
4. Leave every `[WRITER: ...]` placeholder for the writer. Never ask for or include Social Security or VA file
   numbers; those are handwritten on the final copy.
5. Remind the writer to read every line, change anything that is not exactly right, and sign only if it is true;
   the certification makes it a statement under penalty (§ 3.200(b)).
