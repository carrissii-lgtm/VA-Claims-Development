"""
meddiff — Medical Differential Diagnosis module.

Provides:
  drug_interactions  — drug-symptom side-effect database and flag logic
  models             — data classes for symptoms, medications, timeline events
  classifier         — chronic vs. acute auto-classification
  ddx_engine         — probabilistic differential diagnosis scoring
  api                — FastAPI application exposing the above

Not legal or medical advice. Output is for discussion with a qualified clinician.
"""
