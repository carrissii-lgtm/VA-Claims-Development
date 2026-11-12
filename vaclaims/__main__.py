"""Command line: python -m vaclaims <command> ...  (run with -h for the list of commands)."""

import argparse
import json
import signal
import sys
import textwrap
import urllib.request
from pathlib import Path

from . import bva, changes, nexus, schedule
from .cfr import CFR, DATA_DIR, DEFAULT_XML, default_cfr, parse_citation
from .evidence import FACTORS, Evidence
from .documents import load_text
from .ratings import Disability, combined_rating
from .service_connection import THEORIES, assess, find_presumptions

GOVINFO_URL = "https://www.govinfo.gov/bulkdata/ECFR/title-38/ECFR-title38.xml"


def _wrap(text: str, indent: str = "", hanging: str | None = None) -> str:
    return textwrap.fill(text, 100, initial_indent=indent, subsequent_indent=hanging if hanging is not None else indent)


def cmd_cite(args):
    if args.as_of:
        from datetime import date

        from .review_options import law_at

        number, designators = parse_citation(args.citation)
        section = law_at(number, date.fromisoformat(args.as_of))
        print(f"{section.citation} {section.heading} (as of {args.as_of}, from the eCFR)\n")
        for para in (section.paragraph(designators) if designators else section.paragraphs):
            print(_wrap(para) + "\n")
        return
    cfr = default_cfr()
    section = cfr.get(args.citation)
    print(f"{section.citation} {section.heading}\n")
    for para in cfr.quote(args.citation).split("\n"):
        print(_wrap(para) + "\n")
    _, designators = parse_citation(args.citation)
    if not designators and section.table_rows:
        print("Tables:")
        for row in section.table_rows:
            print(_wrap(row, "  ", "      "))


def cmd_search(args):
    for section, snippet in default_cfr().search(args.query, part=args.part, limit=args.limit):
        print(f"§ {section.number}  {section.heading}\n{_wrap(snippet, '    ')}\n")


def cmd_dc(args):
    codes = schedule.load()
    dc = codes.get(args.code)
    if not dc:
        sys.exit(f"No diagnostic code {args.code} in 38 C.F.R. Part 4")
    print(f"DC {dc.code}  {dc.full_title}\n{dc.citation}" + (f"  ({dc.table})" if dc.table else ""))
    for f in dc.formulas:
        print(f"Rated under: {f}")
    for line in dc.instructions:
        print(_wrap(f"Instruction: {line}"))
    if dc.refers_to:
        print("See also: " + ", ".join(f"DC {c}" for c in dc.refers_to))
    for c in dc.criteria:
        rating = ", ".join(f"{k} {v}%" if k != "Rating" else f"{v}%" for k, v in c.ratings.items())
        print(_wrap(" > ".join(c.context[1 if dc.formulas and c.context else 0:] + [c.text]) + f"  [{rating}]", "  - ", "    "))
    for note in dc.notes:
        print(_wrap(note, "  * ", "    "))
    if dc.needs_review:
        print("Needs review: no criteria or rating instruction was found for this code in the regulation text.")


def _parse_disability(token: str) -> Disability:
    parts = token.split(":")
    rating = int(parts[0])
    side = parts[1] if len(parts) > 1 else None
    extremity = parts[2] if len(parts) > 2 else None
    return Disability(rating, token, side, extremity)


def cmd_combine(args):
    result = combined_rating([_parse_disability(t) for t in args.ratings])
    for step in result.steps:
        print(_wrap(step))
    print(f"\nCombined rating: {result.final_rating}%")


def cmd_theory(args):
    cfr = default_cfr()
    if not args.key:
        for t in THEORIES.values():
            print(f"{t.key:20} {t.name} (38 C.F.R. § {t.citation})")
        return
    t = THEORIES[args.key]
    print(f"{t.name} — 38 C.F.R. § {t.citation}\n")
    for i, e in enumerate(t.elements, 1):
        print(_wrap(f"{i}. [{e.key}] {e.requirement} (§ {e.citation})"))
        if e.evidence:
            print(_wrap("Evidence: " + "; ".join(e.evidence), "     "))
        if args.quote:
            print(_wrap(cfr.quote(e.citation)[:1200], "     > "))
    for c in t.cautions:
        print("\n" + _wrap("Caution: " + c))


def cmd_presumptive(args):
    hits = find_presumptions(args.condition)
    if not hits:
        print("Not found on a presumptive list in the regulation text. Check the statute and the exact wording of each list.")
    for theory, item in hits:
        print(f"{theory.name} ({theory.key}): {item}")
        for c in theory.cautions:
            print(_wrap("Caution: " + c, "    "))


def cmd_assess(args):
    data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    evidence = {k: [Evidence(**e) for e in v] for k, v in data["evidence"].items()}
    result = assess(data["theory"], evidence)
    print(f"{result.theory.name}: {'all elements established' if result.met else 'not yet established'}\n")
    for s in result.elements:
        print(f"[{s.status}] {s.element.key} (§ {s.element.citation})")
        print(_wrap(s.detail, "    "))
    if args.verbose:
        from .evidence import weigh
        print("\nWeights:")
        for key, items in evidence.items():
            for e in items:
                w = weigh(e)
                print(f"  {key}: {e.description} — {w.weight}/100 ({'favorable' if e.favorable else 'unfavorable'})")
                for g in w.gaps:
                    print(_wrap(g, "      fix: "))


def cmd_nexus_checklist(args):
    text = nexus.checklist_markdown(args.theory)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(text)


def cmd_nexus_review(args):
    from .evidence import weigh

    result = nexus.review(load_text(args.file), args.theory)
    stance = {True: "favorable", False: "unfavorable", None: "no clear conclusion found"}[result.favorable]
    print(f"Nexus letter review ({args.theory}): opinion is {stance}\n")
    for f in result.findings:
        print(_wrap(f"[{f.status}] {f.item.ask}", "", "       "))
        if f.detail and f.status != "ok":
            print(_wrap(f.detail, "       "))
    if result.favorable is not None:
        w = weigh(Evidence("nexus letter", "medical_opinion", result.favorable, result.suggested_ratings))
        print(f"\nRubric weight if a reviewer confirms these ratings: {w.weight}/100 {result.suggested_ratings}")
    print("\nThis is a text scan; a person must confirm each flag. It cannot judge medical accuracy.")


def cmd_nexus_draft(args):
    from .letter import DraftRefused, Intake, draft

    intake = Intake.from_json(args.intake)
    try:
        result = draft(intake, use_ai=args.ai)
    except ImportError:
        sys.exit("The AI draft needs the anthropic package: pip install anthropic")
    except DraftRefused as e:
        sys.exit(str(e))
    if args.out:
        Path(args.out).write_text(result.text, encoding="utf-8")
        print(f"Wrote draft to {args.out}\n")
    else:
        print(result.text)
    print(f"The draft already covers {len(result.done)} checklist items.")
    if result.not_yet_met:
        print("Not yet met (the clinician must write these):")
        for item in result.not_yet_met:
            print(_wrap(item, "  - ", "    "))
    print(f"\nOpen [DOCTOR: ...] items for the clinician: {len(result.doctor_todo)}")
    for item in result.doctor_todo:
        print(_wrap(item, "  * ", "    "))
    print("\nThe clinician must sign only if the final letter reflects their own medical judgment.")


def cmd_options(args):
    from datetime import date

    from .review_options import PROBLEMS, Situation, choose, court_note, cue_hint

    if args.list_problems:
        for key, text in PROBLEMS.items():
            print(f"{key:22} {text}")
        return
    situation = Situation(args.decision, date.fromisoformat(args.notice_date), args.problem or [], args.pending)
    print(f"{situation.days_since_notice} days since the decision notice "
          f"({'within' if situation.within_one_year else 'past'} the one-year review period).\n")
    for n, o in enumerate(choose(situation), 1):
        status = "" if o.available else "  [not available]"
        print(f"{n}. {o.name} ({o.form}, § {o.citation}){status}")
        for r in o.reasons:
            print(_wrap("fits: " + r, "     ", "       "))
        print(_wrap(o.deadline, "     ", "       "))
        print(_wrap(o.note, "     ", "       ") + "\n")
    for extra in (cue_hint(situation), court_note(situation)):
        if extra:
            print(_wrap(extra) + "\n")


def cmd_cue(args):
    from .review_options import CUE_KINDS, CueAllegation, cue_screen

    if args.list_kinds:
        for key, text in CUE_KINDS.items():
            print(f"{key:30} {text}")
        return
    result = cue_screen(args.decision, args.final, CueAllegation(
        args.description, args.kind, args.outcome_changes, args.undebatable, not args.uses_later_evidence))
    print(("Worth pursuing: " if result.viable else "Not CUE as described: ") + args.description + "\n")
    for r in result.reasons:
        print(_wrap(r, "  - ", "    "))
    print("\n" + _wrap("How to file: " + result.filing))


def cmd_prep(args):
    from .cp_prep import markdown, prep_sheet

    try:
        text = markdown(prep_sheet(args.code))
    except KeyError as e:
        sys.exit(str(e).strip("'\""))
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(text)


def cmd_claim(args):
    from .claim import Claim, markdown, run, write

    report = run(Claim.from_json(args.file))
    if args.out_dir:
        for path in write(report, args.out_dir):
            print(f"Wrote {path}")
    else:
        print(markdown(report))


def cmd_statement_draft(args):
    from .statements import StatementIntake, draft, form_worksheet, memo, review

    intake = StatementIntake.from_json(args.intake)
    text = draft(intake)
    output = (memo(intake, text, authorities=not args.no_authorities) if args.format == "memo"
              else form_worksheet(intake, text))
    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
        print(f"Wrote {args.out}\n")
    else:
        print(output)
    result = review(output, on_form=args.format == "form")
    if result.problems:
        print("Still needed:")
        for f in result.problems:
            print(_wrap(f"[{f.status}] {f.check.ask} {f.detail}", "  - ", "    "))
    if result.open_prompts:
        print(f"\nOpen [WRITER: ...] items: {len(result.open_prompts)}")
        for p in result.open_prompts:
            print(_wrap(p, "  * ", "    "))
    from .statements import AUTHORITY_NOTE

    print("\n" + _wrap(AUTHORITY_NOTE))
    print(f"\n{intake.author_name} must read, correct, sign, and date it before it is submitted.")


def cmd_statement_review(args):
    from .statements import weigh_statement

    text = load_text(args.file)
    weighed = weigh_statement(text, args.element, args.on_form, args.onset)
    result = weighed.review
    print(f"Statement review: {len(result.problems)} issue(s)\n")
    for f in result.findings:
        print(_wrap(f"[{f.status}] {f.check.ask}", "", "       "))
        if f.status != "ok" and f.detail:
            print(_wrap(f.detail, "       "))
    counted = f"{weighed.weight}/100" if weighed.evidence is not None else "not counted"
    print(f"\nProbative weight on {args.element.replace('_', ' ')}: {counted}")
    for r in weighed.reasons:
        print(_wrap(r, "  - ", "    "))
    print("\nHow the Board has weighed lay statements:")
    for s in bva.search(r"\blay (?:statement|evidence|testimony)|competent to (?:report|describe|testify)", limit=2):
        print(_wrap(f"{s.citation}: {s.text}", "  ", "    "))
    print("\nThis is a text scan; a person must confirm each flag.")


def cmd_read_letter(args):
    from datetime import date

    from .decision_letter import ai_read, read
    from .review_options import Situation, choose, cue_hint

    from .documents import load

    document = load(args.file)
    text = document.text
    if document.summary():
        print(document.summary() + "".join(f"\n{n}" for n in document.notes) + "\n")
    try:
        if args.reading:
            import json as _json

            from .decision_letter import verify_reading

            reading = verify_reading(text, _json.loads(Path(args.reading).read_text(encoding="utf-8")))
        else:
            reading = ai_read(text, names=args.name or []) if args.ai else read(text)
    except ImportError:
        sys.exit("The AI reader needs the anthropic package: pip install anthropic")
    print(f"Decision date: {reading.decision_date or 'not found'}\n\nIssues decided:")
    for i in reading.issues:
        print(f"  - {i.text}: {i.outcome}" + (f" ({i.percent}%)" if i.percent is not None else ""))
    print("\nFavorable findings (binding on later reviews unless clearly and unmistakably wrong, § 3.104(c)):")
    for f in reading.favorable_findings or ["none found"]:
        print(_wrap(f + document.cite(f), "  - ", "    "))
    print("\nProblems identified for review: " + (", ".join(reading.problems) or "none found"))
    if reading.decision_date and any(i.outcome == "denied" for i in reading.issues):
        from datetime import datetime

        notice = datetime.strptime(reading.decision_date, "%B %d, %Y").date()
        situation = Situation(args.decision, notice, reading.problems, today=date.today())
        best = next((o for o in choose(situation) if o.available), None)
        if best:
            print(f"\nBest-fitting review option: {best.name} ({best.form}). {best.deadline}")
        if cue_hint(situation):
            print(_wrap(cue_hint(situation)))
    print("\n" + ("AI reading, checked against the letter's text" if args.ai or args.reading else "Pattern matching only")
          + ": read the letter to confirm.")


def cmd_special(args):
    from .special_ratings import SMC_K_TRIGGERS, Facts, screen

    if args.list_losses:
        for k, v in SMC_K_TRIGGERS.items():
            print(f"{k:24} {v}")
        return
    facts = Facts([_parse_disability(t) for t in args.ratings], args.unable_to_work, args.one_common_cause,
                  args.hospitalized, args.convalescence_months, args.unusual, args.housebound, args.aid_attendance,
                  args.loss or [])
    for lead in screen(facts):
        print(_wrap(f"[{lead.status}] {lead.name} (§ {lead.citation}): {lead.reason}", "", "    "))
    print("\nLeads to develop, not determinations.")


def cmd_deadlines(args):
    from datetime import date

    from .deadlines import deadlines, effective_date, ics

    d = lambda v: date.fromisoformat(v) if v else None
    items = deadlines(date.today(), d(args.separation), d(args.intent_to_file), d(args.decision_notice),
                      args.decision, d(args.board_evidence_nod))
    for item in items:
        flag = " (passed)" if item.passed else ""
        print(_wrap(f"{item.due:%B} {item.due.day}, {item.due.year}{flag}: {item.what} (§ {item.citation})", "", "    "))
    if args.claim_received:
        e = effective_date(d(args.claim_received), d(args.separation), d(args.intent_to_file), d(args.entitlement_arose),
                           args.increase)
        print(_wrap(f"\nEstimated effective date: {e.estimate:%B} {e.estimate.day}, {e.estimate.year}. {e.reason} "
                    f"(§ {e.citation}) VA sets the actual date."))
    if args.ics:
        Path(args.ics).write_text(ics(items), encoding="utf-8")
        print(f"\nWrote {args.ics} (import into Google Calendar or any calendar app)")


def cmd_discover(args):
    from datetime import date

    from .discovery import Service, discover

    history = []
    for spec in args.service:
        parts = spec.split(":")
        flags = set(parts[3:])
        history.append(Service(parts[0], date.fromisoformat(parts[1]), date.fromisoformat(parts[2]),
                               "dmz" in flags, "c123" in flags, "pow" in flags))
    found = discover(history)
    if not found:
        print("No presumptive exposure matched this service history.")
    for e in found:
        print(f"{e.name} (§ {e.citation})")
        print(_wrap(e.reason, "  ", "  "))
        if e.conditions:
            print(_wrap("Presumed conditions: " + "; ".join(e.conditions[:14]) + ("; ..." if len(e.conditions) > 14 else ""), "  ", "    "))
        if e.caution:
            print(_wrap("Caution: " + e.caution, "  ", "    "))
        print()
    print("Leads to discuss with a clinician, not diagnoses.")


def cmd_citations(args):
    from .citations import collect, markdown, to_json

    items = collect(include_text=args.text)
    output = to_json(items) if args.format == "json" else markdown(items)
    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(output)


def cmd_rebuttal(args):
    from .rebuttal import RebuttalInput, memo

    text = memo(RebuttalInput.from_json(args.file))
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(text)
    print("Review every point against the record before submitting; the exam checks are a text scan.")


def cmd_exam(args):
    from .exam_review import review_exam

    from .documents import load

    document = load(args.file)
    defects = review_exam(document.text, args.theory, args.section)
    if document.summary():
        print(document.summary() + "".join(f"\n{n}" for n in document.notes))
    opinion_page = document.page_of_pattern(r"(?:at least|more|less) likely than not") if len(document.pages) > 1 else None
    if opinion_page:
        print(f"The opinion is on page {opinion_page}.")
    if not defects:
        print("No likely defects found by the text scan.")
    for d in defects:
        print(_wrap(f"- {d.problem} {d.why} ({'; '.join(d.authority)})", "", "  "))
        print(_wrap(f"Fix: {d.fix}", "  ", "  "))


def cmd_intake(args):
    import json as _json

    from .intake import intake

    results = [intake(f, args.theory, args.onset) for f in args.files]
    if args.json:
        print(_json.dumps([{"file": r.file, "type": r.doc_type.label if r.doc_type else None, "elements": r.elements,
                            "weight": r.weight, "ratings": r.evidence.ratings if r.evidence else None,
                            "favorable": r.evidence.favorable if r.evidence else None, "notes": r.notes}
                           for r in results], indent=1))
        return
    for r in results:
        label = r.doc_type.label if r.doc_type else "Unknown"
        weight = f"{r.weight}/100" if r.weight is not None else "not weighed"
        print(f"{r.file}: {label}; supports {', '.join(r.elements) or 'no element of this theory'}; {weight}")
        for n in r.notes:
            print(_wrap(n, "  - ", "    "))
    print("\nKeyword classification and heuristic weights; confirm each. Keep real documents in private/.")


def cmd_inventory(args):
    from .inventory import from_files, markdown

    rows = from_files(args.theory, args.files, args.onset, args.personal_assault)
    text = markdown(args.theory, rows)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(text)


def cmd_package(args):
    from .package import build, write

    pkg = build(args.claim, args.docs or [], args.tdiu, args.aid_attendance, args.records_release)
    for path in write(pkg, args.out_dir):
        print(f"Wrote {path}")
    print(f"\n{'Ready to file' if pkg.ready else 'Not ready yet'}: "
          f"{sum(c.passed for c in pkg.checks)} of {len(pkg.checks)} checks pass.")
    for c in pkg.checks:
        if not c.passed:
            print(_wrap(f"- {c.item}" + (f": {c.detail}" if c.detail else ""), "", "  "))


def cmd_protect(args):
    from datetime import date

    from .protection import RatedDisability, amputation_cap, overlap_flags, protections, reduction_deadlines

    today = date.today()
    items = []
    for spec in args.rating or []:
        name, rating, since, sc_since, *code = spec.split(":")
        items.append(RatedDisability(name, int(rating), date.fromisoformat(since), date.fromisoformat(sc_since),
                                     code[0] if code else None))
    for p in protections(items, today):
        print(f"{p.name}:")
        for s in p.status or ["no protection yet"]:
            print(_wrap(s, "  - ", "    "))
        for when, text, _ in p.upcoming:
            print(_wrap(f"from {when:%B} {when.day}, {when.year}: {text}", "  - ", "    "))
    if args.proposal_notice:
        print("\nProposed reduction:")
        for when, text, cite in reduction_deadlines(date.fromisoformat(args.proposal_notice)):
            print(f"  - by {when:%B} {when.day}, {when.year}: {text} (§ {cite})")
    codes = [i.code for i in items if i.code] + (args.code or [])
    for flag in overlap_flags(codes):
        print(_wrap(f"\nPossible double-counting, DCs {', '.join(flag.codes)}: {flag.reason} (§ {flag.citation})"))
    if args.extremity and args.amputation_code:
        combined, cap, over = amputation_cap([int(x) for x in args.extremity.split(",")], args.amputation_code)
        verdict = "exceeds" if over else "is within"
        print(_wrap(f"\nAmputation rule: this extremity's combined value {combined} {verdict} the {cap}% rating for "
                    f"amputation at DC {args.amputation_code} (§ 4.68)."))


def cmd_hearing(args):
    from .hearing import Ear, rate

    def ear(spec):
        if not spec:
            return None
        parts = [float(x) for x in spec.split(",")]
        return Ear(dict(zip((1000, 2000, 3000, 4000), parts[:4])), parts[4] if len(parts) > 4 else None)

    percent, steps = rate(ear(args.right), ear(args.left))
    for step in steps:
        print(_wrap(step, "", "  "))
    print(f"\nDC 6100 rating: {percent}%")


def cmd_rebuttal_session(args):
    import json as _json

    from .rebuttal import RebuttalInput
    from .rebuttal_session import Session, call_tool, start

    if args.action == "tools":
        from .rebuttal_session import TOOLS, openai_tools

        print(_json.dumps(openai_tools() if args.format == "openai" else TOOLS, indent=1))
        return
    if args.action == "start":
        session = start(RebuttalInput.from_json(args.input))
        session.save(args.session)
        print(f"Started {args.session} with {len(session.candidates)} points to confirm.")
        print(call_tool(session, "next_question", {}))
        return
    session = Session.load(args.session)
    if args.action == "next":
        result = call_tool(session, "next_question", {})
    elif args.action == "answer":
        result = call_tool(session, "answer_question", {"id": args.id, "confirm": not args.no, "document": args.document,
                                                        "page": args.page, "shows": args.shows, "note": args.note})
    elif args.action == "add":
        result = call_tool(session, "add_user_point", {"text": args.text})
    elif args.out:
        from .rebuttal_session import memo

        Path(args.out).write_text(memo(session), encoding="utf-8")  # local file: the full, unredacted memo
        result = _json.dumps({"wrote": args.out})
    else:
        result = call_tool(session, "render_memo", {})
    session.save(args.session)
    print(result)


def cmd_diary(args):
    from .diary import Diary, Entry, markdown

    path = Path(args.file)
    if args.action == "new":
        Diary(args.veteran, args.code).save(path)
        print(f"Started {path} for DC {args.code}. Keep real diaries in private/.")
        return
    diary = Diary.load(path)
    if args.action == "add":
        diary.add(Entry(args.date, args.symptoms, args.prostrating, args.incapacitating, args.bed_rest,
                        args.hours, args.missed_work_hours, args.treatment))
        diary.save(path)
        print(f"Added {args.date}; {len(diary.entries)} entries.")
        return
    text = markdown(diary)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(text)


def cmd_strength(args):
    from .strength import markdown, measure_file, to_json

    result = measure_file(args.claim, args.docs or [])
    print(to_json(result) if args.json else markdown(result))


def cmd_audit(args):
    from .decision_audit import from_files, markdown, to_json

    result = from_files(args.letter, args.context)
    print(to_json(result) if args.json else markdown(result))


def cmd_chat_tools(args):
    import json as _json

    from .chat_tools import all_tools, openai_tools

    print(_json.dumps(openai_tools() if args.format == "openai" else all_tools(), indent=1))


def cmd_whatif(args):
    from .whatif import markdown, plan

    current = [_parse_disability(t) for t in args.current]
    new = {}
    for item in args.add or []:
        label, _, token = item.rpartition("=")
        d = _parse_disability(token)
        new[label or f"new {len(new) + 1}"] = Disability(d.rating, label, d.side, d.extremity)
    increases = {}
    for item in args.raise_ or []:
        index, _, rating = item.partition("=")
        increases[int(index) - 1] = int(rating)
    print(markdown(*plan(current, new, increases)))


def cmd_secondary(args):
    from .secondary import find, markdown

    for code in args.codes:
        print(markdown(find(code)))


def cmd_deid(args):
    from .deid import Key, deidentify, leftovers, reidentify

    text = Path(args.file).read_text(encoding="utf-8")
    key = Key.load(args.key)
    if args.action == "redact":
        out, key = deidentify(text, args.name or [], key)
        key.save(args.key)
        remaining = leftovers(out)
        if remaining:
            print("Check these, which still look like identifiers: " + "; ".join(remaining))
    else:
        out = reidentify(text, key)
    Path(args.out).write_text(out, encoding="utf-8")
    print(f"Wrote {args.out}. The key stays in {args.key}; never send or commit it. Read the result before sending.")


def cmd_evaluate(args):
    from .evaluate import report, run

    print(report(run(args.folder)))


def cmd_bva(args):
    found = bva.factor_examples(args.factor, args.limit) if args.factor else bva.search(args.pattern, limit=args.limit)
    if args.factor:
        f = FACTORS[args.factor]
        print(_wrap(f.question) + "\n" + "Authority: " + "; ".join(f.authority) + "\n")
    for s in found:
        print(_wrap(f"{s.citation}: {s.text}", "  ") + "\n")


def cmd_build(args):
    cfr = default_cfr()
    codes = schedule.build(cfr)
    print(f"Wrote {schedule.save(codes)} ({len(codes)} codes, {sum(c.needs_review for c in codes.values())} need review)")
    print(f"Wrote {changes.save_snapshot(cfr)} ({len(cfr.sections)} sections)")


def cmd_fetch(args):
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(GOVINFO_URL, timeout=60) as r:
        target.write_bytes(r.read())
    print(f"Downloaded {GOVINFO_URL} to {target}")


def cmd_changes(args):
    old = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))
    new = changes.snapshot(CFR.load(args.xml))
    result = changes.diff(old, new)
    if not result:
        print("No changes to Title 38 since the snapshot.")
        return
    for label, items in (("Added", result.added), ("Removed", result.removed), ("Changed", result.changed)):
        if items:
            print(f"{label} ({len(items)}): " + ", ".join(f"§ {n}" for n in items))
    hit = changes.affected(result, changes.watched_citations())
    if hit:
        print("\nAffects this app:")
        for number, labels in hit.items():
            print(_wrap(f"§ {number}: " + ", ".join(sorted(labels)), "  "))
        print("\nRun `python -m vaclaims build` after replacing the XML to regenerate the derived data.")


def main(argv=None):
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    p = argparse.ArgumentParser(prog="vaclaims", description="VA claim development tools built on 38 C.F.R. Not legal advice.")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("cite", help="quote a regulation, e.g. 3.310(b)")
    s.add_argument("citation")
    s.add_argument("--as-of", help="the text as it read on a past date, YYYY-MM-DD (2017 onward; needs network)")
    s.set_defaults(func=cmd_cite)

    s = sub.add_parser("search", help="full-text search of Title 38")
    s.add_argument("query")
    s.add_argument("--part")
    s.add_argument("--limit", type=int, default=10)
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("dc", help="show a Part 4 diagnostic code and its rating criteria")
    s.add_argument("code")
    s.set_defaults(func=cmd_dc)

    s = sub.add_parser("combine", help="combined rating, e.g. 50 30 10:left:leg 10:right:leg")
    s.add_argument("ratings", nargs="+")
    s.set_defaults(func=cmd_combine)

    s = sub.add_parser("theory", help="list theories of service connection, or show one's elements")
    s.add_argument("key", nargs="?", choices=sorted(THEORIES))
    s.add_argument("--quote", action="store_true", help="include the regulation text for each element")
    s.set_defaults(func=cmd_theory)

    s = sub.add_parser("presumptive", help="check whether a condition is on a presumptive list")
    s.add_argument("condition")
    s.set_defaults(func=cmd_presumptive)

    s = sub.add_parser("assess", help="weigh a claim's evidence against a theory (JSON file; see examples/)")
    s.add_argument("file")
    s.add_argument("-v", "--verbose", action="store_true")
    s.set_defaults(func=cmd_assess)

    s = sub.add_parser("nexus", help="nexus letter checklist for a clinician, or review of a draft letter")
    nsub = s.add_subparsers(dest="action", required=True)
    n = nsub.add_parser("checklist", help="printable checklist for the clinician (presumptive theories usually need no nexus letter)")
    n.add_argument("theory", choices=nexus.ALL)
    n.add_argument("--out", help="write Markdown to this file")
    n.set_defaults(func=cmd_nexus_checklist)
    n = nsub.add_parser("draft", help="draft a letter for the clinician from an intake JSON file (see examples/)")
    n.add_argument("intake")
    n.add_argument("--ai", action="store_true", help="polish the draft with Claude (needs anthropic package and API key)")
    n.add_argument("--out", help="write the draft to this file")
    n.set_defaults(func=cmd_nexus_draft)
    n = nsub.add_parser("review", help="flag gaps in a draft letter (text, PDF, or scanned image)")
    n.add_argument("file")
    n.add_argument("--theory", choices=nexus.ALL, required=True)
    n.set_defaults(func=cmd_nexus_review)

    s = sub.add_parser("claim", help="run a claim file through every step and write one report (see examples/)")
    s.add_argument("file")
    s.add_argument("--out-dir", help="write report.md, cp_prep.md, and any nexus draft to this folder")
    s.set_defaults(func=cmd_claim)

    s = sub.add_parser("read-letter", help="read a VA decision letter (text) and suggest the review option")
    s.add_argument("file")
    s.add_argument("--decision", default="initial", choices=["initial", "supplemental", "higher_level_review", "board"])
    s.add_argument("--ai", action="store_true", help="read with Claude (needs anthropic package and API key); "
                   "identifiers are redacted locally first")
    s.add_argument("--name", action="append", help="a name to redact before --ai sends the letter (repeatable)")
    s.add_argument("--reading", help="JSON reading produced by another AI such as ChatGPT (see prompts/); it is checked "
                                     "against the letter")
    s.set_defaults(func=cmd_read_letter)

    s = sub.add_parser("special", help="screen for TDIU, temporary 100%%, extraschedular, and SMC")
    s.add_argument("ratings", nargs="*", help="service-connected ratings, e.g. 70 30")
    s.add_argument("--unable-to-work", action="store_true")
    s.add_argument("--one-common-cause", action="store_true", help="disabilities share one cause (§ 4.16(a))")
    s.add_argument("--hospitalized", action="store_true", help="hospitalized over 21 days for a service-connected disability")
    s.add_argument("--convalescence-months", type=int, default=0)
    s.add_argument("--unusual", action="store_true", help="the schedule does not capture the disability")
    s.add_argument("--housebound", action="store_true")
    s.add_argument("--aid-attendance", action="store_true")
    s.add_argument("--loss", action="append", help="see --list-losses")
    s.add_argument("--list-losses", action="store_true")
    s.set_defaults(func=cmd_special)

    s = sub.add_parser("deadlines", help="dated deadlines and an estimated effective date")
    for flag in ("separation", "intent-to-file", "decision-notice", "board-evidence-nod", "claim-received",
                 "entitlement-arose"):
        s.add_argument(f"--{flag}", help="YYYY-MM-DD")
    s.add_argument("--decision", default="initial", choices=["initial", "supplemental", "higher_level_review", "board"])
    s.add_argument("--increase", action="store_true", help="the claim is for an increased rating")
    s.add_argument("--ics", help="also write the deadlines to this calendar file")
    s.set_defaults(func=cmd_deadlines)

    s = sub.add_parser("discover", help="presumptive exposures and conditions from service history")
    s.add_argument("--service", action="append", required=True,
                   help="LOCATION:START:END[:dmz][:c123][:pow], e.g. 'Republic of Vietnam:1968-01-01:1968-12-31'")
    s.set_defaults(func=cmd_discover)

    s = sub.add_parser("citations", help="every regulation and court case the toolkit cites, with status")
    s.add_argument("--text", action="store_true", help="include the full text of each regulation paragraph")
    s.add_argument("--format", choices=["md", "json"], default="md")
    s.add_argument("--out")
    s.set_defaults(func=cmd_citations)

    s = sub.add_parser("rebuttal", help="rebuttal memo to a denial or negative exam, from an input JSON (see examples/)")
    s.add_argument("file")
    s.add_argument("--out")
    s.set_defaults(func=cmd_rebuttal)

    s = sub.add_parser("rebuttal-session", help="interactive rebuttal: confirm points one question at a time")
    s.add_argument("action", choices=["start", "next", "answer", "add", "render", "tools"])
    s.add_argument("--format", choices=["anthropic", "openai"], default="openai", help="tool format, for tools")
    s.add_argument("--session", default="private/rebuttal_session.json", help="session file (keep it in private/)")
    s.add_argument("--input", help="rebuttal input JSON, for start")
    s.add_argument("--id", help="point id, for answer")
    s.add_argument("--no", action="store_true", help="the point does not apply")
    s.add_argument("--document", default="")
    s.add_argument("--page", default="")
    s.add_argument("--shows", default="")
    s.add_argument("--note", default="", help="the user's own words")
    s.add_argument("--text", help="the user's own disagreement, for add")
    s.add_argument("--out", help="write the memo here, for render")
    s.set_defaults(func=cmd_rebuttal_session)

    s = sub.add_parser("exam", help="adequacy review of a VA examination report (text)")
    s.add_argument("file")
    s.add_argument("--theory", default="direct")
    s.add_argument("--section", help="Part 4 section of the rated code, e.g. 4.71a for joints and spine")
    s.set_defaults(func=cmd_exam)

    s = sub.add_parser("intake", help="classify uploaded documents (text) and give each a starting weight")
    s.add_argument("files", nargs="+")
    s.add_argument("--theory", default="direct", choices=sorted(THEORIES))
    s.add_argument("--onset", default="", help="symptom onset in the record, e.g. 2015, to check statement dates")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_intake)

    s = sub.add_parser("inventory", help="per-element evidence inventory and records to request")
    s.add_argument("files", nargs="*")
    s.add_argument("--theory", default="direct", choices=sorted(THEORIES))
    s.add_argument("--onset", default="")
    s.add_argument("--personal-assault", action="store_true", help="PTSD stressor is an in-service personal assault")
    s.add_argument("--out")
    s.set_defaults(func=cmd_inventory)

    s = sub.add_parser("package", help="filing package: evidence index, cover memo, forms, pre-submission check")
    s.add_argument("claim", help="claim JSON file (see examples/)")
    s.add_argument("--docs", nargs="*", help="documents to include (text files)")
    s.add_argument("--out-dir", required=True)
    s.add_argument("--tdiu", action="store_true")
    s.add_argument("--aid-attendance", action="store_true")
    s.add_argument("--records-release", action="store_true", help="private records VA should request")
    s.set_defaults(func=cmd_package)

    s = sub.add_parser("protect", help="rating protections, reduction deadlines, double-counting and amputation checks")
    s.add_argument("--rating", action="append", help="NAME:RATING:RATED_SINCE:SC_SINCE[:DC], dates YYYY-MM-DD")
    s.add_argument("--proposal-notice", help="date of a proposed-reduction notice, YYYY-MM-DD")
    s.add_argument("--code", action="append", help="another diagnostic code to check for double-counting")
    s.add_argument("--extremity", help="ratings for one extremity, e.g. 30,20")
    s.add_argument("--amputation-code", help="amputation DC for the elective level, e.g. 5165")
    s.set_defaults(func=cmd_protect)

    s = sub.add_parser("hearing", help="hearing loss rating (DC 6100) from audiogram results")
    s.add_argument("--right", help="dB at 1000,2000,3000,4000 Hz, then speech discrimination %%, e.g. 30,45,60,65,88")
    s.add_argument("--left", help="same for the left ear; omit an ear that is not service connected")
    s.set_defaults(func=cmd_hearing)

    s = sub.add_parser("diary", help="symptom diary: log entries and summarize them against the code's criteria")
    s.add_argument("action", choices=["new", "add", "summary"])
    s.add_argument("file", help="diary JSON file (keep real ones in private/)")
    s.add_argument("--veteran", default="", help="for new")
    s.add_argument("--code", help="diagnostic code, for new")
    s.add_argument("--date", help="YYYY-MM-DD, for add")
    s.add_argument("--symptoms", help="what happened, in the veteran's own words")
    s.add_argument("--prostrating", action="store_true", help="had to stop and lie down")
    s.add_argument("--incapacitating", action="store_true")
    s.add_argument("--bed-rest", action="store_true", help="bed rest prescribed by a physician")
    s.add_argument("--hours", type=float, default=0, help="how long it lasted")
    s.add_argument("--missed-work-hours", type=float, default=0)
    s.add_argument("--treatment", default="")
    s.add_argument("--out", help="write the summary here, for summary")
    s.set_defaults(func=cmd_diary)

    s = sub.add_parser("strength", help="claim strength meters: granted, worth, ready, and the meters behind them")
    s.add_argument("claim", help="claim JSON file (claim_type increased_rating or tdiu, or a service-connection claim)")
    s.add_argument("--docs", nargs="*", help="documents in the file (text; service-connection claims)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_strength)

    s = sub.add_parser("audit", help="overall audit of a decision letter: was each rule applied, and which review fits")
    s.add_argument("letter", help="decision letter (text, PDF, or scanned image)")
    s.add_argument("--context", help="JSON with what was claimed and submitted, dates, ratings, work status")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_audit)

    s = sub.add_parser("chat-tools", help="tool definitions for ChatGPT or Claude: audit, strength, rebuttal session")
    s.add_argument("--format", choices=["anthropic", "openai"], default="openai")
    s.set_defaults(func=cmd_chat_tools)

    s = sub.add_parser("whatif", help="which new claim or increase would raise the combined rating most")
    s.add_argument("current", nargs="*", help="current ratings, as for combine (e.g. 50 30 10:left:leg)")
    s.add_argument("--add", action="append", help="new condition and hoped-for rating, e.g. 'sleep apnea=50'")
    s.add_argument("--raise", dest="raise_", action="append", help="raise a current rating: POSITION=RATING, e.g. 2=50")
    s.set_defaults(func=cmd_whatif)

    s = sub.add_parser("secondary", help="secondary and separately rated conditions the regulation names for a code")
    s.add_argument("codes", nargs="+", help="diagnostic codes, e.g. 8045 5243")
    s.set_defaults(func=cmd_secondary)

    s = sub.add_parser("deid", help="remove identifiers before sending a document to an AI, and restore them after")
    s.add_argument("action", choices=["redact", "restore"])
    s.add_argument("file")
    s.add_argument("--out", required=True)
    s.add_argument("--key", default="private/deid_key.json", help="local key file (keep it in private/)")
    s.add_argument("--name", action="append", help="a person's name to remove (repeatable)")
    s.set_defaults(func=cmd_deid)

    s = sub.add_parser("evaluate", help="measure reader accuracy on cases with recorded correct results")
    s.add_argument("folder", nargs="?", default="examples/eval", help="case folder (real cases: private/eval)")
    s.set_defaults(func=cmd_evaluate)

    s = sub.add_parser("prep", help="C&P exam prep sheet for a diagnostic code")
    s.add_argument("code")
    s.add_argument("--out", help="write Markdown to this file")
    s.set_defaults(func=cmd_prep)

    s = sub.add_parser("options", help="after a decision: which review option fits what went wrong")
    s.add_argument("--decision", choices=["initial", "supplemental", "higher_level_review", "board", "court"], default="initial")
    s.add_argument("--notice-date", default="2000-01-01", help="date on the decision notice, YYYY-MM-DD")
    s.add_argument("--problem", action="append", help="what went wrong (repeatable; see --list-problems)")
    s.add_argument("--pending", action="store_true", help="a review is already pending on this issue")
    s.add_argument("--list-problems", action="store_true")
    s.set_defaults(func=cmd_options)

    s = sub.add_parser("cue", help="screen an alleged clear and unmistakable error in a final decision")
    s.add_argument("description", nargs="?", default="")
    s.add_argument("--decision", choices=["initial", "supplemental", "higher_level_review", "board"], default="initial")
    s.add_argument("--kind", default="law_misapplied", help="see --list-kinds")
    s.add_argument("--final", action="store_true", help="the decision is final")
    s.add_argument("--outcome-changes", action="store_true", help="correcting it would manifestly change the outcome")
    s.add_argument("--undebatable", action="store_true", help="reasonable minds could not differ")
    s.add_argument("--uses-later-evidence", action="store_true", help="relies on evidence or law from after the decision")
    s.add_argument("--list-kinds", action="store_true")
    s.set_defaults(func=cmd_cue)

    s = sub.add_parser("statement", help="statements in support (21-4138) and lay/witness statements (21-10210)")
    ssub = s.add_subparsers(dest="action", required=True)
    n = ssub.add_parser("draft", help="draft a statement from an intake JSON file (see examples/)")
    n.add_argument("intake")
    n.add_argument("--format", choices=["memo", "form"], default="memo",
                   help="memo: a certified memorandum (§ 3.200(b)); form: where each part goes on the VA form")
    n.add_argument("--no-authorities", action="store_true", help="leave out the legal authority block")
    n.add_argument("--out")
    n.set_defaults(func=cmd_statement_draft)
    n = ssub.add_parser("review", help="flag what weakens a written statement (plain text file)")
    n.add_argument("file")
    n.add_argument("--on-form", action="store_true", help="the text will go on the VA form, which has its own certification")
    n.add_argument("--element", default="current_disability",
                   help="the claim element it supports, e.g. in_service, current_disability, nexus")
    n.add_argument("--onset", default="", help="symptom onset in the record, e.g. 2015, to check consistency")
    n.set_defaults(func=cmd_statement_review)

    s = sub.add_parser("bva", help="Board reasoning sentences by rubric factor or pattern")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--factor", choices=sorted(FACTORS))
    g.add_argument("--pattern")
    s.add_argument("--limit", type=int, default=5)
    s.set_defaults(func=cmd_bva)

    s = sub.add_parser("build", help="regenerate data/derived from the Title 38 XML")
    s.set_defaults(func=cmd_build)

    s = sub.add_parser("fetch", help="download the latest Title 38 XML from govinfo")
    s.add_argument("--out", default=str(DATA_DIR / "govinfo" / "ECFR-title38.new.xml"))
    s.set_defaults(func=cmd_fetch)

    s = sub.add_parser("changes", help="compare a Title 38 XML edition against the saved snapshot")
    s.add_argument("xml", nargs="?", default=str(DEFAULT_XML))
    s.add_argument("--snapshot", default=str(changes.DEFAULT_SNAPSHOT))
    s.set_defaults(func=cmd_changes)

    args = p.parse_args(argv)
    try:
        args.func(args)
    except RuntimeError as e:  # a missing optional library (PDF or OCR) explains how to install it
        sys.exit(str(e))


if __name__ == "__main__":
    main()
