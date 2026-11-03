# Factual extraction (approved, version 1.2.0, sample)

Extract each examination and treatment fact into the field named in fields.json. Return JSON:
{"findings": [{"finding_id", "field", "value", "document_id", "page", "line", "quote"}]}.
Keep initial motion, motion after repetitions, and flare-up estimates in separate fields.
Quote the record exactly. Do not include anything you cannot quote.
