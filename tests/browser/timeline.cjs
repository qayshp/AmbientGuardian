// Run via timeline.py. The browser gets a fresh session and one loopback origin.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium, webkit } = require("playwright");
const eventId = i => i.toString(16).padStart(24, "0");
const row = i => '#events li[data-event-id="' + eventId(i) + '"]';
const sizes = [[320, 568], [375, 667], [390, 844], [430, 932], [1280, 800]];

async function check(context, origin, key) {
  const errors = [];
  await context.route(url => url.origin !== origin, route => {
    errors.push("Unexpected external request");
    return route.abort();
  });
  context.on("page", page => page.on("pageerror", error => errors.push(error.message)));
  context.setDefaultTimeout(10000);
  const timeline = await context.newPage();
  await timeline.goto(origin + "/#timeline");
  await timeline.locator("#key").fill(key);
  const [firstState] = await Promise.all([
    timeline.waitForResponse(r => new URL(r.url()).pathname === "/api/state"),
    timeline.locator("#unlock-form button").click(),
  ]);
  assert.equal(firstState.status(), 200, "Local session unavailable. Use Chrome for the HTTP loopback rehearsal.");
  const rows = timeline.locator("#events li");
  const room = timeline.locator("#timeline-room");
  const older = timeline.locator("#older");
  const waitRows = count => timeline.waitForFunction(
    n => document.querySelectorAll("#events li").length === n, count);
  await waitRows(100);
  await timeline.reload();
  await waitRows(100);
  assert.equal(await timeline.locator("#pair").isVisible(), false);

  // Wheel input over a row must move the whole document, including that row.
  const first = rows.first();
  await first.evaluate(node => node.scrollIntoView({block: "center"}));
  await first.hover();
  const position = () => first.evaluate(node => ({
    page: window.scrollY, row: node.getBoundingClientRect().top,
    inner: document.getElementById("events").scrollTop,
  }));
  const before = await position();
  await timeline.mouse.wheel(0, 420);
  await timeline.waitForFunction(start => window.scrollY > start + 50, before.page);
  const after = await position();
  assert.equal(after.inner, 0);
  assert(Math.abs((before.row - after.row) - (after.page - before.page)) < 3);

  await timeline.locator("#individual-sightings").check();
  await room.selectOption({label: "Old room"});
  await timeline.waitForFunction(() => [...document.querySelectorAll("#events li .sub")]
    .filter(el => el.textContent === "Old room · Test camera").length === 100);
  await older.click();
  await waitRows(102);
  const settings = await context.newPage();
  await settings.goto(origin + "/#settings");
  await settings.locator("#merge-rooms summary").click();
  await settings.locator("#merge-from").selectOption({label: "Old room"});
  await settings.locator("#merge-into").selectOption({label: "Keep room"});
  await settings.getByRole("button", {name: "Merge rooms and save settings"}).click();
  await settings.getByRole("heading", {name: "Room overview"}).waitFor();
  await timeline.waitForFunction(() => document.querySelector("#timeline-room").value === "Keep room");
  assert.deepEqual(await room.locator("option").allTextContents(), ["All rooms", "Elsewhere", "Keep room"]);
  await waitRows(100);

  const boundary = await rows.nth(99).elementHandle();
  await older.evaluate(node => node.scrollIntoView({block: "end"}));
  const top = await boundary.evaluate(node => node.getBoundingClientRect().top);
  await older.click();
  await waitRows(200);
  assert(await boundary.evaluate(node => node.isConnected));
  assert(Math.abs(await boundary.evaluate(node => node.getBoundingClientRect().top) - top) < 4);
  await older.click();
  await waitRows(202);
  assert.equal(await older.isVisible(), false);
  const dates = await rows.locator("time").evaluateAll(nodes => nodes.map(n => n.dateTime));
  assert.equal(new Set(dates).size, 201); // Two Study events share a timestamp.
  assert.equal(new Set(await rows.evaluateAll(nodes => nodes.map(n => n.dataset.eventId))).size, 202);
  assert.deepEqual(dates, [...dates].sort().reverse());

  // Renaming updates old labels. Reassignment must leave the original room intact.
  await settings.locator("#settings-open").click();
  const group = settings.getByRole("group", {name: "Test camera", exact: true});
  assert.equal(await group.getByLabel("Room assignment").inputValue(), "Keep room");
  await settings.getByRole("textbox", {name: "Rename Keep room", exact: true}).fill("Study");
  await group.getByLabel("Device name").fill("Moved camera");
  await group.getByLabel("Room assignment").selectOption({label: "Elsewhere"});
  await settings.locator("#save-settings").click();
  await settings.getByRole("heading", {name: "Room overview"}).waitFor();
  await timeline.waitForFunction(() => document.querySelector("#timeline-room").selectedOptions[0]?.text === "Study");
  assert.equal(await rows.getByText("Study · Moved camera", {exact: true}).count(), 202);
  await timeline.locator(row(0)).getByRole("button", {name: "View still", exact: true}).click();
  await timeline.waitForFunction(() => document.querySelector("#preview-image").naturalWidth > 0);
  assert.match(await timeline.locator("#preview-caption").innerText(), /Study · Moved camera/);
  await timeline.locator("#close-preview").click();
  await room.selectOption({label: "Elsewhere"});
  await waitRows(1);
  assert.equal(await rows.getByText("Elsewhere · Other camera", {exact: true}).count(), 1);
  assert.deepEqual(errors, []);
  await context.close();
}

// Simulate only the read-only gateway. Use the disposable dashboard for
// pagination, alias resolution, signal filters, grouping and actual JPEGs.
async function viewer(context, origin, key, state, errors) {
  context.setDefaultTimeout(10000);
  context.on("page", page => page.on("pageerror", error => errors.push(error.message)));
  await context.route("**/*", async route => {
    const request = route.request(), headers = request.headers();
    const {pathname, origin: target, protocol} = new URL(request.url());
    const api = pathname.startsWith("/api/");
    if (target !== origin || request.method() !== "GET" ||
        (api && (headers["x-guardian-viewer"] !== "1" || headers.authorization ||
                 headers["x-guardian-browser"] || pathname === "/api/session"))) {
      errors.push("Unexpected viewer request");
      return route.abort();
    }
    if (protocol === "blob:") return route.continue();
    if (request.resourceType() === "document") {
      const response = await route.fetch();
      const body = (await response.text()).replace('<html lang="en">', '<html lang="en" data-tailnet-viewer>');
      return route.fulfill({response, body});
    }
    if (!api) return route.continue();
    const paired = {...headers, authorization: "Bearer " + key};
    if (pathname === "/api/state") {
      const response = await route.fetch({headers: paired, maxRedirects: 0});
      const json = await response.json();
      // Expose the date filter without converting the temporary archive.
      Object.assign(json.history, {event_retention: "calendar_year", retention_days: 365,
        event_cutoff_ms: json.history.as_of_ms - 365 * 86400000});
      if (state.expired) json.history.photo_retention_days = 1;
      if (!state.access) for (const source of json.sources) source.event_images = false;
      if (state.newEvent) json.events = [state.newEvent];
      if (state.health) state.health(json);
      return route.fulfill({response, json});
    }
    if (pathname.endsWith("/review")) {
      state.reviews.push(pathname.split("/")[3]);
      return route.fulfill({json: {status: "low_contrast"}});
    }
    if (pathname.endsWith("/image")) {
      const id = pathname.split("/")[3];
      state.images.push(id);
      if (state.hold === id) await new Promise(resolve => { state.release = resolve; });
      if (state.failure) return route.fulfill({status: state.failure, body: ""});
    }
    return route.continue({headers: paired});
  });
  const page = await context.newPage();
  await page.addInitScript(() => {
    // Check the original object URL is revoked, even after a navigation.
    const create = URL.createObjectURL, revoke = URL.revokeObjectURL;
    window.openPhotos = new Set();
    URL.createObjectURL = blob => {
      const url = create.call(URL, blob);
      if (blob.type === "image/jpeg") window.openPhotos.add(url);
      return url;
    };
    URL.revokeObjectURL = url => {
      window.openPhotos.delete(url);
      return revoke.call(URL, url);
    };
  });
  await page.goto(origin + "/#timeline");
  await page.locator("#viewer-mode").waitFor();
  assert(await page.locator("#settings-open").isHidden());
  return page;
}

const settle = page => page.evaluate(() => new Promise(resolve =>
  requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
const topOf = button => button.evaluate(node => node.getBoundingClientRect().top);
const eventIds = rows => rows.evaluateAll(nodes => nodes.map(n => parseInt(n.dataset.eventId, 16)));
const waitEvents = (page, count) => page.waitForFunction(
  n => document.querySelectorAll("#events li[data-event-id]").length === n, count);
const activate = (page, button) => page.viewportSize().width < 500 ? button.tap() : button.click();

async function inView(page, ...selectors) {
  await settle(page);
  for (const selector of selectors) {
    const box = await page.locator(selector).boundingBox();
    const {width, height} = page.viewportSize();
    assert(box && box.x >= -1 && box.x + box.width <= width + 1 &&
      Math.min(height, box.y + box.height) - Math.max(0, box.y) >= Math.min(60, box.height - 1),
      selector + " outside " + width + "x" + height + ": " + JSON.stringify(box));
  }
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
}

async function picture(page, state, index, time) {
  await page.locator("#preview-image").waitFor();
  await inView(page, "#preview-caption", "#preview-image", "#close-preview");
  assert.equal(state.images.at(-1), eventId(index));
  const caption = await page.locator("#preview-caption").innerText();
  assert.match(caption, /Study · Moved camera/);
  const expected = time ?? await page.locator(row(index) + " .event-time").textContent();
  assert(caption.includes(expected), caption + " should include capture time " + expected);
  assert(await page.locator("#preview-image").evaluate(img =>
    img.naturalWidth > 0 && window.openPhotos.size === 1 && window.openPhotos.has(img.src)));
}

async function cleared(page) {
  await page.locator("#event-preview").waitFor({state: "hidden"});
  assert.equal(await page.locator("#preview-image").getAttribute("src"), null);
  assert.equal(await page.locator("#preview-caption").textContent(), "");
  assert.equal(await page.evaluate(() => window.openPhotos.size), 0);
  assert.equal(await page.locator("#event-preview .review-detection").count(), 0);
}

async function openAt(page, button) {
  await button.evaluate(node => node.scrollIntoView({block: "center"}));
  await settle(page);
  const top = await topOf(button);
  await activate(page, button);
  return top;
}

async function closeAt(page, button, top, keyboard = false) {
  if (keyboard) await page.keyboard.press("Escape");
  else await activate(page, page.locator("#close-preview"));
  await cleared(page);
  await settle(page);
  assert(await button.evaluate(node => document.activeElement === node), "Focus must return to the opener");
  const returned = await topOf(button);
  assert(Math.abs(returned - top) < 4, "Opener moved from " + top + " to " + returned);
}

async function checkHealth(context, origin, key) {
  const errors = [], health = {last_reply_s: 635, consecutive: 4, gap: true, retry_in_s: 19};
  const reading = {enabled: true, status: "unknown", age_s: null, scene_supported: null};
  const state = {access: true, merged: false, health(json) {
    const [a, b] = json.sources;
    json.history.as_of_ms = Date.parse("2026-04-05T00:01:30Z");
    a.room = "alpha"; b.room = "beta";
    json.rooms.alpha = "Study"; json.rooms.beta = "Library";
    if (state.merged) json.room_aliases = {...json.room_aliases, beta: "alpha"};
    Object.assign(a, reading);
    Object.assign(b, {status: "negative", scene_supported: true, age_s: .1});
    json.source_health = {[a.id]: health, [b.id]: {gap: false, consecutive: 0, last_reply_s: .1}};
  }};
  const page = await viewer(context, origin, key, state, errors);
  const panel = page.locator("#camera-status"), summary = panel.locator("summary");
  const card = panel.locator("#camera-rooms > div").first();
  await summary.click();
  assert.match(await summary.innerText(), /Study · No update for 10 min/);
  assert.match(await card.innerText(), /Apr 4, 2026.*11:50:55 PM (UTC|GMT)/);
  assert.match(await card.innerText(), /4 missed checks.*Retry in about.*Cause unknown/);
  assert.match(await panel.locator("#camera-rooms > div").last().innerText(), /Library[\s\S]*Reporting/);
  assert.equal(await page.locator("#camera-context").isVisible(), false);
  for (const [width, height] of sizes) {
    await page.setViewportSize({width, height});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (process.env.AG_QA_DIR && [320, 390, 1280].includes(width)) {
      await panel.screenshot({path: process.env.AG_QA_DIR + "/camera-" + width + ".png"});
    }
  }
  await page.locator('a[href="#overview"]').click();
  await page.locator("#sources tr").first().waitFor();
  assert.match(await summary.innerText(), /Study · No update/);
  state.merged = true;
  await summary.filter({hasText: "Study (Moved camera) · No update"}).waitFor();
  const expect = async value => card.locator("b").filter({hasText: value}).waitFor();
  Object.assign(health, {gap: false, consecutive: 0, last_reply_s: .1, last_recovery_s: .1, last_gap_checks: 5});
  Object.assign(reading, {scene_supported: true, age_s: .1, reason: "Low contrast"});
  await expect("Restored · Motion and light only");
  assert.match(await summary.innerText(), /Gap ended · Study \(Moved camera\)/);
  assert.match(await card.innerText(), /Person detection unavailable.*Low contrast/);
  assert.match(await card.innerText(), /Last gap ended .*5 missed checks/);
  Object.assign(health, {consecutive: 1, last_reply_s: 2.5, retry_in_s: null});
  Object.assign(reading, {scene_supported: null, age_s: null});
  await expect("Delayed");
  assert.match(await summary.innerText(), /Waiting on Study \(Moved camera\)/);
  assert.doesNotMatch(await panel.innerText(), /Restored|Gap ended/);
  assert.equal(await page.locator(".sample-return").count(), 0);
  Object.assign(health, {last_reply_s: null, consecutive: 3, gap: true, last_recovery_s: null});
  await expect("Never reported");
  assert.match(await card.innerText(), /Duration unknown/);
  reading.enabled = false;
  await expect("Disabled");
  assert.doesNotMatch(await summary.innerText(), /Study/);
  await page.evaluate(() => window.dispatchEvent(new Event("offline")));
  await page.locator("#viewer-retry").waitFor();
  assert.equal(await page.locator("#camera-rooms").textContent(), "");
  assert.equal(await page.locator("#camera-summary").textContent(), "");
  assert.deepEqual(errors, []);
  await context.close();
  console.log("PASS camera gap across midnight, independent peer, scene recovery, renewed loss, exclusion and reset");
}

async function checkViewer(context, origin, key) {
  const errors = [], state = {images: [], reviews: [], access: true};
  const page = await viewer(context, origin, key, state, errors);
  const gap = page.locator("#period-gap"), room = page.locator("#timeline-room");
  const type = page.locator("#timeline-type"), date = page.locator("#timeline-date");
  const periods = page.locator("#events .activity-period");
  const older = page.locator("#older");
  const button = i => page.locator(row(i) + ' button[data-id]');
  const rows = page.locator("#events li[data-event-id]");
  const groups = () => periods.evaluateAll(nodes => nodes.map(group => [...group.querySelectorAll("li[data-event-id]")]
    .map(row => parseInt(row.dataset.eventId, 16))));
  const range = (hi, lo) => Array.from({length: hi - lo + 1}, (_, i) => hi - i).filter(i => i !== 77);
  const load = async count => { await older.click(); await waitEvents(page, count); };
  await waitEvents(page, 100);
  assert.equal(await gap.inputValue(), "");
  await room.selectOption({label: "Study"});
  await page.locator("#individual-sightings").check();
  await waitEvents(page, 100);
  await load(200);
  await load(202);
  const individual = await eventIds(rows);
  assert.deepEqual(individual, range(202, 0));
  const capture = await page.locator(row(45) + " .event-time").textContent();
  const previousDay = (await page.locator(row(16) + " time").getAttribute("datetime")).slice(0, 10);
  assert.deepEqual(state.images, []);
  for (const [width, height] of sizes) {
    await page.setViewportSize({width, height});
    const top = await openAt(page, button(45));
    await picture(page, state, 45);
    assert.equal(await page.locator(row(45) + " #event-preview").count(), 1);
    await closeAt(page, button(45), top, width === 390);
    assert.deepEqual(await eventIds(rows), individual);
  }

  // Hold the first response until a different image has finished decoding.
  await page.setViewportSize({width: 320, height: 568});
  state.hold = eventId(104);
  const pending = page.waitForResponse(r => r.url().endsWith("/" + state.hold + "/image"));
  await openAt(page, button(104));
  await page.locator("#preview-message").filter({hasText: /loading/i}).waitFor();
  await inView(page, "#preview-message", "#close-preview");
  await button(101).click();
  await picture(page, state, 101);
  const selected = await page.locator("#preview-image").getAttribute("src");
  state.release();
  await pending;
  state.hold = null;
  await settle(page);
  assert.equal(await page.locator("#preview-image").getAttribute("src"), selected);
  await page.locator("#event-preview .review-detection").click();
  await page.locator("#event-preview .still-response").filter({hasText: /contrast/i}).waitFor();
  assert.deepEqual(state.reviews, [eventId(101)]);
  await page.locator("#close-preview").click();
  await cleared(page);

  state.failure = 404;
  const retryTop = await openAt(page, button(65));
  await page.locator("#preview-retry").waitFor();
  await inView(page, "#preview-message", "#preview-retry", "#close-preview");
  assert.match(await page.locator("#preview-message").innerText(), /unavailable/i);
  state.failure = null;
  await page.locator("#preview-retry").tap();
  await picture(page, state, 65);
  await closeAt(page, button(65), retryTop);
  assert.deepEqual(state.images.slice(-2), [eventId(65), eventId(65)]);

  // The representative still predates the last of eleven grouped sightings.
  await page.locator("#individual-sightings").uncheck();
  await waitEvents(page, 100);
  await load(192);
  const top = await openAt(page, button(48));
  await picture(page, state, 45, capture);
  await closeAt(page, button(48), top);
  console.log("PASS inline photo at all sizes, late reply, review, retry, grouped capture, Escape and focus");

  const before = state.images.length;
  await gap.selectOption("2");
  await periods.first().waitFor();
  const cross = periods.nth(2);
  await cross.locator(".period-partial").waitFor();
  await cross.locator("summary").tap();
  assert.deepEqual((await groups())[2], range(120, 103));
  assert.equal(state.images.length, before);
  const browse = cross.locator(".period-photos");
  const partialTop = await openAt(page, browse);
  await picture(page, state, 104);
  assert(await page.locator("#preview-next").isHidden());
  const active = await page.locator("#preview-image").getAttribute("src");
  await load(200);
  assert(await cross.evaluate(el => el.open));
  assert(await cross.locator(".period-partial").isHidden());
  assert.equal(await page.locator("#preview-image").getAttribute("src"), active);
  assert(await page.locator("#preview-next").isVisible());
  await closeAt(page, browse, partialTop);
  const summary = await cross.locator("summary").innerText();
  for (const metric of ["Study", "33s", "34 events", "Motion 31", "Doorway 1", "Brightened 1", "Dimmed 1", "2 photos"]) {
    assert(summary.includes(metric), "Missing " + metric + " in " + summary);
  }
  await load(202);
  assert.equal(await periods.locator(".period-partial:visible").count(), 0);
  const two = [range(202, 179), range(178, 121), range(120, 87), range(86, 69), range(68, 17), range(16, 0)];
  assert.deepEqual(await groups(), two);
  assert.deepEqual((await groups()).flat(), individual);
  assert.equal(state.images.length, before + 1);
  for (const [width, height] of sizes) {
    await page.setViewportSize({width, height});
    const first = await openAt(page, browse);
    await picture(page, state, 104);
    await inView(page, "#preview-next", "#preview-prev");
    assert(await page.locator("#preview-prev").isDisabled());
    await activate(page, page.locator("#preview-next"));
    await picture(page, state, 101);
    assert(await page.locator("#preview-next").isDisabled());
    await activate(page, page.locator("#preview-prev"));
    await picture(page, state, 104);
    await closeAt(page, browse, first, width === 375);
    assert(await cross.evaluate(el => el.open));
    const direct = await openAt(page, button(101));
    await picture(page, state, 101);
    await closeAt(page, button(101), direct);
    assert.equal(await room.inputValue(), "Keep room");
    assert.deepEqual(await groups(), two);
    console.log("PASS " + width + "x" + height + " expanded period, both photo directions and close");
  }
  assert.equal(state.images.length, before + 1 + 4 * sizes.length, "Fetch exactly one still per selection");

  // A fresh event should offer a refresh, leaving the current page intact.
  const prior = await openAt(page, button(104));
  await picture(page, state, 104);
  const anchored = await topOf(button(104));
  state.newEvent = {id: eventId(203), at: new Date().toISOString(), room: "Keep room",
    type: "motion_in_view", source_id: "cam", label: "Moved camera"};
  await page.locator("#newer").filter({hasText: "Show new events"}).waitFor();
  assert(Math.abs(await topOf(button(104)) - anchored) < 4);
  await closeAt(page, button(104), prior);
  assert.deepEqual(await groups(), two);

  // Exact five-minute break joins. A 301-second break and a new day split.
  await gap.selectOption("5");
  await waitEvents(page, 100);
  await load(200);
  await load(202);
  const five = [range(202, 179), range(178, 87), range(86, 17), range(16, 0)];
  assert.deepEqual(await groups(), five);
  await room.selectOption("");
  await waitEvents(page, 100);
  await load(200);
  await load(203);
  const all = await groups();
  assert.deepEqual(all.filter(g => !g.includes(77)), five);
  assert.deepEqual(all.filter(g => g.includes(77)), [[77]]);
  await room.selectOption("Keep room");
  await gap.selectOption("2");
  await type.selectOption("person_detected");
  await waitEvents(page, 12);
  assert.deepEqual(await groups(), [range(48, 38), [23]]);
  assert.match(await periods.first().locator("summary").innerText(), /20m 0s.*11 events/);
  await type.selectOption("");
  await date.fill(previousDay);
  await date.blur(); // WebKit commits the date change when focus leaves the field.
  await waitEvents(page, 17);
  assert.deepEqual(await groups(), [range(16, 0)]);
  assert.equal(await gap.inputValue(), "2");
  assert.equal(await room.inputValue(), "Keep room");
  console.log("PASS equal timestamps, cross-page IDs, mixed rooms, exact gaps, midnight and filters");

  // Keep the event visible while photo access or the retention window changes.
  async function openOldest() {
    await button(0).waitFor({state: "attached"});
    if (!await periods.first().evaluate(node => node.open)) await periods.first().locator("summary").click();
    await openAt(page, button(0));
    await picture(page, state, 0);
  }
  await openOldest();
  state.expired = true;
  await cleared(page);
  assert.equal(await button(0).count(), 0);
  assert.deepEqual(await groups(), [range(16, 0)]);
  state.expired = false;
  await openOldest();
  state.access = false;
  await cleared(page);
  await waitEvents(page, 17);
  assert.equal(await button(0).count(), 0);
  state.access = true;
  await openOldest();
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", {configurable: true, value: true});
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await cleared(page);
  await waitEvents(page, 0);
  await page.evaluate(() => {
    delete document.hidden;
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await waitEvents(page, 100);
  state.failure = 403;
  await button(104).click();
  await page.locator("#viewer-retry").waitFor();
  await cleared(page);
  await waitEvents(page, 0);
  assert.deepEqual(errors, []);
  console.log("PASS refresh continuity, photo expiry, access withdrawal, tab hiding and denial");
}

async function run() {
  const port = Number(process.argv[2]);
  assert(Number.isInteger(port) && port > 0 && port <= 65535);
  const key = fs.readFileSync(0, "utf8");
  const viewerOnly = process.env.AG_GALLERY_WEBKIT === "1";
  const browser = viewerOnly
    ? await webkit.launch()
    : await chromium.launch({channel: process.env.AG_BROWSER || "chrome"});
  try {
    const options = {viewport: {width: 390, height: 844}, serviceWorkers: "block", locale: "en-US", timezoneId: "UTC"};
    const origin = "http://localhost:" + port;
    if (!viewerOnly) await check(await browser.newContext(options), origin, key);
    await checkHealth(await browser.newContext({...options, hasTouch: true, isMobile: true}), origin, key);
    const context = await browser.newContext({...options, hasTouch: true, isMobile: true});
    await checkViewer(context, origin, key);
  } finally {
    await browser.close();
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
