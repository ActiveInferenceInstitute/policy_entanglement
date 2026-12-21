// Optional Playwright smoke test. Build the lab first with make explore.
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");

async function checkLab(browser) {
    const page = await browser.newPage({offline: true});
    page.setDefaultTimeout(4000);
    const errors = [], requests = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("console", msg => { if (msg.type() === "error") errors.push(msg.text()); });
    page.on("request", req => requests.push(req.url()));
    const output = path.resolve(process.argv[2] || path.resolve(__dirname, "../../output"));
    const file = pathToFileURL(path.join(output, "web", "policy_lab.html")).href;
    await page.goto(file);
    const text = selector => page.locator(selector).textContent();
    assert.equal(await page.locator('[id="data"]').count(), 1);
    assert.equal(await page.locator('script#data[type="application/json"]').count(), 1);
    const bundle = JSON.parse(await text("#data"));
    assert.deepEqual(bundle, JSON.parse(await fs.readFile(path.join(output, "data", "policy_lab.json"), "utf8")));
    assert.equal(await page.evaluate(() => commandNumber(1e34)), "9999999999999999455752309870428160");
    assert.equal(await page.evaluate(() => commandNumber(-1e34)), "-9999999999999999455752309870428160");
    const replay = await page.evaluate(() => replayCommand("custom", {steps:3,stop:4}, {target:-1e-7}));
    assert.match(replay, / --target-score=-1e-7 /);
    assert.equal(await text("#current"), "0.3278");
    await page.focus("#sweep");
    await page.keyboard.press("ArrowRight");
    assert.equal(await text("#lambda"), "1.05");
    await page.click("#pin");
    await page.keyboard.press("Tab");
    await page.locator("#sweep").press("End");
    assert.equal(await text("#baseline"), "Pinned 1.05");
    assert.equal(await text("#lambda"), "4");
    await page.click('[data-case="bias"]');
    assert.equal(await text("#current"), "0.1615");
    const curve = page.locator("#curve");
    const box = await curve.boundingBox();
    await curve.click({position: {x:(box.width+45)/2,y:12}});
    assert.equal(await text("#lambda"), "2");
    await page.click("#gap");
    await page.locator("#heat button").nth(1).click();
    assert.match(await text("#explain"), /S2 = 1/);
    await page.click('[data-case="chain"]');
    assert.equal(await page.locator("#edge option").count(), 63);
    await page.selectOption("#edge", "62");
    await page.click('[data-field="expected_score"]');
    const restored = page.url();
    assert.ok(restored.includes("field=expected_score"));
    await page.reload();
    assert.equal(page.url(), restored);
    assert.match(await text("#explain"), /S64/);
    assert.match(await text("#plan"), /18,446,744,073,709,551,616/);
    for (const field of await page.locator("#metric option").evaluateAll(options => options.map(o => o.value))) {
        await page.selectOption("#metric", field);
        assert.ok(Number.isFinite(Number(await text("#current"))));
        assert.doesNotMatch(await curve.innerHTML(), /NaN|Infinity/);
    }
    await page.click('[data-case="triangle"]');
    for (const width of [320, 390, 768, 820, 1280]) {
        await page.setViewportSize({width,height:850});
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
    }
    async function download(id) {
        await page.click("#download");
        const [file] = await Promise.all([page.waitForEvent("download"), page.click("#" + id)]);
        return fs.readFile(await file.path(), "utf8");
    }
    const input = await download("input");
    const data = bundle.cases.triangle;
    assert.deepEqual(JSON.parse(input), data.spec);
    assert.equal(createHash("sha256").update(input).digest("hex"), data.sha256);
    assert.deepEqual(JSON.parse(await download("json")).cases.triangle, data);
    const csv = (await download("csv")).trim().split("\r\n");
    assert.equal(csv.length, data.rows.length + 1);
    assert.equal(Number(csv.at(-1).split(",")[1]),data.rows.at(-1).total_correlation);
    const svg = await download("svg");
    assert.equal(await page.evaluate(xml => new DOMParser().parseFromString(xml, "image/svg+xml")
        .querySelectorAll("parsererror").length, svg), 0);
    await page.click("#reset");
    assert.equal(await text("#current"), "0.3278");
    assert.deepEqual(requests.filter(url => !url.startsWith(file)), []);
    assert.deepEqual(errors, []);
    console.log("Policy Lab passed offline input, state, plots, table, resize and export checks.");
}

(async () => {
    const browser = await chromium.launch({executablePath:process.env.BROWSER_BIN || undefined});
    try { await checkLab(browser); } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode=1; });
