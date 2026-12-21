// Run with Playwright and Chromium after make studio. No local server needed.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

async function check(browser) {
  const page = await browser.newPage({ offline: true });
  const errors = [],
    requests = [];
  page.setDefaultTimeout(5000);
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  page.on("request", (req) => requests.push(req.url()));
  const output = path.resolve(process.argv[2] || path.resolve(__dirname, "../../output"));
  const file = pathToFileURL(path.join(output, "web", "inference_studio.html")).href;
  await page.goto(file);
  const text = (id) => page.locator("#" + id).textContent();
  assert.equal(await page.locator('[id="data"]').count(), 1);
  assert.equal(await page.locator('script#data[type="application/json"]').count(), 1);
  const data = JSON.parse(await text("data"));
  assert.deepEqual(data, JSON.parse(await fs.readFile(path.join(output, "data", "inference_studio.json"), "utf8")));
  assert.equal(data.schema, "inference-studio/v1");
  if (process.argv[3]) {
    const mode = process.argv[3];
    assert.deepEqual(Object.keys(data.cases), ["path"]);
    assert.equal(data.cases.path.replay.mode, mode);
    if (mode === "regenerated_agent") {
      assert.equal(data.cases.path.agent_verified, true);
      assert.match(await text("kind"), /Strict replay · inferactively-pymdp==1\.0\.5/);
    } else {
      assert.equal(mode, "recorded_marginals");
      assert.equal(data.cases.path.agent_verified, false);
      assert.match(await text("kind"), /Ordinary replay · supplied base probabilities/);
    }
    await page.locator("#step").press("Home");
    assert.ok((await text("decision")).includes("Action " + data.cases.path.evidence[0].actions.join(" / ")));
    assert.deepEqual(errors, []);
    assert.ok(requests.every((url) => url.split("#")[0] === file));
    console.log("Offline trajectory replay passed for " + mode);
    return;
  }
  assert.equal(data.cases.pair.truth_accepted.length, data.cases.pair.checkpoints.length);
  assert.match(await text("source"), /^Seed 17 /);
  assert.match(await text("insight"), data.cases.pair.truth_accepted.at(-1) ? /lies inside/ : /is outside/);
  assert.equal(await text("count"), "256 / 256");
  await page.locator("#look").press("Home");
  assert.equal(await text("count"), "4 / 256");
  assert.equal(await text("status"), "Upper boundary");
  await page.click("#next");
  assert.equal(await text("count"), "8 / 256");
  await page.locator("#forest button").last().click();
  const estimate = await text("estimate");
  assert.equal(estimate, "0.829");
  const interval = await text("bounds");
  await page.locator("#trial").press("Home");
  assert.match(await text("probeInfo"), /^Outside/);
  assert.match(await text("insight"), /excludes λ = 0/);
  assert.equal(data.cases.pair.checkpoints.at(-1).endpoint_accepted[0], false);
  await page.locator("#trial").press("ArrowRight");
  assert.equal(await text("lambda"), "0.05");
  await page.click("#score");
  assert.equal(await text("measure"), "Likelihood score");
  await page.click("#nearest");
  assert.match(await text("probeInfo"), /^Inside/);
  const chart = page.locator("#chart");
  const rect = await chart.boundingBox();
  await chart.click({ position: { x: rect.width - 16, y: 60 } });
  assert.equal(await text("lambda"), "4");
  assert.equal(await text("bounds"), interval);
  assert.equal(await text("estimate"), estimate);
  await page.click('[data-case="triangle"]');
  await page.selectOption("#pair", "2");
  await page.click("#back");
  await page.click("#score");
  const saved = page.url();
  await page.reload();
  assert.equal(page.url(), saved);
  assert.equal(await page.locator("#pair").inputValue(), "2");
  assert.equal(await text("count"), "128 / 256");
  assert.equal(await text("measure"), "Likelihood score");
  assert.equal(await page.locator("tbody tr").count(), 4);
  async function download(id) {
    await page.click("#export");
    const waiting = page.waitForEvent("download");
    await page.click("#" + id);
    const item = await waiting;
    assert.equal(await item.failure(), null);
    return fs.readFile(await item.path(), "utf8");
  }
  const hash = (text) => createHash("sha256").update(text).digest("hex");
  const triangle = data.cases.triangle;
  assert.equal(hash(await download("rows")), triangle.csv_sha256);
  assert.equal(hash(await download("input")), triangle.sha256);
  const history = (await download("history")).trim().split("\n");
  assert.equal(history.length, triangle.checkpoints.length + 1);
  assert.match(history[0], /zero_accepted,max_lambda_accepted$/);
  const flags = triangle.checkpoints.at(-1).endpoint_accepted.map(String);
  assert.deepEqual(history.at(-1).split(",").slice(-2), flags);
  const profile = (await download("csv")).trim().split("\n");
  assert.equal(profile.length, data.grid.profile_points + 1);
  assert.match(profile[1], /^128,0,/);
  assert.deepEqual([profile[1], profile.at(-1)].map((row) => row.split(",").at(-1)), flags);
  assert.deepEqual(JSON.parse(await download("all")), data);
  await page.setViewportSize({ width: 375, height: 800 });
  for (const key of Object.keys(data.cases)) {
    await page.click('[data-case="' + key + '"]');
    assert.equal(await page.evaluate(() => document.body.scrollWidth), 375);
    if (key === "path") {
      await page.locator("#step").press("Home");
      const action = data.cases.path.evidence[0].actions.join(" / ");
      assert.ok((await text("decision")).includes("Action " + action));
      await page.locator("#look").press("Home");
      assert.equal(await page.locator("#step").getAttribute("max"), "4");
      assert.equal(hash(await download("input")), data.cases.path.sha256);
    }
  }
  await page.click("#reset");
  assert.equal(await text("estimate"), estimate);
  assert.deepEqual(errors, []);
  assert.ok(
    requests.every((url) => url.split("#")[0] === file),
    requests.join(", "),
  );
  console.log(
    "Offline studio passed. Verified probes, prefix fits, hash replay, mobile, data downloads and " +
      Object.keys(data.cases).length +
      " cases.",
  );
}
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.BROWSER_BIN || undefined });
  try {
    await check(browser);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
