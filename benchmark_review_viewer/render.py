"""Write the viewer: one self-contained, read-only HTML file.

Safety:
- Bundle content is embedded as JSON inside <script type="application/json"> with <, >, &, U+2028 and U+2029
  escaped, so no bundle text can close the tag or run.
- The page script builds the view with createElement and textContent only (never innerHTML), so evidence is shown as
  text, including anything that looks like markup or script.
- A Content-Security-Policy allows only this file's own script and style (by hash) and blocks network requests,
  images, frames, forms, and every other script.
"""

import base64
import hashlib
import json

from . import VIEWER_VERSION
from .bundle import Bundle
from .review import compare, entries

STYLE = """
:root{--bg:#fbfbfa;--fg:#1d1d1b;--muted:#5d5d58;--line:#d9d8d2;--panel:#fff;--accent:#1f5fa8;--mark:#ffe58a;
--bad:#a3261b;--good:#1f6b35;--warn:#8a5a00;--cited:#eef4fb}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecebe6;--muted:#a9a8a1;--line:#3a3a36;--panel:#1f1f1d;
--accent:#7fb2ee;--mark:#6b5600;--bad:#ff8f84;--good:#8fd6a0;--warn:#f0c46a;--cited:#1e2a38}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
a.skip{position:absolute;left:-999px}a.skip:focus{left:16px;top:8px;background:var(--panel);padding:6px;z-index:9}
header,main{max-width:1280px;margin:0 auto;padding:0 16px}
header{padding-top:16px}h1{font-size:1.4rem;margin:0 0 4px}h2{font-size:1.1rem;margin:24px 0 8px}
h3{font-size:1rem;margin:0 0 6px}.notice{color:var(--muted);margin:0 0 8px}
section.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px;margin:8px 0;
overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.92rem}th,td{text-align:left;padding:4px 8px;
border-bottom:1px solid var(--line);vertical-align:top}th{font-weight:600}
.layout{display:grid;grid-template-columns:minmax(260px,340px) 1fr;gap:16px;align-items:start}
.list{list-style:none;margin:0;padding:0;max-height:70vh;overflow-y:auto;border:1px solid var(--line);
border-radius:8px;background:var(--panel)}
.list li{padding:8px 10px;border-bottom:1px solid var(--line);cursor:pointer}
.list li[aria-selected=true]{background:var(--cited);outline:2px solid var(--accent);outline-offset:-2px}
.list li:focus{outline:3px solid var(--accent);outline-offset:-3px}
.small{font-size:.85rem;color:var(--muted)}
.panel,.small,#detail h2,dd,li{overflow-wrap:anywhere}
.badge{display:inline-block;padding:0 6px;border-radius:4px;border:1px solid currentColor;font-size:.8rem;
font-weight:600}
.s-accepted,.s-correct,.s-pass{color:var(--good)}.s-rejected,.s-incorrect,.s-fail,.s-error,.s-omitted{color:var(--bad)}
.s-not_reviewed,.s-skip{color:var(--warn)}
.panels{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px;min-width:0}
pre{white-space:pre-wrap;word-break:break-word;margin:0;font:13px/1.45 ui-monospace,Menlo,Consolas,monospace}
mark{background:var(--mark);color:inherit}
ol.src{margin:0;padding:0;list-style:none;font:13px/1.45 ui-monospace,Menlo,Consolas,monospace}
ol.src li{display:grid;grid-template-columns:3.2em 1fr;gap:6px;white-space:pre-wrap;word-break:break-word}
ol.src li.cited{background:var(--cited);font-weight:600}
.warn{border-left:4px solid var(--warn);padding:4px 8px;margin:6px 0}
.bad{border-left:4px solid var(--bad);padding:4px 8px;margin:6px 0}
.controls{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}
input,select{font:inherit;padding:4px 6px;background:var(--panel);color:var(--fg);border:1px solid var(--line);
border-radius:4px}
input:focus,select:focus{outline:3px solid var(--accent)}
dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 10px;margin:0}dt{font-weight:600}dd{margin:0}
@media (max-width:900px){.panels{grid-template-columns:1fr}}
@media (max-width:700px){.layout{grid-template-columns:1fr}.list{max-height:40vh}}
"""

SCRIPT = r"""
(function(){
"use strict";
var DATA = JSON.parse(document.getElementById("data").textContent);
function el(tag, attrs, children){
  var e = document.createElement(tag);
  if (attrs) Object.keys(attrs).forEach(function(k){
    if (k === "text") e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]);
  });
  (children || []).forEach(function(c){ if (c !== null && c !== undefined) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
  return e;
}
function txt(v){ return (v === null || v === undefined || v === "") ? "—" : String(v); }
function badge(status){ return el("span", {"class": "badge s-" + String(status).replace(/[^a-z_]/g, ""), text: String(status).replace(/_/g, " ")}); }
function frac(f){ return f ? f.display : "—"; }

// Import report
var imp = document.getElementById("imports");
DATA.bundles.forEach(function(b){
  var card = el("section", {"class": "card"}, [
    el("h3", {text: b.name}),
    el("p", {"class": "small", text: "Run " + txt(b.run_id) + " · file SHA-256 " + b.file_sha256 + " (read only, unchanged)"})
  ]);
  if (!b.problems.length) card.appendChild(el("p", {text: "No problems found when loading."}));
  else {
    var ul = el("ul");
    b.problems.forEach(function(p){
      ul.appendChild(el("li", {}, [el("strong", {text: p.code}), " ", txt(p.item_id ? "[" + p.item_id + "] " : ""), p.message]));
    });
    card.appendChild(ul);
  }
  imp.appendChild(card);
});

// Comparison
var cmp = document.getElementById("comparison");
DATA.comparison.groups.forEach(function(g){
  var card = el("section", {"class": "card"}, [
    el("h3", {text: g.scope_label + " · task " + txt(g.task_id) + " v" + txt(g.task_version) + " · " + g.item_count + " items"}),
    el("p", {"class": "small", text: g.runs.length > 1 ? "These runs are compatible and are compared below. Each measure has its own denominator." : "Only one run with this scope, task, and item set; nothing to compare it with."})
  ]);
  var soft = g.scope_kind === "offline_software_test";
  var head = soft ? ["Run", "Model", "Run status", "Time (s)", "Completion (tests run)", "Tests passed (of run)", "Skipped"]
                  : ["Run", "Model", "Run status", "Time (s)", "Completion (complete outputs)", "Factual acceptance (accepted of reviewed facts)", "Not reviewed facts", "Reference accuracy (correct of reviewed)", "Automatic checks (not acceptance)"];
  var table = el("table", {}, [el("thead", {}, [el("tr", {}, head.map(function(h){ return el("th", {scope: "col", text: h}); }))])]);
  var tb = el("tbody");
  g.runs.forEach(function(r){
    var model = r.model ? txt(r.model.name) + " " + txt(r.model.version) : "—";
    var cells = soft ? [r.run_id, model, r.run_status, txt(r.time.run_seconds), frac(r.completion), frac(r.tests_passed), txt(r.skipped)]
      : [r.run_id, model, r.run_status, txt(r.time.run_seconds), frac(r.completion),
         frac(r.factual_acceptance) + " (rejected " + r.factual_acceptance.rejected + ", omitted " + r.factual_acceptance.omitted + ")",
         String(r.factual_acceptance.not_reviewed), frac(r.reference_accuracy),
         r.automatic_checks.pass + " pass, " + r.automatic_checks.fail + " fail"];
    tb.appendChild(el("tr", {}, cells.map(function(c){ return el("td", {text: txt(c)}); })));
  });
  table.appendChild(tb);
  card.appendChild(table);
  cmp.appendChild(card);
});
if (DATA.comparison.not_compared.length) {
  var nc = el("section", {"class": "card"}, [el("h3", {text: "Not compared"})]);
  var ul = el("ul");
  DATA.comparison.not_compared.forEach(function(n){
    ul.appendChild(el("li", {text: n.runs_a.join(", ") + " vs " + n.runs_b.join(", ") + ": " + n.reasons.join("; ") + "."}));
  });
  nc.appendChild(ul);
  cmp.appendChild(nc);
}

// Findings list and detail
var list = document.getElementById("findings");
var detail = document.getElementById("detail");
var filter = document.getElementById("filter");
var statusSel = document.getElementById("status");
var shown = [];
var statuses = {};
DATA.entries.forEach(function(e){ statuses[e.status] = true; });
Object.keys(statuses).sort().forEach(function(s){ statusSel.appendChild(el("option", {value: s, text: s.replace(/_/g, " ")})); });

function renderList(){
  var q = filter.value.toLowerCase(), st = statusSel.value;
  while (list.firstChild) list.removeChild(list.firstChild);
  shown = DATA.entries.filter(function(e){
    var hay = [e.bundle, e.run_id, e.item_id, e.title, e.status, e.scope_label].join(" ").toLowerCase();
    return (!st || e.status === st) && (!q || hay.indexOf(q) >= 0);
  });
  shown.forEach(function(e, i){
    var li = el("li", {role: "option", id: "opt-" + i, tabindex: i === 0 ? "0" : "-1", "aria-selected": "false"}, [
      badge(e.status), " ", el("strong", {text: txt(e.item_id)}), " ", el("span", {text: txt(e.title)}),
      el("div", {"class": "small", text: e.scope_label + " · " + txt(e.run_id)})
    ]);
    li.addEventListener("click", function(){ select(i, true); });
    list.appendChild(li);
  });
  document.getElementById("count").textContent = shown.length + " of " + DATA.entries.length + " entries";
  if (shown.length) select(0, false); else { while (detail.firstChild) detail.removeChild(detail.firstChild); detail.appendChild(el("p", {text: "No entries match."})); }
}
var current = -1;
function select(i, focus){
  if (i < 0 || i >= shown.length) return;
  var items = list.children;
  if (current >= 0 && items[current]) { items[current].setAttribute("aria-selected", "false"); items[current].tabIndex = -1; }
  current = i;
  items[i].setAttribute("aria-selected", "true"); items[i].tabIndex = 0;
  list.setAttribute("aria-activedescendant", items[i].id);
  if (focus) items[i].focus();
  items[i].scrollIntoView({block: "nearest"});
  showDetail(shown[i]);
}
list.addEventListener("keydown", function(ev){
  var k = ev.key;
  if (k === "ArrowDown" || k === "j") { select(Math.min(current + 1, shown.length - 1), true); ev.preventDefault(); }
  else if (k === "ArrowUp" || k === "k") { select(Math.max(current - 1, 0), true); ev.preventDefault(); }
  else if (k === "Home") { select(0, true); ev.preventDefault(); }
  else if (k === "End") { select(shown.length - 1, true); ev.preventDefault(); }
  else if (k === "Enter") { detail.focus(); ev.preventDefault(); }
});
document.addEventListener("keydown", function(ev){
  if (ev.key === "/" && document.activeElement !== filter) { filter.focus(); ev.preventDefault(); }
});
filter.addEventListener("input", renderList);
statusSel.addEventListener("change", renderList);

function sourcePanel(e){
  var p = el("div", {"class": "panel"}, [el("h3", {text: "Source"})]);
  var s = e.source;
  if (!s) { p.appendChild(el("p", {text: "Not applicable to this entry."})); return p; }
  p.appendChild(el("p", {"class": "small", text: txt(s.document) + " · source " + txt(s.source_id) + " · page " + txt(s.page) + " · lines " + txt(s.line_start) + "–" + txt(s.line_end)}));
  var msgs = {source_missing: "The source file is missing; the cited lines cannot be shown.", reference_broken: "The cited page or lines do not exist in this source.",
              unknown_source: "The reference names a source that is not in the bundle.", no_reference: "No source reference was recorded.",
              stale: "The source changed since the run (hash mismatch); these lines may differ from what the model saw."};
  if (msgs[s.status]) p.appendChild(el("div", {"class": s.status === "stale" ? "warn" : "bad", text: msgs[s.status]}));
  if (s.lines && s.lines.length) {
    var ol = el("ol", {"class": "src", "aria-label": "Source lines"});
    s.lines.forEach(function(l){
      ol.appendChild(el("li", {"class": l.cited ? "cited" : ""}, [el("span", {"class": "small", text: "L" + l.line}), el("span", {text: l.text})]));
    });
    p.appendChild(ol);
  }
  if (s.recorded_sha256) p.appendChild(el("p", {"class": "small", text: "Recorded SHA-256 " + s.recorded_sha256 + (s.current_sha256 && s.current_sha256 !== s.recorded_sha256 ? "; current " + s.current_sha256 : "")}));
  return p;
}
function outputPanel(e){
  var p = el("div", {"class": "panel"}, [el("h3", {text: e.kind === "test" ? "Test log (raw)" : "Raw model output (unchanged)"})]);
  if (e.completion && e.completion !== "complete") p.appendChild(el("div", {"class": "bad", text: "Incomplete output: " + e.completion + ". Shown exactly as received; nothing was repaired or completed."}));
  var o = e.output;
  if (o.note) p.appendChild(el("div", {"class": "warn", text: o.note}));
  if (o.status === "missing") { p.appendChild(el("p", {text: "No raw output is stored."})); return p; }
  var pre = el("pre", {tabindex: "0", "aria-label": "Raw output"});
  o.segments.forEach(function(sg){ pre.appendChild(sg.mark ? el("mark", {text: sg.text}) : document.createTextNode(sg.text)); });
  p.appendChild(pre);
  if (e.raw_sha256) p.appendChild(el("p", {"class": "small", text: "Recorded SHA-256 " + e.raw_sha256}));
  if (e.derived && e.derived.length) {
    p.appendChild(el("h3", {text: "Derived observations (from this output)"}));
    var ul = el("ul");
    e.derived.forEach(function(d){ ul.appendChild(el("li", {text: txt(d.observation) + " (characters " + (d.derived_from ? d.derived_from.start + "–" + d.derived_from.end : "?") + ")"})); });
    p.appendChild(ul);
  }
  return p;
}
function findingPanel(e){
  var p = el("div", {"class": "panel"}, [el("h3", {text: e.kind === "test" ? "Test result" : "Review finding"})]);
  var dl = el("dl");
  function row(k, v){ dl.appendChild(el("dt", {text: k})); dl.appendChild(el("dd", {text: txt(v)})); }
  row("Status", String(e.status).replace(/_/g, " "));
  if (e.kind !== "test") {
    row("Kind", e.kind);
    row("Expected", e.expected);
    row("Actual", e.status === "omitted" ? "(nothing — omitted from the output)" : e.actual);
    row("Explanation", e.explanation);
    row("Reviewer", e.reviewer ? e.reviewer + (e.reviewed_at ? " (" + e.reviewed_at + ")" : "") : "Not reviewed");
  } else {
    row("Message", e.explanation);
  }
  p.appendChild(dl);
  if (e.auto_checks && e.auto_checks.length) {
    p.appendChild(el("h3", {text: "Automatic checks (format and quotation only; not factual acceptance)"}));
    var ul = el("ul");
    e.auto_checks.forEach(function(c){ ul.appendChild(el("li", {}, [badge(c.result), " ", txt(c.check_id) + ": " + txt(c.detail)])); });
    p.appendChild(ul);
  }
  if (e.problems && e.problems.length) {
    p.appendChild(el("h3", {text: "Problems in this item"}));
    var pl = el("ul");
    e.problems.forEach(function(x){ pl.appendChild(el("li", {}, [el("strong", {text: x.code}), " " + x.message])); });
    p.appendChild(pl);
  }
  return p;
}
function showDetail(e){
  while (detail.firstChild) detail.removeChild(detail.firstChild);
  detail.appendChild(el("h2", {}, [badge(e.status), " ", txt(e.item_id) + " · " + txt(e.title)]));
  var m = e.model ? txt(e.model.name) + " " + txt(e.model.version) : "—";
  detail.appendChild(el("p", {"class": "small", text: e.scope_label + " · run " + txt(e.run_id) + " · " + m + " · " + e.bundle}));
  if (e.question) detail.appendChild(el("p", {}, [el("strong", {text: "Question: "}), e.question]));
  detail.appendChild(el("div", {"class": "panels"}, [sourcePanel(e), outputPanel(e), findingPanel(e)]));
}
renderList();
document.getElementById("generated").textContent = "Viewer " + DATA.viewer_version + " · generated " + DATA.generated_at + " · " + DATA.bundles.length + " bundle(s) selected";
})();
"""

BODY = """<a class="skip" href="#detail">Skip to the selected finding</a>
<header>
<h1>Benchmark review viewer</h1>
<p class="notice">Read only and offline. Evidence is shown as plain text; nothing in it runs. Valid JSON or an exact
quote does not mean a fact is correct: only an independent reviewer's finding counts as acceptance.</p>
<p class="small" id="generated"></p>
</header>
<main>
<h2>Selected bundles</h2><div id="imports"></div>
<h2>Runs</h2><div id="comparison"></div>
<h2 id="findings-label">Findings</h2>
<div class="controls">
<label>Search <input id="filter" type="search" placeholder="Press / to search"></label>
<label>Status <select id="status"><option value="">All</option></select></label>
<span class="small" id="count" aria-live="polite"></span>
</div>
<div class="layout">
<ul class="list" id="findings" role="listbox" aria-labelledby="findings-label" tabindex="-1"></ul>
<section id="detail" tabindex="-1" aria-live="polite" aria-label="Selected finding"></section>
</div>
<p class="small">Keys: Tab to the list, then Up and Down (or j and k) to move, Home and End, Enter to jump to the
details, / to search.</p>
</main>"""


def _csp_hash(text: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode() + "'"


def embed_json(data) -> str:
    text = json.dumps(data, ensure_ascii=False, sort_keys=True)
    for a, b in (("&", "\\u0026"), ("<", "\\u003c"), (">", "\\u003e"), (" ", "\\u2028"), (" ", "\\u2029")):
        text = text.replace(a, b)
    return text


def data_for(bundles: list[Bundle], generated_at: str) -> dict:
    return {"viewer_version": VIEWER_VERSION, "generated_at": generated_at,
            # Only the file name is embedded: an absolute path would expose local folder names (such as a user name)
            # in a shared report and make the same inputs give different reports on different machines.
            "bundles": [{"name": b.name, "file_sha256": b.file_sha256,
                         "run_id": b.run.get("run_id"), "problems": [p.to_dict() for p in b.problems]}
                        for b in bundles],
            "comparison": compare(bundles), "entries": entries(bundles)}


def render(bundles: list[Bundle], generated_at: str) -> str:
    csp = (f"default-src 'none'; script-src {_csp_hash(SCRIPT)}; style-src {_csp_hash(STYLE)}; img-src 'none'; "
           "connect-src 'none'; font-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'")
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<meta http-equiv=\"Content-Security-Policy\" content=\"{csp}\">\n"
            "<meta name=\"referrer\" content=\"no-referrer\">\n<title>Benchmark review viewer</title>\n"
            f"<style>{STYLE}</style>\n</head>\n<body>\n{BODY}\n"
            f"<script type=\"application/json\" id=\"data\">{embed_json(data_for(bundles, generated_at))}</script>\n"
            f"<script>{SCRIPT}</script>\n</body>\n</html>\n")
