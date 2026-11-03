# Benchmark review viewer

A standalone, read-only, offline tool for inspecting saved AI benchmark results. Select a finding to see three
things side by side: the original source lines, the unchanged raw model output, and the recorded review finding.

It runs no models, makes no network calls, sends no telemetry, repairs nothing, and writes nothing except the report
file you ask for. It is separate from the dashboard, the evidence validation package, and the requirements catalog,
and it integrates with none of them. All examples are fictional.

## Open it without a terminal

- **Demo:** open `examples/demo_report.html` in a browser. Double-clicking it works. It is one self-contained file
  built from the fictional bundles in `examples/bundles/`.
- **Your own bundles:** run `launch.py`, by double-clicking it or with `python benchmark_review_viewer/launch.py`. A
  file dialog lets you pick bundle files, and the report opens in your browser. Without tkinter, the launcher opens
  the demo report and prints the command below.

From a terminal:

```
python -m benchmark_review_viewer build BUNDLE.json [BUNDLE.json ...] --out report.html --open
python -m benchmark_review_viewer check BUNDLE.json [...]     # problems and measures as JSON; exit 1 if problems
python -m benchmark_review_viewer demo
```

## What the viewer shows

**Selected bundles.** Each bundle's file hash and every problem found on loading:
- missing sources;
- stale source hashes;
- broken page, line, fact, or output references;
- altered outputs (hash mismatch);
- omissions that quote output;
- quotes not found in the output;
- scope item-count mismatches.

**Runs.** Compatible runs, meaning the same scope, task, task version, and item set, are compared on separate
measures:

| Measure | What it counts |
| --- | --- |
| Time | Run and item seconds |
| Completion | Complete outputs out of all items |
| Factual acceptance | Facts accepted out of facts reviewed. Rejected, omitted, and not-reviewed counts are shown separately. |
| Source-reference accuracy | Correct references out of references reviewed |
| Automatic checks | Shown separately, labeled as not factual acceptance |

Offline software tests show completion (tests run) and tests passed instead. Sixteen-question baselines, three-record
diagnostics, and offline software tests are never compared with each other or pooled: each keeps its own
denominators. Runs that are not compared are listed with the reason.

**Findings.** One entry per reviewer finding, per unreviewed fact, and per software test, with search and a status
filter. The detail view has three panels:
- **Source:** the document, page, and line numbers, with the cited lines highlighted and two lines of context. It
  warns when the source is missing, the reference is broken, or the hash is stale.
- **Raw model output (unchanged):** the output's highlighted span, an "incomplete" banner for truncated, timed-out,
  empty, or error outputs, and derived observations linked to their span. An omission highlights nothing and says so.
- **Review finding:** expected versus actual, the explanation, the reviewer and date or "Not reviewed", the automatic
  checks (labeled as not factual acceptance), and any problems in the item.

**Keyboard and screens.**
- Tab to the list, then use Up and Down (or j and k), Home, and End.
- Enter jumps to the details, and / jumps to search.
- A skip link and visible focus outlines are provided.
- The layout stacks into one column on narrow screens, with no sideways page scroll.

## Safety

- Evidence is embedded as JSON with `<`, `>`, and `&` escaped. The viewer builds the page with `textContent` only,
  never `innerHTML`, so markup and script-like text in sources or outputs are displayed and never run.
- A Content-Security-Policy allows only the viewer's own script and style, by hash. It blocks network requests,
  images, frames, and forms (`default-src 'none'`, `connect-src 'none'`).
- Only the bundle files you name or pick are read. Folders are refused, and the report cannot be written over an
  input file.

## Bundle format

The schema is documented in `schema/bundle.schema.json`, as `benchmark-review-bundle/1.0`. In brief:

**`run`** has these fields:
- `run_id`, `model`, `task` (`task_id`, `task_version`), and `settings`;
- `scope.kind`: `baseline_16q`, `diagnostic_3record`, or `offline_software_test`;
- `completion`: status, start and finish times, and duration.

**`sources`** may be given inline as pages of lines, or as a `path` to a UTF-8 text file with pages separated by form
feeds. Each source needs the `sha256` of the version the run used. The viewer reports a mismatch as stale.

**`items`**, for baselines and diagnostics, have these fields:
- `question`;
- `expected.facts`, each with a `source_ref` giving the source, page, and lines;
- `response`: `raw_output` exactly as received, `raw_sha256`, and `completion`;
- `auto_validation.checks`;
- `reviews[].findings`:
  - `kind` is `fact` (accepted, rejected, or omitted) or `reference` (correct or incorrect);
  - an optional `output_span` or `actual_quote` locates the finding in the output; an omission never has one;
- `derived` observations, each with `derived_from` pointing to a span of the output.

For software tests, items have `test_name`, `outcome` (pass, fail, error, or skip), `message`, and `log`.

## Fixtures

`examples/make_fixtures.py` writes all fixtures and the demo report. Hashes are computed, never typed, so running it
again gives byte-identical files.

| Bundle | Shows |
| --- | --- |
| `baseline_model_a.json` | A sixteen-question baseline: correct answers; a wrong value from the wrong testing context; an omitted fact; a truncated output; valid JSON with an exact quote but wrong; a reversed side; an incorrect reference; an unreviewed item and an undecided fact; script-like text; a derived observation |
| `baseline_model_b.json` | A compatible run: one wrong answer and one unreviewed item |
| `baseline_model_a_old_task.json` | The same questions under an older task version; not compared |
| `diagnostic_three_records.json` | A three-record diagnostic: a source loaded from a file, an omission, and a timed-out output |
| `software_tests.json` | Offline software tests: pass, fail, error, and skip |
| `broken_references.json` | A missing source file, a stale hash, broken line and fact references, an altered output, an omission that quotes output, and a wrong item count |

## Tests

Run `python -m unittest discover -s benchmark_review_viewer/tests -t .` from the repository root. There are 20 tests,
all offline. They cover:
- correct and incorrect results;
- separate measures;
- valid JSON or an exact quote not implying correctness;
- omitted facts, with no quotation and with the source shown;
- truncated output;
- missing reviews;
- invalid references and sources;
- incompatible experiment scopes and per-scope denominators;
- input files unchanged, by hash;
- folders refused, and inputs never overwritten;
- reproducible fixtures, and the same report from any folder with no local paths embedded;
- escaping of script-like text;
- the Content-Security-Policy;
- no HTML parsing or network calls in the viewer script;
- schema conformance.

The browser test (`tests/browser_check.js`) drives the demo report in Chromium. It checks:
- keyboard navigation;
- each failure type from source to raw output;
- that script-like text is shown but never runs;
- the narrow-screen layout;
- that the page made zero network requests.

It runs when Node and Playwright are installed, and is skipped otherwise.

## Screenshots

These are in `docs/screenshots/`, taken with `node tests/browser_check.js examples/demo_report.html docs/screenshots`:
- `incorrect-result-desktop.png`: a wrong answer, showing the cited source line, the highlighted output, and the
  expected-versus-actual explanation;
- `omission-phone.png`: an omitted fact on a phone-width screen;
- `runs-and-import-report-desktop.png`: the full page, with the import problems, run comparison, not-compared reasons,
  and findings.

## Dependencies and licenses

| What | Needed for | License |
| --- | --- | --- |
| Python 3.10+ standard library | Everything (loading, checking, building, launching) | PSF License |
| A web browser | Viewing the report | (the user's own) |
| tkinter (part of Python, sometimes packaged separately) | The launcher's file dialog only; optional | PSF License, Tcl/Tk license |
| Node.js | Browser test and screenshots only; optional | MIT |
| Playwright for Node | Browser test and screenshots only; optional | Apache-2.0 |
| Chromium (via Playwright) | Browser test and screenshots only; optional | BSD-3-Clause and others |

No third-party code is included or loaded by the report. The repository has no license file; this component adds
none.

## Known limitations

- Output locations are character offsets into `raw_output`. If a bundle's offsets are wrong, the viewer reports them
  as broken but cannot find the intended text.
- Only the latest review for each item counts toward the measures. Earlier reviews are kept in the bundle but not
  shown side by side.
- Compatibility means the same scope, task, task version, and item IDs. Different settings, such as temperature, are
  shown but do not block comparison.
- A bundle is loaded fully into the page, so very large bundles (tens of megabytes) make a heavy report.
- Source files must be text. PDFs and scans have to be converted first, and their hashes recorded against the text.
- The launcher's file dialog needs tkinter. Without it, use the command line or the demo report.
- The checks catch the problems listed above. They do not judge whether a reviewer's finding is itself right.
