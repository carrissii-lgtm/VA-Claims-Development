"""Interactive rebuttal session: the program proposes rebuttal points from the documents, asks the user one question at
a time to confirm each, and renders a memo from confirmed points only. A chat interface (Claude, ChatGPT, or the
terminal) drives it through the functions in TOOLS; the program owns the rules, the chat only asks and records.

Guardrails: nothing enters the memo unless the user confirmed it; every confirmed point carries a document page or the
user's own statement; legal authority comes only from this toolkit's verified citations.
"""

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .decision_letter import read
from .exam_review import review_exam
from .rebuttal import Point, RebuttalInput, render

PROPOSED, CONFIRMED, DROPPED = "proposed", "confirmed", "dropped"


@dataclass
class Candidate:
    id: str
    kind: str
    va_said: str
    why_wrong: str
    authority: list[str]
    question: str
    status: str = PROPOSED
    evidence: list[str] = field(default_factory=list)
    user_note: str = ""
    needs_page: bool = False


@dataclass
class Session:
    input: dict
    findings: list[str]
    candidates: list[Candidate]

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: str | Path) -> "Session":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data["input"], data["findings"], [Candidate(**c) for c in data["candidates"]])

    def get(self, cid: str) -> Candidate:
        return next(c for c in self.candidates if c.id == cid)


def start(inp: RebuttalInput) -> Session:
    """Candidate points from the decision letter and exam report, each with the question that would confirm it."""
    letter = read((inp.base_dir / inp.decision_letter).read_text(encoding="utf-8")) if inp.decision_letter else None
    cands: list[Candidate] = []
    add = lambda **kw: cands.append(Candidate(id=f"p{len(cands) + 1}", **kw))
    if letter and "missing_evidence" in letter.problems:
        add(kind="overlooked", va_said="The decision says the evidence does not show the condition or its link to "
            "service.", why_wrong="The record already contains evidence VA did not address.",
            authority=["38 C.F.R. § 3.2601(f)", "38 C.F.R. § 3.2601(i)", "38 C.F.R. § 3.303(a)"],
            question="Do your records already show treatment, surgery, or a diagnosis for this condition that the "
                     "decision did not mention? If yes, which document and page, and what does it show?",
            needs_page=True)
        add(kind="records_not_obtained", va_said="VA decided the claim without some of your records.",
            why_wrong="VA must make efforts to obtain relevant federal records, including service records; deciding "
                      "without them is a duty-to-assist error.",
            authority=["38 C.F.R. § 3.159(c)(2)", "38 C.F.R. § 3.2601(g)"],
            question="Are any service, VA, or other federal records missing from what VA considered? If yes, which?")
        if not inp.exam_report:
            add(kind="exam_owed", va_said="The claim was denied without a VA examination or opinion.",
                why_wrong="With an in-service event or service-connected disability, persistent or recurrent symptoms, "
                          "and an indication they may be associated, VA must provide an examination or opinion.",
                authority=["38 C.F.R. § 3.159(c)(4)(i)"],
                question="Have your symptoms continued or come back since service? Briefly describe them.")
        add(kind="surgical_residuals", va_said="The decision found no current diagnosed disability.",
            why_wrong="In-service surgery leaves residuals that are current disabilities, including surgical scars "
                      "rated under the skin schedule and any limitation of function.",
            authority=["38 C.F.R. § 4.118 (DCs 7800-7805)", "38 C.F.R. § 3.303(a)"],
            question="Did you have surgery in service for this condition? If yes, do you have scars or lasting "
                     "limitations from it?")
    if inp.exam_report:
        text = (inp.base_dir / inp.exam_report).read_text(encoding="utf-8")
        for d in review_exam(text, inp.theory, inp.section):
            add(kind=f"exam:{d.key}", va_said=f"The VA examination: {d.problem[0].lower()}{d.problem[1:]}",
                why_wrong=f"{d.why} {d.fix}", authority=list(d.authority),
                question=f"The exam report appears to have this problem: {d.problem} Does that match your exam? "
                         "Anything to add about what happened at the exam?")
    raw = {k: (str(v) if isinstance(v, Path) else v) for k, v in asdict(inp).items()}
    return Session(raw, letter.favorable_findings if letter else [], cands)


def next_question(s: Session) -> Candidate | None:
    return next((c for c in s.candidates if c.status == PROPOSED), None)


def answer(s: Session, cid: str, confirm: bool, document: str = "", page: str = "", shows: str = "",
           note: str = "") -> Candidate:
    """Record the user's answer. A point is confirmed only with a document page (where needed) or the user's words."""
    c = s.get(cid)
    if not confirm:
        c.status = DROPPED
        return c
    if c.needs_page and not (document and page):
        c.user_note = note or c.user_note
        raise ValueError("This point needs the document and page that show it.")
    if document:
        c.evidence.append(f"{document}, page {page}" if page else document)
        if shows:
            c.why_wrong = f"The record already contains {document}" + (f", page {page}," if page else ",") + \
                          f" which shows {shows}. This evidence was before VA and was not addressed."
    c.user_note = note
    if not c.evidence and not note:
        raise ValueError("Add the supporting document or a short statement in your own words.")
    c.status = CONFIRMED
    return c


_USER_KINDS = (
    (r"exam|examiner|C&P|looked at me|minutes", "exam:user", "The VA examination was inadequate.",
     ["38 C.F.R. § 4.2", "Nieves-Rodriguez v. Peake, 22 Vet. App. 295 (2008)"]),
    (r"records? (?:show|say)|ignored|overlooked|didn't (?:read|look)", "overlooked",
     "The decision did not address evidence in the record.", ["38 C.F.R. § 3.2601(f)", "38 C.F.R. § 3.2601(i)"]),
    (r"statement|buddy|wife|husband|spouse|witness", "lay_evidence",
     "The decision did not weigh the lay statements.", ["38 C.F.R. § 3.159(a)(2)",
                                                       "Buchanan v. Nicholson, 451 F.3d 1331 (Fed. Cir. 2006)"]),
)


def add_user_point(s: Session, text: str) -> Candidate:
    """Turn the user's own disagreement into a point to confirm, matched to a known kind where possible."""
    for pattern, kind, va_said, authority in _USER_KINDS:
        if re.search(pattern, text, re.I):
            break
    else:
        kind, va_said, authority = "weighing", "The decision weighed the evidence against the claim.", ["38 C.F.R. § 3.102"]
    c = Candidate(f"u{sum(x.id.startswith('u') for x in s.candidates) + 1}", kind, va_said, text, authority,
                  "What document, page, or first-hand fact supports this?" + (
                      " Note: a disagreement with how evidence was weighed can be raised in a review, but it is not "
                      "clear and unmistakable error (§ 20.1403(d)(3))." if kind == "weighing" else ""),
                  needs_page=kind == "overlooked")
    s.candidates.append(c)
    return c


def memo(s: Session) -> str:
    inp = RebuttalInput(**{**s.input, "base_dir": Path(s.input.get("base_dir", "."))})
    points = [Point(c.va_said, c.why_wrong + (f" In the veteran's words: {c.user_note}" if c.user_note else ""),
                    c.authority, c.evidence) for c in s.candidates if c.status == CONFIRMED]
    warnings = [] if points else ["No points have been confirmed yet."]
    pending = [c.id for c in s.candidates if c.status == PROPOSED]
    if pending:
        warnings.append(f"Unanswered points left out of this memo: {', '.join(pending)}.")
    return render(inp, s.findings, points, warnings)


# Function definitions for a chat model's tool use (Claude or ChatGPT), mapped to the functions above.
TOOLS = [
    {"name": "next_question", "description": "Get the next unconfirmed rebuttal point and the question to ask the user.",
     "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "answer_question", "description": "Record the user's answer to a point. Confirm only with the user's "
     "explicit yes and a document page or their own statement; never on the model's own judgment.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["id", "confirm"],
                      "properties": {"id": {"type": "string"}, "confirm": {"type": "boolean"},
                                     "document": {"type": "string"}, "page": {"type": "string"},
                                     "shows": {"type": "string"}, "note": {"type": "string"}}}},
    {"name": "add_user_point", "description": "Add a disagreement the user raised in their own words.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["text"],
                      "properties": {"text": {"type": "string"}}}},
    {"name": "render_memo", "description": "Render the rebuttal memo from confirmed points only, for the user to review.",
     "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}},
]


def call_tool(s: Session, name: str, args: dict) -> str:
    """Run one tool call against the session and return text for the chat model. The result is redacted
    (`vaclaims.cloud_gate.scrub`), including the veteran's name, because it may go to a cloud model and can quote the
    local decision letter and exam report. `python -m vaclaims rebuttal` renders the full memo locally."""
    from .cloud_gate import scrub

    return scrub(_run_tool(s, name, args), [s.input.get("veteran_name") or ""])


def _run_tool(s: Session, name: str, args: dict) -> str:
    try:
        if name == "next_question":
            c = next_question(s)
            return json.dumps({"id": c.id, "question": c.question, "va_said": c.va_said} if c else {"done": True})
        if name == "answer_question":
            c = answer(s, args["id"], args["confirm"], args.get("document", ""), args.get("page", ""),
                       args.get("shows", ""), args.get("note", ""))
            return json.dumps({"id": c.id, "status": c.status})
        if name == "add_user_point":
            c = add_user_point(s, args["text"])
            return json.dumps({"id": c.id, "question": c.question})
        if name == "render_memo":
            return memo(s)
    except (KeyError, StopIteration) as e:
        return json.dumps({"error": f"Unknown point or argument: {e}"})
    except ValueError as e:
        return json.dumps({"error": str(e)})
    return json.dumps({"error": f"Unknown tool {name}"})


def openai_tools() -> list[dict]:
    """The same tools in the function-calling format ChatGPT and OpenAI-compatible models use."""
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["input_schema"]}} for t in TOOLS]
