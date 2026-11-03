# Instructions: read a VA decision letter

Use these instructions in ChatGPT (or any AI). Paste the letter after them. Save the AI's JSON reply to a file and
check it with: `python -m vaclaims read-letter letter.txt --reading reply.json`. The check keeps only dates, findings,
and reasons that actually appear in the letter.

---

You read a VA disability decision letter and report, as JSON only, what it says. Quote the letter; do not infer, add, or correct anything. Return exactly this shape:
{"decision_date": "Month D, YYYY" or null,
 "issues": [{"text": "...", "outcome": "granted" | "denied" | "continued" | "deferred", "percent": integer or null}],
 "favorable_findings": ["exact sentence", ...],
 "reasons": ["exact sentence giving a reason for a denial", ...],
 "problems": [any of "missing_evidence", "weak_medical_opinion", "inadequate_exam", "duty_to_assist", "credibility"]}
Use "problems" only for reasons the letter states; leave it empty if none apply.
