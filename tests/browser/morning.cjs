// Run through morning.py so no key, profile, live endpoint or photos are required.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

// Exercise Chrome's real fetch headers with a simulated iPhone and a local
// response for every notice request. No push service or permission dialog.
async function checkNotices(page, base) {
  const endpoint = "https://push.invalid/example";
  const posts = [];
  const state = {public_key: Buffer.alloc(65, 4).toString("base64url"), active: false};
  await page.evaluate(endpoint => {
    Object.defineProperty(navigator, "standalone", {value: true});
    Object.defineProperty(Notification, "permission", {value: "granted"});
    let current = null;
    window.pushManager = {
      getSubscription: async () => current,
      subscribe: async options => {
        if (!navigator.userActivation.isActive || !options.userVisibleOnly ||
            options.applicationServerKey.length !== 65) throw new Error();
        current = {endpoint, toJSON: () => ({endpoint}), unsubscribe: async () => { current = null; }};
        return current;
      }
    };
  }, endpoint);
  await page.route(base + "notices.js", route => route.fulfill({
    path: path.resolve(__dirname, "../../hub/web/notices.js"), contentType: "text/javascript"
  }));
  await page.route(base + "api/notice", route => {
    const request = route.request();
    const headers = request.headers();
    if (headers["x-guardian-viewer"] !== "1" || headers.authorization) return route.abort();
    if (request.method() === "POST") {
      const body = request.postDataJSON();
      posts.push({origin: headers.origin, body});
      state.active = !!body.subscription;
      state.subscription_id = crypto.createHash("sha256").update(endpoint).digest("hex");
    }
    return route.fulfill({json: state});
  });
  await page.addScriptTag({url: base + "notices.js"});
  const enable = page.locator("#notice-enable");
  await enable.waitFor();
  assert.deepEqual(posts, []);
  await enable.click();
  await page.locator("#notice-disable").waitFor();
  const origin = new URL(base).origin;
  assert.deepEqual(posts, [{origin, body: {subscription: {endpoint}}}]);
  state.subscription_id = "0".repeat(64);
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await page.locator("#notice-status").filter({hasText: "Another setup"}).waitFor();
  await page.locator("#notice-disable").click();
  await enable.waitFor();
  assert.deepEqual(posts.slice(1), [{origin, body: {subscription: null}}]);
  assert.equal(await page.evaluate(() => window.pushManager.getSubscription()), null);
  console.log("PASS explicit iPhone enrollment, same-origin POSTs, installation mismatch and opt-out");
}

// Simulate only the transport over the existing disposable dashboard. The
// gateway's allowlist and application routes have separate Python tests.
async function checkReadOnly(browser, base, token, ending, digest, earlier) {
  const page = await browser.newPage({ viewport: {width: 390, height: 844} });
  page.setDefaultTimeout(9000);
  let denied = false, unexpected = 0, withhold = false;
  const reads = [];
  await page.route("**/*", async route => {
    const request = route.request();
    const headers = request.headers();
    const api = request.url().startsWith(base + "api/");
    if (!request.url().startsWith(base) || request.method() !== "GET" ||
        (api && (headers["x-guardian-viewer"] !== "1" || headers.authorization ||
                 headers["x-guardian-browser"] || request.url().endsWith("/session")))) {
      unexpected++;
      return route.abort();
    }
    if (api && denied) return route.fulfill({status: 403, body: ""});
    if (api) {
      const paired = {...headers, authorization: "Bearer " + token};
      if (request.url().startsWith(base + "api/mornings/")) reads.push(request.url().slice(base.length));
      if (request.url().startsWith(base + "api/overnight?")) unexpected++;
      if (withhold && request.url() === base + "api/state") {
        const response = await route.fetch({headers: paired});
        const json = await response.json();
        json.morning_reports.mornings = json.morning_reports.mornings.filter(date => date !== earlier);
        return route.fulfill({response, json});
      }
      return route.continue({headers: paired});
    }
    if (request.resourceType() !== "document") return route.continue();
    const response = await route.fetch();
    const body = (await response.text()).replace('<html lang="en">', '<html lang="en" data-tailnet-viewer>');
    // Match the approved phone page's referrer policy.
    await route.fulfill({response, body, headers: {...response.headers(), "referrer-policy": "same-origin"}});
  });
  await page.goto(base + "#morning=" + ending);
  await page.locator("#viewer-mode").waitFor();
  await page.locator("#morning-copy").waitFor();
  assert.equal(crypto.createHash("sha256").update(await page.locator("#morning-text").textContent()).digest("hex"), digest);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.waitForResponse(base + "api/state");
  assert.deepEqual(reads, ["api/mornings/" + ending + ".txt"]);
  await page.locator("#morning-date").selectOption(earlier);
  await page.waitForURL(base + "#morning=" + earlier);
  await page.locator("#morning-copy").waitFor();
  assert.match(await page.locator("#morning-text").textContent(), /2 possible trips/);
  withhold = true;
  await page.locator("#morning-feedback").filter({hasText: "No saved report for " + earlier}).waitFor();
  assert.equal(await page.locator("#morning-text").textContent(), "");
  assert.equal(await page.locator("#morning-date").inputValue(), "");
  withhold = false;
  await page.locator("#morning-copy").waitFor();
  assert.match(await page.locator("#morning-text").textContent(), /2 possible trips/);
  await page.goto(base + "#morning=2030-02-30");
  await page.locator("#morning-feedback").filter({hasText: "invalid date"}).waitFor();
  assert.equal(await page.locator("#morning-text").textContent(), "");
  assert.equal(await page.locator("#morning-date").inputValue(), "");
  assert.deepEqual(reads.slice(1), Array(2).fill("api/mornings/" + earlier + ".txt"));
  await page.goto(base + "#morning=" + ending);
  await page.locator("#morning-copy").waitFor();
  denied = true;
  await page.locator("#viewer-retry").waitFor();
  assert.equal(await page.locator("#morning-text").textContent(), "");
  assert.equal(await page.locator("#key:visible, #lock:visible, #settings-open:visible").count(), 0);
  denied = false;
  await page.locator("#viewer-retry").click();
  await page.locator("#morning-copy").waitFor();
  assert.equal(await page.locator("#morning-date").inputValue(), ending);
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", {configurable: true, value: true});
    document.dispatchEvent(new Event("visibilitychange"));
  });
  assert.equal(await page.locator("#morning-text").textContent(), "");
  await page.evaluate(() => {
    delete document.hidden;
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await page.locator("#morning-copy").waitFor();
  assert.equal(await page.locator("#morning-date").inputValue(), ending);
  await checkNotices(page, base);
  await page.evaluate(() => { location.hash = "settings"; });
  await page.locator("#overview").waitFor();
  assert.equal(await page.locator("#settings:visible, #settings-open:visible").count(), 0);
  assert.equal(unexpected, 0);
  await page.close();
  console.log("PASS dated read-only links, missing and invalid mornings, access withdrawal, retry and settings suppression");
}

async function check() {
  const [port, ending, starting, digest, exampleStart] = process.argv.slice(2);
  const base = "http://localhost:" + port + "/";
  const token = fs.readFileSync(0, "utf8");
  const browser = await chromium.launch({ channel: process.env.AG_BROWSER || "chrome", headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1200, height: 925 }, locale: "en-US" });
    page.setDefaultTimeout(6500);
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("console", msg => {
      if (["warning", "error"].includes(msg.type()) && !msg.location().url.endsWith("/favicon.ico")) {
        errors.push(msg.text());
      }
    });
    page.on("request", r => {
      if (!r.url().startsWith(base) || r.url().endsWith("/image")) errors.push("unexpected request");
    });
    const $ = selector => page.locator(selector);
    await page.goto(base + "#morning=" + starting);
    await $("#key").fill(token);
    await $("#unlock-form button").click();
    await $("#morning-copy").waitFor();
    assert.match(await $("#morning-text").textContent(), /2 possible trips/);
    await $('a[href="#overnight"]').click();
    await $("#night-form").waitFor();
    await $("#morning-save").waitFor();
    assert.equal(page.url(), base + "#overnight");
    assert.equal(await page.title(), "Overnight activity · AmbientGuardian");
    assert.equal(await $("vite-error-overlay, #webpack-dev-server-client-overlay, nextjs-portal").count(), 0);
    await $("#morning-date").selectOption(starting);
    await $("#morning-read").click();
    await $("#morning-copy").waitFor();
    assert.match(await $("#morning-text").textContent(), /2 possible trips/);
    assert.equal(await $("#morning-read").getAttribute("aria-expanded"), "true");
    await $("#morning-close").click();
    assert.equal(await $("#morning-text").textContent(), "");
    await $("#morning-date").selectOption(ending);
    await $("#morning-read").click();
    await $("#morning-copy").waitFor();
    assert.equal(crypto.createHash("sha256").update(await $("#morning-text").textContent()).digest("hex"), digest);
    await $("#morning-read").click();
    const [download] = await Promise.all([page.waitForEvent("download"), $("#morning-save").click()]);
    assert.equal(download.suggestedFilename(), "overnight-" + ending + ".txt");
    const bytes = fs.readFileSync(await download.path());
    assert.equal(crypto.createHash("sha256").update(bytes).digest("hex"), digest);
    assert.match(bytes.toString(), /126 records/);
    assert.match(bytes.toString(), /Coverage unknown/);
    await $("#night-date").fill(starting);
    await $("#night-form button").click();
    await $("#night-rooms details").first().waitFor();
    assert.deepEqual(await $("#night-counts strong").allTextContents(), ["26", "50", "25", "25"]);
    await $("#night-group").selectOption("2");
    assert.equal(await $("#night-rooms details").count(), 25);
    await $("#night-more").click();
    assert.equal(await $("#night-rooms details").count(), 50);
    await $("#night-group").selectOption("5");
    assert.match(await $("#night-rooms summary").innerText(), /126 records/);
    await $("#night-counts button").nth(2).click();
    assert.match(await $("#night-group-note").innerText(), /25 time groups/);
    await $("#night-all").click();
    for (const width of [1200, 390, 320]) {
      await page.setViewportSize({width, height: 925});
      await page.evaluate(() => scrollTo(0, 0));
      assert(await page.evaluate(() => document.documentElement.scrollWidth === innerWidth));
      if (process.env.AG_QA_DIR) {
        await page.screenshot({path: path.join(process.env.AG_QA_DIR, "morning-" + width + ".png")});
      }
    }
    await $("#night-date").fill(exampleStart);
    assert.equal(await $("#passage").textContent(), "");
    await $("#night-form button").click();
    await $(".passage-totals").waitFor();
    assert.equal(await $(".passage-seen tbody tr").count(), 3);
    assert.match(await $(".passage-seen tbody tr").first().innerText(), /Study.*10:00 PM/);
    assert.match(await $(".passage-totals").innerText(), /2 possible trips/);
    assert.match(await $(".passage-totals").innerText(), /9 min 40 sec/);
    assert.match(await $(".passage-totals").innerText(), /Total time out of Study is unknown/);
    const item = $("#passage details").first();
    await item.locator("summary").click();
    assert.match(await item.innerText(), /Front room also recorded 1 person detection/);
    assert.match(await item.innerText(), /10:20:30 PM/);
    assert.match(await item.innerText(), /brightened|dimmed/);
    await $("#night-counts button").nth(1).click();
    assert.match(await $(".passage-totals").innerText(), /2 possible trips/);
    for (const width of [1200, 390, 320]) {
      await page.setViewportSize({width, height: 925});
      await $("#passage").evaluate(e => e.scrollIntoView());
      assert(await page.evaluate(() => document.documentElement.scrollWidth === innerWidth));
      if (process.env.AG_QA_DIR) {
        await page.screenshot({path: path.join(process.env.AG_QA_DIR, "passage-" + width + ".png")});
      }
    }
    await $("#morning-read").click();
    await $("#morning-copy").waitFor();
    await $("#morning-date").selectOption(starting);
    assert.equal(await $("#morning-text").textContent(), "");
    await $('a[href="#overview"]').click();
    await $("#check-panel summary").waitFor();
    assert.equal(await $("#passage").textContent(), "");
    await $("#check-panel summary").click();
    await $("#checks > div").first().waitFor();
    assert.deepEqual(await $(".sample-gap").allTextContents(), Array(2).fill("4 checks without a usable reply."));
    assert.match(await $(".sample-return").innerText(), /Signal returned after 3 checks/);
    assert.match(await $("#checks").innerText(), /Gaps ended 1/);
    assert.equal(await $("#location").innerText(), "Current location unknown");
    for (const width of [320, 390, 1200]) {
      await page.setViewportSize({width, height: 925});
      await page.evaluate(() => scrollTo(0, 0));
      assert(await page.evaluate(() => document.documentElement.scrollWidth === innerWidth));
      if (process.env.AG_QA_DIR) {
        await page.screenshot({path: path.join(process.env.AG_QA_DIR, "gap-" + width + ".png")});
      }
    }
    await $('a[href="#overnight"]').click();
    await $(".passage-totals").waitFor();
    await $("#morning-read").click();
    await $("#morning-copy").waitFor();
    await $("#lock").click();
    await $("#key").waitFor();
    assert.equal(await $("#morning-date option").count(), 0);
    assert.equal(await $(".sample-gap, .sample-return").count(), 0);
    assert.equal(await $("#checks").innerText(), "");
    for (const id of ["morning-status", "morning-feedback", "morning-text", "passage", "night-rooms", "night-counts"]) {
      assert.equal(await $("#" + id).innerText(), "");
    }
    assert.deepEqual(errors, []);
    console.log("PASS paired text, passage pairs, preview, saved bytes, filters, groups, paging, layout, lock and console");
    await checkReadOnly(browser, base, token, ending, digest, starting);
  } finally {
    await browser.close();
  }
}

check().catch(error => { console.error(error.message); process.exitCode = 1; });
