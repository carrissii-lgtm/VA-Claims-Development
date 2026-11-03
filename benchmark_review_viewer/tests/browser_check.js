// Drives the generated report in a real browser (Playwright, Chromium) and prints JSON results.
// Usage: node browser_check.js REPORT.html [SCREENSHOT_DIR]
// Used by test_viewer.py when Node and Playwright are installed; also makes the README screenshots.
const { chromium } = require("playwright");
const path = require("path");

(async () => {
  const report = "file://" + path.resolve(process.argv[2]);
  const shots = process.argv[3];
  const browser = await chromium.launch();
  const out = {};
  const requests = [];
  const errors = [];

  async function open(viewport) {
    const page = await browser.newPage({ viewport, deviceScaleFactor: shots ? 2 : 1 });
    page.on("request", (r) => requests.push(r.url()));
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.goto(report);
    return page;
  }
  async function pick(page, query, status) {
    await page.fill("#filter", query);
    await page.selectOption("#status", status || "");
    await page.waitForTimeout(50);
  }
  const detailText = (page) => page.locator("#detail").innerText();

  const page = await open({ width: 1280, height: 900 });
  out.entries = await page.locator("#findings li").count();

  // Keyboard: Tab into the list, move with arrows, '/' focuses search.
  await page.locator("#findings li").first().focus();
  const first = await page.locator("#detail h2").innerText();
  await page.keyboard.press("ArrowDown");
  out.arrow_moves_selection = (await page.locator("#detail h2").innerText()) !== first;
  out.focused_is_option = await page.evaluate(() => document.activeElement.getAttribute("role") === "option");
  await page.keyboard.press("/");
  out.slash_focuses_search = await page.evaluate(() => document.activeElement.id === "filter");

  // An incorrect result: model A, Q03 (wrong testing context).
  await pick(page, "baseline-A-001 Q03", "rejected");
  let d = await detailText(page);
  out.incorrect = {
    shows_source_line_4: d.includes("L4") && d.includes("Range of motion: right shoulder abduction 0 to 120 degrees."),
    cited_line_marked: await page.locator("ol.src li.cited").innerText(),
    highlighted_output: await page.locator("#detail mark").first().innerText(),
    explanation: d.includes("Gave the value after three repetitions"),
  };
  if (shots) {
    await page.locator("#detail").evaluate((e) => e.scrollIntoView({ block: "start" }));
    await page.screenshot({ path: path.join(shots, "incorrect-result-desktop.png"), fullPage: false });
  }

  // A correct result.
  await pick(page, "baseline-B-001 Q03", "accepted");
  d = await detailText(page);
  out.correct = { accepted: d.includes("accepted"), reviewer: d.includes("Reviewer Two (sample)") };

  // An omitted fact: no model quotation, source still shown.
  await pick(page, "baseline-A-001 Q05", "omitted");
  d = await detailText(page);
  out.omission = { note: d.includes("Omission: the output has no text for this fact"),
                   marks: await page.locator("#detail mark").count(),
                   source_line_6: d.includes("After three repetitions, abduction was 0 to 100 degrees.") };

  // Truncated output stays incomplete.
  await pick(page, "baseline-A-001 Q07", "");
  d = await detailText(page);
  out.truncated = { banner: d.includes("Incomplete output: truncated"), raw_kept: d.includes('naproxen 500 mg tw') };

  // Missing review.
  await pick(page, "baseline-A-001 Q09", "not_reviewed");
  d = await detailText(page);
  out.not_reviewed = { status: d.includes("not reviewed"), reviewer: d.includes("Not reviewed") };

  // Valid JSON and an exact quote, but incorrect.
  await pick(page, "baseline-A-001 Q08", "rejected");
  d = await detailText(page);
  out.valid_json_not_correct = { auto_pass_shown: d.includes("json_valid") && d.includes("quote_exact"),
                                 status_rejected: d.includes("rejected"),
                                 label: d.includes("not factual acceptance") };

  // Script-like text is displayed, never run.
  await pick(page, "baseline-A-001 Q14", "");
  d = await detailText(page);
  out.script_text = { shown_as_text: d.includes("<script>window.__pwned = true;</script>"),
                      executed: await page.evaluate(() => window.__pwned === true),
                      img_elements: await page.locator("#detail img").count() };

  // Broken references and missing sources are reported.
  const imports = await page.locator("#imports").innerText();
  out.import_report = ["source_missing", "source_hash_stale", "reference_broken", "raw_output_hash_mismatch",
                       "omission_with_quotation", "scope_item_count_mismatch"].filter((c) => imports.includes(c));
  await pick(page, "broken-001 Q01", "");
  d = await detailText(page);
  out.broken_reference_panel = d.includes("The cited page or lines do not exist in this source.");

  // Incompatible scopes are listed, not compared.
  const runs = await page.locator("#comparison").innerText();
  out.not_compared = runs.includes("different task versions (2026.10 vs 2026.09)") &&
                     runs.includes("their denominators are never combined");
  if (shots) {
    await pick(page, "", "");
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: path.join(shots, "runs-and-import-report-desktop.png"), fullPage: true });
  }

  // Narrow screen: no horizontal page scroll; panels stack.
  const phone = await open({ width: 390, height: 844 });
  await phone.fill("#filter", "baseline-A-001 Q05");
  await phone.waitForTimeout(50);
  out.narrow = await phone.evaluate(() => ({ page_scrolls_sideways: document.documentElement.scrollWidth > window.innerWidth + 1 }));
  if (shots) {
    await phone.locator("#detail").scrollIntoViewIfNeeded();
    await phone.screenshot({ path: path.join(shots, "omission-phone.png"), fullPage: false });
  }

  out.network_requests = requests.filter((u) => !u.startsWith("file://")).length;
  out.file_requests = [...new Set(requests)].length;
  out.errors = errors;
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
