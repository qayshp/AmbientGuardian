// Optional check of the invented comparison. Browser requests stay on this file.
const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

const url = pathToFileURL(path.resolve(__dirname, "../../experiments/nightly-history.html")).href;

async function run(engine) {
  const options = engine === chromium ? {channel: process.env.AG_BROWSER || "chrome"} : {};
  const browser = await engine.launch({headless: true, ...options});
  try {
    const page = await browser.newPage({viewport: {width: 1200, height: 900}, serviceWorkers: "block"});
    const errors = [];
    page.on("pageerror", err => errors.push(err.message));
    page.on("console", message => {
      if (["warning", "error"].includes(message.type())) errors.push(message.text());
    });
    await page.route("**/*", route => {
      if (route.request().url() === url) return route.continue();
      errors.push("Unexpected request");
      return route.abort();
    });
    await page.goto(url);
    assert.equal(page.url(), url);
    assert.match(await page.title(), /Movement over time/);
    const read = id => page.locator("#" + id).innerText();
    assert.equal(await read("ref"), "4");
    assert.equal(await read("recent"), "7");
    assert.match(await read("why"), /Both recent weeks/);
    for (const width of [1200, 390, 320]) {
      await page.setViewportSize({width, height: 885});
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (process.env.AG_QA_DIR && engine === chromium) {
        await page.screenshot({path: path.join(process.env.AG_QA_DIR, "history-" + width + ".png"), fullPage: true});
      }
      await page.locator("#data summary").click();
      assert.equal(await page.locator("tbody tr").count(), 7);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.locator("#data summary").click();
    }
    await page.selectOption("#scenario", "once");
    assert.equal(await read("now"), "8");
    assert.equal(await read("recent"), "4");
    await page.selectOption("#scenario", "spacing");
    assert.equal(await read("now"), "4");
    await page.click("button[value=spacing]");
    assert.equal(await read("ref"), "68 min");
    assert.equal(await read("recent"), "43 min");
    await page.click("button[value=gap]");
    assert.equal(await read("ref"), "108 min");
    assert.equal(await read("recent"), "128 min");
    await page.click("button[value=count]");
    await page.selectOption("#scenario", "missing");
    assert.equal(await read("recent"), "—");
    assert.match(await read("recentLabel"), /3 of 7/);
    await page.selectOption("#scenario", "moved");
    assert.match(await read("lead"), /paused/);
    assert.equal(await page.locator("#chart rect[stroke='#697575']").count(), 7);
    const day = page.locator("#day");
    for (let i = 0; i < 6; ++i) await day.press("ArrowLeft");
    assert.equal(await read("date"), "Jul 6, 2032");
    assert.equal(await read("recent"), "—", "Do not mix views on the first night after a move");
    await page.selectOption("#scenario", "gradual");
    await day.press("Home");
    assert.match(await read("lead"), /7 of 14/);
    await day.press("End");
    assert.equal(await read("ref"), "4");
    assert.deepEqual(errors, []);
    console.log("PASS", engine.name(), "date changes, five scenarios, seven rows, widths and local requests");
  } finally {
    await browser.close();
  }
}

(async () => {
  await run(chromium);
  if (process.env.AG_WEBKIT) await run(webkit);
})().catch(error => { console.error(error); process.exitCode = 1; });
