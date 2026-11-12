"""Tool definitions for a chat model (ChatGPT or Claude) to run the decision audit and the strength meters. The
program does the checking; the chat collects the inputs from the user and shows the results. The rebuttal session
has its own tools (`vaclaims.rebuttal_session.TOOLS`); `all_tools()` returns both sets.
"""

import json
from datetime import date

from . import decision_audit, strength

TOOLS = [
    {"name": "audit_decision", "description": "Audit a VA decision letter: whether each rule was applied (notice "
     "contents, benefit of the doubt, higher of two ratings, staged ratings, evidence and lay statements considered, "
     "functional loss, duty to assist, favorable findings, undecided issues, effective date, pyramiding, combined "
     "math, unemployability) and which review fits. Pass the letter text exactly as the user gave it.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["letter_text"], "properties": {
         "letter_text": {"type": "string"},
         "claimed": {"type": "array", "items": {"type": "string"}, "description": "Conditions the user claimed."},
         "evidence_submitted": {"type": "array", "items": {"type": "string"}},
         "lay_statements": {"type": "boolean"}, "musculoskeletal": {"type": "boolean"},
         "severity_changed": {"type": "string", "description": "When the condition changed, YYYY-MM, if it did."},
         "claim_date": {"type": "string"}, "intent_to_file_date": {"type": "string"},
         "ratings": {"type": "array", "items": {"type": "integer"}}, "unable_to_work": {"type": "boolean"},
         "decision_type": {"type": "string", "enum": ["initial", "supplemental", "higher_level_review", "board",
                                                      "court"]}}}},
    {"name": "measure_strength", "description": "Strength meters for an increased-rating or TDIU claim from the "
     "evidence the user lists. Levels are heuristics, never a chance of winning. Each evidence item: description, "
     "kind (medical, medical_opinion, vocational, lay, employer_statement), date, shows (worsening, criteria, "
     "function, unemployability, service_connected_cause, employment_history), rating_shown.",
     "input_schema": {"type": "object", "additionalProperties": True, "required": ["claim_type"], "properties": {
         "claim_type": {"type": "string", "enum": ["increased_rating", "tdiu"]},
         "diagnostic_code": {"type": "string"}, "current_rating": {"type": "integer"},
         "last_decision_date": {"type": "string"}, "claim_date": {"type": "string"},
         "disabilities": {"type": "array", "items": {"type": "object"}},
         "one_common_cause": {"type": "boolean"}, "forms": {"type": "object"},
         "evidence": {"type": "array", "items": {"type": "object"}}}}},
]


def call_tool(name: str, args: dict, today: date | None = None) -> str:
    """Run one tool call and return markdown (or a JSON error) for the chat model to show. The result is redacted
    (`vaclaims.cloud_gate.scrub`) because the chat model may run in the cloud."""
    from .cloud_gate import scrub

    return scrub(_run_tool(name, args, today))


def _run_tool(name: str, args: dict, today: date | None = None) -> str:
    try:
        if name == "audit_decision":
            context = {k: v for k, v in args.items() if k != "letter_text"}
            return decision_audit.markdown(decision_audit.audit(args["letter_text"], context, today))
        if name == "measure_strength":
            kind = args.get("claim_type")
            if kind == "increased_rating":
                return strength.markdown(strength.measure_increase(args, today))
            if kind == "tdiu":
                return strength.markdown(strength.measure_tdiu(args, today))
            return json.dumps({"error": "claim_type must be increased_rating or tdiu"})
    except (KeyError, TypeError, ValueError) as e:
        return json.dumps({"error": f"Bad or missing argument: {e}"})
    return json.dumps({"error": f"Unknown tool {name}"})


def all_tools() -> list[dict]:
    from .rebuttal_session import TOOLS as REBUTTAL

    return TOOLS + REBUTTAL


def openai_tools(tools: list[dict] | None = None) -> list[dict]:
    """The function-calling format ChatGPT and OpenAI-compatible models use."""
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["input_schema"]}} for t in (tools or all_tools())]
