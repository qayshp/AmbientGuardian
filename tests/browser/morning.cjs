// Run through morning.py so no key, profile, live endpoint or photos are required.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

async function checkCleared(page) {
  for (const id of ["morning-text", "morning-briefing"]) {
    assert.equal(await page.locator("#" + id).textContent(), "");
  }
}

async function checkDownload(page, ending, digest) {
  const [file] = await Promise.all([page.waitForEvent("download"), page.locator("#morning-save").click()]);
  assert.equal(file.suggestedFilename(), "overnight-" + ending + ".txt");
  const bytes = fs.readFileSync(await file.path());
  assert.equal(crypto.createHash("sha256").update(bytes).digest("hex"), digest);
  assert.match(bytes.toString(), /126 records/);
  assert.match(bytes.toString(), /Coverage unknown/);
}

async function checkBriefing(page) {
  const briefing = page.locator("#morning-briefing");
  await briefing.waitFor();
  const visible = (await briefing.innerText()).replace(/\s+/g, " ");
  assert.match(visible, /coverage/i);
  assert.match(visible, /Study.*10:00(?::15)? PM.*2 possible trips/i);
  assert.match(visible, /9 min 40 sec/);
  assert.doesNotMatch(visible, /bathroom/i);
  assert.equal(await briefing.locator(".brief-room").count(), 3);
  assert(await briefing.locator(".brief-group").count() > 0);
  if (process.env.AG_QA_DIR) {
    await page.screenshot({path: path.join(process.env.AG_QA_DIR, "briefing-top.png")});
  }
  const pairs = briefing.locator("details.brief-pair");
  assert.equal(await pairs.count(), 2);
  const first = pairs.first();
  if (!(await first.evaluate(el => el.open))) await first.locator("summary").click();
  assert.match(await first.innerText(), /Front room also recorded 1 person detection/);
  assert.match(await first.innerText(), /4 min 50 sec/);
  for (const width of [320, 390]) {
    await page.setViewportSize({width, height: 844});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert(await briefing.evaluate(el => el.scrollWidth <= el.clientWidth));
    if (process.env.AG_QA_DIR) {
      await briefing.screenshot({path: path.join(process.env.AG_QA_DIR, "briefing-" + width + ".png")});
    }
  }
  const original = page.locator("details#morning-original");
  assert(await original.locator("#morning-text").isHidden());
  await original.locator("summary").click();
  assert.match(await original.locator("#morning-text").innerText(), /2 possible trips/);
}

async function checkBathroom(page, date) {
  const briefing = page.locator("#morning-briefing");
  await briefing.waitFor();
  const visible = (await briefing.innerText()).replace(/\s+/g, " ");
  assert.match(visible, /Camera coverage gaps.*Front room.*10:10 PM.*10:15 PM.*1 possible bathroom trip/);
  assert.match(visible, /1 excluded for person detections in Front room.*1 unresolved.*3 passage pairs/);
  assert.doesNotMatch(visible, /3 possible trips|11:21 PM|Coverage unknown/i);
  if (process.env.AG_QA_DIR) {
    await page.evaluate(() => scrollTo(0, 0));
    await page.screenshot({path: path.join(process.env.AG_QA_DIR, "bathroom-top.png")});
  }
  const details = briefing.locator(".brief-caution details");
  await details.locator("summary").click();
  assert.match(await details.innerText(), /15,900 of 16,200.*[\s\S]*11:21 PM/);
  const pairs = briefing.locator("details.brief-pair");
  assert.equal(await pairs.count(), 3);
  for (const [i, status] of ["Excluded", "Possible", "Unresolved"].entries()) {
    const pair = pairs.nth(i);
    assert.match(await pair.innerText(), new RegExp(status));
    await pair.locator("summary").click();
    assert.match(await pair.locator(".brief-decision").innerText(), /Front room/);
  }
  for (const width of [320, 390]) {
    await page.setViewportSize({width, height: 844});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert(await briefing.evaluate(el => el.scrollWidth <= el.clientWidth));
    if (process.env.AG_QA_DIR) {
      await briefing.screenshot({path: path.join(process.env.AG_QA_DIR, "bathroom-" + width + ".png")});
    }
  }
  const checks = await page.evaluate(date => {
    const copy = document.querySelector("#morning-text").textContent;
    const unknown = copy.replace("Possible | 1", "Possible | unknown").replace("Unresolved | 1", "Unresolved | 2")
      .replace("Pair 2 | Possible", "Pair 2 | Unresolved");
    const view = morningBriefing(parseMorningSnapshot(unknown, date));
    const malformed = [
      copy.replace("Possible | 1", "Possible | 2"),
      copy.replace("Pair 3 |", "Pair 2 |"),
      copy.replace("Gap | 3 |", "Gap | 4 |"),
      copy.replace("Room 3 |", "Room 2 |"),
      copy.replace("22:10", "12:10"),
      copy.replace("15900 of", "19000 of")
    ];
    return [view.querySelector(".brief-estimate strong").textContent, malformed.every(c => !parseMorningSnapshot(c, date))];
  }, date);
  assert.deepEqual(checks, ["Bathroom trip count unknown", true]);
  console.log("PASS timed camera gaps, possible bathroom trips, exclusions, unknowns and malformed snapshots");
}

async function checkRoutine(page, date, week) {
  // Check the actual disposable dashboard response first. Exercise definite
  // display values separately so the browser checks never tune the estimator.
  const card = page.locator(".brief-routine");
  const current = week.rows[0].routine;
  for (const key of ["bedtime", "arrival", "start"]) {
    assert((await card.locator(".routine-" + key).innerText()).includes(current[key].time ?? "Unknown"));
  }
  assert.match(await card.locator(".routine-times").innerText(), /Bedroom arrival/i);
  assert.match(week.rows[3].routine.arrival.time, /^9:16 PM/);
  assert.match(await page.locator(".week-night").nth(3).locator(".week-arrival").innerText(), /9:16 PM/);
  const example = {
    bedtime: {time: "10:42 PM -0700", reason: "Motion subsided near <Study>."},
    arrival: {time: "12:18 AM -0700", reason: "Activity moved through the passage to <Study>."},
    start: {time: "6:33 AM -0800", reason: "Repeated movement continued into the morning."}
  };
  const checks = await page.evaluate(({date, week, example}) => {
    const report = parseMorningSnapshot(document.querySelector("#morning-text").textContent, date);
    const [first, previous] = week.rows;
    const draw = routine => morningBriefing({...report, week: {...week, rows: [
      {...first, routine},
      {...previous, routine: {bedtime: {time: null, reason: "Evening unavailable."}, start: example.start}},
      ...week.rows.slice(2)
    ]}});
    const invalid = [undefined, null, {}, {...example, start: {time: "25:00", reason: "unusable"}},
      {...example, bedtime: {time: "9:22 PM", reason: 0}}];
    const omitted = invalid.every(value => {
      const fragment = draw(value);
      return !fragment.querySelector(".brief-routine, .week-night.current .week-start") &&
        !!fragment.querySelector(".brief-story") && fragment.querySelectorAll(".week-night").length === 7;
    });
    const legacy = structuredClone(week);
    for (const row of legacy.rows) {
      if (row.routine) delete row.routine.arrival;
      if (row.correction) delete row.correction.arrival;
    }
    legacy.rows[0].routine = {bedtime: example.bedtime, start: example.start};
    const old = morningBriefing({...report, week: legacy}, () => {});
    const compatible = old.querySelector(".routine-bedtime")?.textContent === example.bedtime.time &&
      old.querySelector(".routine-start")?.textContent === example.start.time &&
      old.querySelectorAll(".brief-routine input[type=time]").length === 2 &&
      !old.querySelector(".routine-arrival, .week-arrival, input[name=arrival]");
    document.querySelector("#morning-briefing").replaceChildren(draw(example));
    return omitted && compatible;
  }, {date, week, example});
  assert(checks);
  const selected = page.locator(".week-night.current");
  await card.locator(".routine-evidence summary").click();
  await selected.locator("summary").click();
  for (const [key, {time, reason}] of Object.entries(example)) {
    assert((await card.locator(".routine-" + key).innerText()).includes(time));
    assert((await selected.locator(".week-" + key).innerText()).includes(time));
    assert((await card.locator(".routine-" + key + "-reason").innerText()).includes(reason));
    assert((await selected.locator(".week-" + key + "-reason").innerText()).includes(reason));
  }
  assert.equal(await card.locator("study").count(), 0);
  // The overview's dark current-location style used to leave white text
  // in the selected night's pale panel. Check the actual expanded colors.
  assert(await selected.evaluate(row => {
    function luminance(rgb) {
      const [r, g, b] = rgb.match(/\d+/g).slice(0, 3).map(n => Number(n) / 255)
        .map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    }
    const bg = luminance(getComputedStyle(row).backgroundColor);
    return [...row.querySelectorAll(".week-metrics dd, .week-note")].every(item => {
      const fg = luminance(getComputedStyle(item).color);
      return (Math.max(bg, fg) + 0.05) / (Math.min(bg, fg) + 0.05) >= 4.5;
    });
  }), "Selected night evidence needs readable text against the highlighted background");
  assert.match(await page.locator(".week-night").nth(1).locator(".week-bedtime").innerText(), /—/);
  console.log("PASS distinct bedtime, bedroom arrival and morning start, clock changes, evidence and older reports");
}

async function checkWeek(page, base, narrative, supplement) {
  const week = page.locator(".brief-week");
  await week.waitFor();
  const days = Array.from({length: 7}, (_, i) => {
    const day = new Date(narrative + "T00:00:00Z");
    day.setUTCDate(day.getUTCDate() - i);
    return day.toISOString().slice(0, 10);
  });
  const nights = week.locator("details.week-night");
  assert.deepEqual(await nights.evaluateAll(rows => rows.map(row => row.dataset.date)), days);
  // Stale comparisons must leave the saved story readable on its own.
  assert(await page.evaluate(({date, week}) => {
    const report = parseMorningSnapshot(document.querySelector("#morning-text").textContent, date);
    const mismatched = {...week, end: week.rows[1].date};
    const repeated = {...week, rows: week.rows.map((row, i) => i === 2 ? week.rows[1] : row)};
    return [mismatched, repeated].every(bad => {
      const fragment = morningBriefing({...report, week: bad});
      return !fragment.querySelector(".brief-week, .brief-routine") && !!fragment.querySelector(".brief-story");
    });
  }, {date: narrative, week: supplement.week}));
  await checkRoutine(page, narrative, supplement.week);
  // A lost interval could make activity look less frequent. Keep the observed
  // count but do not promote a median from this interrupted example.
  assert.equal(await page.locator(".brief-story .movement-spacing").count(), 0);
  assert.equal(await week.locator(".week-night.current").getAttribute("data-date"), narrative);
  assert.equal(await nights.first().locator(".week-periods").innerText(), "1");
  assert.match(await nights.first().locator(".week-status").innerText(), /Interrupted checks/);
  assert.equal(await nights.first().locator(".week-bin.active.check-gap").count(), 1);
  assert.match(await nights.first().locator(".week-interruptions").textContent(), /Main passage.*11:00 PM.*11:06 PM/);
  assert.match(await nights.first().locator(".week-morning").innerText(), /7:05 AM/);
  const earlier = nights.nth(1), missing = nights.nth(2), unsaved = nights.nth(3);
  assert.equal(await earlier.locator(".week-periods").innerText(), "3");
  assert.match(await earlier.locator(".week-spacing").innerText(), /Median time between starts · 45 min/);
  assert.equal(await missing.locator(".week-spacing").count(), 0);
  assert.match(await unsaved.locator(".week-spacing").innerText(), /60 min between starts/);
  assert.equal(await earlier.locator(".week-bin.active").count(), 3);
  assert.match(await earlier.locator(".week-morning").innerText(), /7:19 AM/);
  assert.equal(await missing.getAttribute("data-state"), "empty");
  assert.match(await missing.locator(".week-periods").innerText(), /No records/i);
  assert.equal(await missing.locator(".week-bin.active").count(), 0);
  assert.equal(await missing.locator(".week-bedtime, .week-arrival, .week-start").count(), 0);
  assert.match(await missing.locator(".week-signals").innerText(), /First motion.*7:24 AM/);
  assert.equal(await unsaved.locator(".week-periods").innerText(), "2");
  assert.equal(await unsaved.locator(".week-link").count(), 0);
  if (!await earlier.evaluate(row => row.open)) await earlier.locator("summary").click();
  assert.match(await earlier.locator(".week-metrics").innerText(), /50 min/);
  assert.match(await earlier.locator(".week-metrics").innerText(), /40, 50 min/);
  const link = earlier.locator("a.week-link");
  assert.equal(await link.getAttribute("href"), "#morning=" + days[1]);
  // Exercise the opening line independently of a saved interruption. The
  // underlying archive and narrative are not edited for the rendering check.
  assert(await page.evaluate(({date, week}) => {
    const report = parseMorningSnapshot(document.querySelector("#morning-text").textContent, date);
    const current = week.rows[0];
    const synthetic = {...current, interruptions: undefined, periods: 3,
      startSpacing: {minutes: [40, 50], medianMinutes: 45, starts: ["1:10 AM", "1:50 AM", "2:40 AM"]}};
    function view(row) {
      return morningBriefing({...report, week: {...week, rows: [row, ...week.rows.slice(1)]}});
    }
    const good = synthetic.startSpacing;
    for (const startSpacing of [null, {}, {...good, minutes: [50]}, {...good, medianMinutes: "45"},
      {...good, minutes: [0, 0]}, {...good, starts: ["1:00 AM", "2:00 AM", "8:00 AM"]}]) {
      const fragment = view({...synthetic, startSpacing});
      if (fragment.querySelector(".movement-spacing") || !fragment.querySelector(".brief-story")) return false;
    }
    const sample = view(synthetic).querySelector(".movement-spacing");
    document.querySelector(".brief-story").append(sample);
    return sample.textContent.includes("45 min");
  }, {date: narrative, week: supplement.week}));
  const timing = page.locator(".brief-story .movement-spacing");
  await timing.locator("summary").click();
  assert.match(await timing.innerText(), /1:10 AM → 1:50 AM/);
  assert.deepEqual(await timing.locator("li strong").allInnerTexts(), ["40 min", "50 min"]);
  for (const width of [320, 390, 1200]) {
    await page.setViewportSize({width, height: 844});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert(await page.evaluate(() => [...document.querySelectorAll(
      ".brief-week, .week-night summary, .week-metrics, .brief-routine, .routine-evidence, " +
      ".routine-times dd, .week-arrival, .week-start, .week-bedtime, .movement-spacing")]
      .every(el => el.scrollWidth <= el.clientWidth + 1)));
    if (process.env.AG_QA_DIR && width === 390) {
      await page.locator(".brief-routine").screenshot({path: path.join(process.env.AG_QA_DIR, "routine.png")});
      await week.screenshot({path: path.join(process.env.AG_QA_DIR, "week.png")});
    }
    if (process.env.AG_QA_DIR) {
      await timing.screenshot({path: path.join(process.env.AG_QA_DIR, "timing-" + width + ".png")});
    }
  }
  await timing.locator("summary").click();
  assert(!await timing.evaluate(el => el.open));
  await timing.evaluate(el => el.remove());
  await link.click();
  await page.waitForURL(base + "#morning=" + days[1]);
  await week.waitFor({state: "detached"});
  await page.locator("#morning-copy").waitFor();
  assert.equal(await page.locator("#morning-date").inputValue(), days[1]);
  assert.match(await page.locator("#morning-text").textContent(), /3 motion events/);
  assert.equal(await week.count(), 0); // This earlier snapshot predates camera checks.
  assert.equal(await page.locator(".brief-routine").count(), 0);
  console.log("PASS seven dated nights, missing and unsaved nights, expanded metrics, widths and saved link");
}

// Exercise Chrome's real fetch headers with a simulated iPhone and a local
// response for every notice request. No push service or permission dialog.
async function checkNotices(page, base) {
  await require("./camera-push.cjs")();
  const endpoint = "https://push.invalid/example";
  const subscription_id = crypto.createHash("sha256").update(endpoint).digest("hex");
  const posts = [];
  const state = {public_key: Buffer.alloc(65, 4).toString("base64url"), active: false};
  await page.evaluate(endpoint => {
    Object.defineProperty(navigator, "standalone", {value: true});
    Object.defineProperty(Notification, "permission", {value: "granted"});
    window.updateChecks = 0;
    Object.defineProperty(navigator, "serviceWorker", {value: {
      getRegistration: async () => ({active: {scriptURL: location.origin + "/push-worker.js"},
        update: async () => { window.updateChecks++; }})
    }});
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
      if ("subscription" in body) {
        state.active = !!body.subscription;
        state.subscription_id = subscription_id;
      } else {
        const category = "camera" in body ? "camera" : "morning";
        if (!state.camera_eligible || body.subscription_id !== state.subscription_id) {
          return route.fulfill({status: 403});
        }
        state[category] = body[category];
        state.active = state.camera || state.morning;
        if (!state.active) state.camera_eligible = false;
      }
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
  assert.equal(await page.evaluate(() => window.updateChecks), 1);
  const toggle = page.locator("#camera-notice-toggle");
  const inspect = () => page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  assert(await toggle.isHidden());
  Object.assign(state, {camera_eligible: true, camera_named: true, morning: true, camera: false});
  await inspect();
  await toggle.waitFor();
  assert.match(await page.locator("#morning-notices").innerText(), /Room names can appear on your Lock Screen/);
  assert.match(await toggle.innerText(), /Turn on camera/);
  for (const width of [320, 390]) {
    await page.setViewportSize({width, height: 720});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  }
  await toggle.click();
  await toggle.filter({hasText: "Turn off camera"}).waitFor();
  state.subscription_id = "0".repeat(64);
  await inspect();
  await page.locator("#notice-status").filter({hasText: "Another setup has camera alerts"}).waitFor();
  assert(await page.locator("#notice-disable").isHidden() && await toggle.isHidden() && await enable.isHidden());
  state.subscription_id = subscription_id;
  await inspect();
  await page.getByRole("button", {name: "Turn off morning reminders"}).click();
  await page.getByRole("button", {name: "Turn on morning reminders"}).waitFor();
  assert(await page.evaluate(async () => !!await window.pushManager.getSubscription()));
  assert.match(await toggle.innerText(), /Turn off camera/);
  await enable.click();
  await page.getByRole("button", {name: "Turn off morning reminders"}).waitFor();
  await toggle.click();
  await toggle.filter({hasText: "Turn on camera"}).waitFor();
  assert(await page.evaluate(async () => !!await window.pushManager.getSubscription()));
  assert.match(await page.locator("#notice-status").innerText(), /Morning reminders are on/);
  await page.locator("#notice-disable").click();
  await enable.waitFor();
  assert.equal(await page.evaluate(() => window.pushManager.getSubscription()), null);
  assert.deepEqual(posts.slice(1), [{camera: true}, {morning: false}, {morning: true}, {camera: false}, {morning: false}]
    .map(choice => ({origin, body: {...choice, subscription_id}})));
  console.log("PASS independent camera and morning choices, room disclosure, stale setup and shared unsubscribe");
  delete state.morning;
  await enable.click();
  await page.locator("#notice-disable").waitFor();
  state.subscription_id = "0".repeat(64);
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await page.locator("#notice-status").filter({hasText: "Another setup"}).waitFor();
  await page.locator("#notice-disable").click();
  await enable.waitFor();
  assert.deepEqual(posts.slice(6), [{origin, body: {subscription: {endpoint}}}, {origin, body: {subscription: null}}]);
  assert.equal(await page.evaluate(() => window.pushManager.getSubscription()), null);
  console.log("PASS explicit iPhone enrollment, same-origin POSTs, installation mismatch and opt-out");
}

// Simulate only the transport over the existing disposable dashboard. The
// gateway's allowlist and application routes have separate Python tests.
// Use the disposable proxy above. Advance the clock only after the browser
// has handled the previous response. Do not depend on real network outages.
async function checkReconnect(page, base, date) {
  await page.goto("about:blank");
  const now = Date.now();
  await page.clock.install({time: new Date(now - 5000)});
  await page.clock.pauseAt(new Date(now));
  const failures = [503, "network"];
  let calls = 0;
  await page.route(base + "api/state", route => {
    calls++;
    const failure = failures.shift();
    if (failure === "network") return route.abort();
    if (failure) return route.fulfill({status: failure, body: ""});
    return route.fallback();
  });
  const message = page.locator("#viewer-message");
  const retry = page.locator("#viewer-retry");
  const advance = ms => page.clock.fastForward(ms);
  const pending = seconds => message.filter({hasText: "in " + seconds + " second"}).waitFor();
  const stopped = () => message.filter({hasText: "Dashboard unavailable"}).waitFor();
  const opened = async () => {
    await page.locator("#morning-copy").waitFor();
    assert.equal(await page.locator("#morning-date").inputValue(), date);
  };
  await page.goto(base + "#morning=" + date);
  await pending(1);
  await advance(1000);
  await pending(3);
  await advance(3000);
  await opened();
  assert.equal(calls, 3);

  // A mid-session failure must remove private content immediately. After
  // three unsuccessful retries, only explicit retry may resume this page.
  failures.push(502, 503, 504, 503);
  await advance(2500);
  await pending(1);
  await checkCleared(page);
  assert.equal(await page.locator("#sources").textContent(), "");
  assert(await retry.isVisible());
  for (const delay of [1, 3, 8]) {
    await pending(delay);
    await advance(delay * 1000);
  }
  await stopped();
  await advance(30000);
  assert.equal(calls, 7);

  for (const status of [401, 403, 500]) {
    failures.push(status);
    const before = calls;
    await retry.dispatchEvent("click");
    await stopped();
    await advance(30000);
    assert.equal(calls, before + 1);
    await checkCleared(page);
  }

  // Hiding the page cancels retries. Returning and manual retry must not
  // leave a second poll chain or replace the date in the original link.
  failures.push(503, 503);
  await retry.dispatchEvent("click");
  await pending(1);
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", {configurable: true, value: true});
    document.dispatchEvent(new Event("visibilitychange"));
  });
  const hidden = calls;
  await advance(15000);
  assert.equal(calls, hidden);
  await checkCleared(page);
  await page.evaluate(() => {
    delete document.hidden;
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await pending(1);
  await retry.dispatchEvent("click");
  await opened();
  await advance(1500);
  assert.equal(calls, hidden + 2);
  console.log("PASS temporary viewer outage, bounded retries, date recovery, denial and hide");
}

async function checkOverviewExpiry(page, base, token) {
  // checkReconnect left the browser clock paused. Keep the initial response
  // on screen across a render tick, before the next 450 ms status poll.
  const response = await page.request.get(base + "api/state", {headers: {authorization: "Bearer " + token}});
  const state = await response.json();
  const [a, b, c] = state.sources;
  state.last_seen = {room: a.room, age_s: 30, at: new Date().toISOString()};
  state.source_health = {};
  for (const source of state.sources) {
    Object.assign(source, {status: "negative", reason: "No person detected in this frame", age_s: .2});
    state.source_health[source.id] = {gap: false, last_reply_s: .1, consecutive: 0, last_recovery_s: null};
  }
  const none = "No person detected in the current views";
  const conflict = "Fresh detections in multiple rooms";
  const waiting = "Waiting for the next camera check.";
  const why = page.locator("#explanation");
  const location = page.locator("#location");
  await page.route(base + "api/state", route => route.fulfill({json: state}));
  async function display(room, reason) {
    await page.goto("about:blank");
    state.current = {room, reason};
    await page.goto(base + "#overview");
    await page.locator("#sources tr").first().waitFor();
  }
  a.age_s = 1.85;
  await display(null, none);
  assert.equal(await why.textContent(), none);
  await page.clock.fastForward(300);
  assert.equal(await page.locator("#sources .unknown").count(), 1);
  assert.equal(await why.textContent(), waiting);
  assert.equal(await location.textContent(), "Current location unknown");
  assert.equal(await page.locator("#last-room").textContent(), "Study");

  // An expired conflict must never promote the remaining detection.
  a.status = b.status = "positive";
  await display(null, conflict);
  assert.equal(await why.textContent(), conflict);
  await page.clock.fastForward(300);
  assert.equal(await why.textContent(), waiting);
  assert.equal(await location.textContent(), "Current location unknown");
  c.status = "positive";
  await display(null, conflict);
  await page.clock.fastForward(300);
  assert.equal(await why.textContent(), conflict);
  a.status = c.status = "negative";
  await display(b.room, "Fresh detection in one room");
  await page.clock.fastForward(300);
  assert.equal(await location.textContent(), "Main passage");
  assert.equal(await why.textContent(), "Fresh detection in one room");
  b.age_s = 1.85;
  await display(b.room, "Fresh detection in one room");
  await page.clock.fastForward(300);
  assert.equal(await location.textContent(), "Current location unknown");
  assert.equal(await why.textContent(), waiting);

  // The hub can expire an accepted result or reject a late publication.
  Object.assign(b, {status: "negative", age_s: .2});
  Object.assign(a, {age_s: 2.1, status: "unknown", reason: "Observation expired"});
  const incomplete = "Coverage incomplete. No fresh person detection.";
  await display(null, incomplete);
  assert.equal(await why.textContent(), waiting);
  state.source_health[a.id].consecutive = 1;
  await display(null, incomplete);
  assert.equal(await why.textContent(), incomplete);
  b.age_s = 1.85;
  await display(null, incomplete);
  await page.clock.fastForward(300);
  assert.equal(await why.textContent(), "Coverage incomplete. Waiting for fresh evidence.");
  Object.assign(a, {age_s: 1.85, scene_supported: true, reason: "Low contrast"});
  Object.assign(state.source_health[a.id], {consecutive: 0, last_recovery_s: 1, last_gap_checks: 3});
  await display(null, incomplete);
  const card = page.locator("#camera-rooms b").first();
  assert.equal(await card.textContent(), "Restored · Motion and light only");
  await page.clock.fastForward(300);
  assert.equal(await card.textContent(), "Awaiting next reading");
  assert.match(await page.locator("#camera-summary").textContent(), /Gap ended/);
  console.log("PASS current explanation expires with readings, conflict, prior sighting and late reply");
}

async function checkReadOnly(browser, base, token, ending, digest, earlier, measured, narrative) {
  const page = await browser.newPage({ viewport: {width: 390, height: 844} });
  page.setDefaultTimeout(9000);
  let denied = false, unexpected = 0, withhold = false, expired = false, photoAccess = true;
  const photoReads = [];
  let replayRequests = 0, delayed;
  let directionRequests = 0, busyRetries = 0, holdDirection = false, releaseDirection, revokeDirection = false;
  const directionCache = new Map();
  const reads = [];
  await page.route("**/*", async route => {
    const request = route.request();
    const headers = request.headers();
    const api = request.url().startsWith(base + "api/");
    // WebKit routes even the disposable JPEG object URL through this mock.
    if (request.resourceType() === "image" && request.url().startsWith("blob:" + base)) {
      return route.continue();
    }
    if (!request.url().startsWith(base) || request.method() !== "GET" ||
        (api && (headers["x-guardian-viewer"] !== "1" || headers.authorization ||
                 headers["x-guardian-browser"] || request.url().endsWith("/session")))) {
      unexpected++;
      return route.abort();
    }
    if (api && denied) return route.fulfill({status: 403, body: ""});
    if (request.url().includes("/direction/")) {
      directionRequests++;
      if (holdDirection) {
        holdDirection = false;
        await new Promise(resolve => { releaseDirection = resolve; });
      }
      if (revokeDirection) return route.fulfill({status: 404, body: ""});
      const [side, key] = request.url().split("/").slice(-2);
      if (!directionCache.has(key)) {
        const response = await route.fetch({headers: {...headers, authorization: "Bearer " + token,
          "X-Guardian-Still-Index": "1"}});
        const reply = await response.json();
        assert.equal(response.status(), 200);
        if (reply.status === "busy") {
          busyRetries++;
          return route.fulfill({json: reply});
        }
        assert.equal(reply.status, "ok");
        assert.equal(reply.token, key);
        assert.equal(reply.side, side);
        assert(reply.photos.length >= 4 && reply.photos.length <= 16);
        directionCache.set(key, reply);
      }
      // The real read path above uses public fixtures. Supply invented
      // crossings for the presentation tests, independent of their contents.
      const r = directionCache.get(key);
      return route.fulfill({json: {...r, side, outcome: r.index ? "both" : "limited",
        first: r.index ? side : "unclear", last: r.index ? (side === "left" ? "right" : "left") : "unclear"}});
    }
    if (request.url().endsWith("/review")) {
      const which = ++replayRequests;
      if (which === 2) await new Promise(resolve => { delayed = resolve; });
      return route.fulfill({json: {
        status: "ok", nano: {score: .43, threshold: .35, found: true, box: [.15, .2, .55, .65]},
        yolox: {score: .13, threshold: .30, found: false, box: null}
      }});
    }
    if (request.url().endsWith("/image")) {
      photoReads.push(request.url());
      if (expired) return route.fulfill({status: 404, body: ""});
    }
    if (request.url().endsWith(measured + "/context")) {
      // Legacy report must still open if the optional replay is unavailable.
      return route.fulfill({status: 503, body: ""});
    }
    if (api) {
      const paired = {...headers, authorization: "Bearer " + token};
      if (request.url().endsWith("/context")) paired["X-Guardian-Still-Index"] = "1";
      if (request.url().startsWith(base + "api/mornings/")) reads.push(request.url().slice(base.length));
      if (request.url().startsWith(base + "api/overnight?")) unexpected++;
      if ((withhold || !photoAccess) && request.url() === base + "api/state") {
        const response = await route.fetch({headers: paired});
        const json = await response.json();
        if (withhold) json.morning_reports.mornings = json.morning_reports.mornings.filter(date => date !== earlier);
        if (!photoAccess) json.sources.forEach(source => { source.event_images = false; });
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
  await page.locator("#morning-briefing").waitFor();
  assert(await page.locator("#camera-context").isVisible());
  assert.match(await page.locator("#camera-time").innerText(), /^As of /);
  assert.equal(await page.locator("#morning-copy #camera-status").count(), 0);
  assert.match(await page.locator("#morning-briefing").innerText(), /\b126\b/);
  assert.equal(await page.locator(".brief-group").count(), 1);
  await page.locator("#morning-briefing select").selectOption("2");
  assert.equal(await page.locator(".brief-group").count(), 8);
  await page.getByRole("button", {name: "Show more activity"}).click();
  assert.equal(await page.locator(".brief-group").count(), 16);
  await page.locator("#morning-briefing select").selectOption("5");
  assert.equal(await page.locator(".brief-group").count(), 1);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.waitForResponse(base + "api/state");
  assert.deepEqual(reads, ["api/mornings/" + ending + ".txt"]);
  await page.locator("#morning-date").selectOption(earlier);
  await page.waitForURL(base + "#morning=" + earlier);
  await page.locator("#morning-copy").waitFor();
  await checkBriefing(page);
  withhold = true;
  await page.locator("#morning-feedback").filter({hasText: "No saved report for " + earlier}).waitFor();
  await checkCleared(page);
  assert.equal(await page.locator("#morning-date").inputValue(), "");
  withhold = false;
  await page.locator("#morning-copy").waitFor();
  assert.match(await page.locator("#morning-text").textContent(), /2 possible trips/);
  await page.goto(base + "#morning=2030-02-30");
  await page.locator("#morning-feedback").filter({hasText: "invalid date"}).waitFor();
  await checkCleared(page);
  assert.equal(await page.locator("#morning-date").inputValue(), "");
  assert.deepEqual(reads.slice(1), Array(2).fill("api/mornings/" + earlier + ".txt"));
  await page.goto(base + "#morning=" + measured);
  await checkBathroom(page, measured);
  assert.equal(await page.locator(".brief-week").count(), 0); // Context was withheld.
  assert.equal(await page.locator(".brief-routine").count(), 0);
  const context = page.waitForResponse(base + "api/mornings/" + narrative + "/context");
  await page.goto(base + "#morning=" + narrative);
  await page.locator(".brief-story").waitFor();
  assert.equal(page.url(), base + "#morning=" + narrative);
  assert.match(await page.title(), /AmbientGuardian/);
  const supplement = await (await context).json();
  // Interrupted direction storage must not hide the independent caregiver editors.
  assert(await page.evaluate(({narrative, supplement}) => {
    const report = parseMorningSnapshot(document.querySelector("#morning-text").textContent, narrative);
    const row = supplement.tripHistory.find(day => day.date === narrative);
    row.directionsAvailable = false;
    delete row.version;
    const view = morningBriefing({...report, ...supplement}, null, null, () => {}, null, () => {});
    return view.querySelectorAll(".trip-entry select").length === row.total &&
      view.querySelector(".trip-current").textContent.includes("Saved directions are unavailable");
  }, {narrative, supplement}));
  assert(await page.evaluate(({narrative, supplement}) => {
    const report = parseMorningSnapshot(document.querySelector("#morning-text").textContent, narrative);
    const clone = () => JSON.parse(JSON.stringify(supplement));
    const view = data => morningBriefing({...report, ...data}, null, null, () => {}, null, () => {});
    const first = clone();
    const current = first.tripHistory.find(day => day.date === narrative);
    if (!current || !current.total) return false;
    const items = first.outingReviews.items;
    items.forEach(item => { item.assessment = null; });
    Object.assign(current, {likely: 0, uncertain: 0, unreviewed: current.total,
      directionsAvailable: false, side: null, version: null});
    current.entries.forEach(entry => { entry.direction = null; });
    const empty = view(first).querySelector(".trip-current").textContent;
    const done = clone();
    const reviewed = done.tripHistory.find(day => day.date === narrative);
    done.outingReviews.items.forEach(item => { item.assessment = "elsewhere"; });
    Object.assign(reviewed, {likely: 0, uncertain: 0, unreviewed: 0,
      directionsAvailable: false, side: null, version: null});
    reviewed.entries.forEach(entry => { entry.direction = null; });
    const zero = view(done).querySelector(".trip-current").textContent;
    const unmatched = clone();
    const row = unmatched.tripHistory.find(day => day.date === narrative);
    const target = row.entries.find(entry => entry.index === null) || row.entries[0];
    row.entries.forEach(entry => { entry.index = null; entry.direction = null; });
    unmatched.outingReviews.items.forEach(item => { item.assessment = item.id === target.id ? "bathroom" : null; });
    Object.assign(row, {likely: 1, uncertain: 0, unreviewed: row.total - 1, patterns: 1,
      directionsAvailable: true, version: "a".repeat(64), side: "left", stale: false,
      checked: 1, clearer: 1, limited: 0, returns: 1, likelyChecked: 0, likelyUnmatched: 1, likelyUnchecked: 0});
    const unavailable = view(unmatched).querySelector(".trip-current").textContent;
    return /Not yet reviewed.*unreviewed/.test(empty) &&
      /None marked likely.*0 unreviewed.*0 uncertain/.test(zero) &&
      /Direction agreement unavailable for 1 likely trip/.test(unavailable);
  }, {narrative, supplement}));
  assert.equal(await page.locator(".routine-edit").count(), 0, "Viewer without a correction grant");
  assert.equal(await page.locator(".outing-review select").count(), 0, "Viewer without an outing grant");
  assert.match(await page.locator(".brief-trip-summary").innerText(), /1 passage to review/);
  assert.match(await page.locator(".brief-followup").innerText(), /First motion in Study at 7:05 AM/);
  assert.equal(await page.locator(".brief-track").count(), 3);
  assert.equal(await page.locator(".brief-track .brief-bin.check-gap").count(), 6);
  assert.match(await page.locator(".brief-caution").innerText(), /dashboard restart/);
  assert.equal(await page.locator(".brief-period-row").count(), 4);
  assert.equal(await page.locator(".brief-bin.selected").count(), 3);
  await page.locator(".brief-track").nth(1).press("Enter");
  assert.match(await page.locator(".brief-inspector").innerText(), /11:00 PM/);
  assert.match(await page.locator(".brief-inspector").innerText(), /Interrupted checks in Study/);
  await page.locator(".brief-next").click();
  assert.match(await page.locator(".brief-inspector").innerText(), /11:15 PM/);
  await page.locator(".brief-prev").click();
  await page.locator(".brief-trip summary").first().click();
  assert.match(await page.locator(".brief-trip").first().innerText(), /brightened and dimmed/);
  const measures = page.locator(".night-measures");
  assert.deepEqual(await measures.locator("dd").allTextContents(), ["1", "1", "Unknown"]);
  assert.match(await measures.innerText(), /Movement periods.*Possible outings.*Bathroom trips/s);
  assert.match(await page.locator(".passage-lead").innerText(), /1 other pattern.*outside the count/s);
  assert.match(await page.locator(".week-night.current .week-status").innerText(),
    /1 possible outing.*1 partial.*Bathroom estimate unknown/);
  assert.doesNotMatch(await page.locator(".brief-story").innerText(), /pair of short bursts/);
  assert.match(await page.locator("#morning-text").textContent(), /pair of short bursts/);
  assert(await page.evaluate(({date, context}) => {
    const saved = parseMorningSnapshot(document.querySelector("#morning-text").textContent, date);
    const activity = context.passageActivity;
    return [undefined, null, [{key: "passage0"}], [...activity.patterns].reverse().slice(1)].every(patterns => {
      const f = morningBriefing({...saved, week: context.week, passageActivity: {...activity, patterns}});
      return f.querySelectorAll(".night-measures dd").length === 3 &&
        f.querySelectorAll(".night-measures dd")[1].textContent === "Unknown" &&
        f.querySelector(".brief-trip-summary").textContent.includes("1 passage to review");
    });
  }, {date: narrative, context: supplement}));
  await page.locator(".review-jump").click();
  assert(await page.locator(".passage-evidence").evaluate(el => el === document.activeElement));
  const possibleOuting = page.locator(".passage-evidence-row.passage-pattern").nth(1);
  await possibleOuting.locator("summary").click();
  assert.match(await possibleOuting.innerText(), /Possible outing.*both bursts.*during the pause/s);
  assert.equal(await possibleOuting.locator(".review-photos").count(), 1);
  await possibleOuting.locator("summary").click();
  assert.equal(photoReads.length, 0);
  const dialog = page.locator(".review-gallery");
  const direction = page.locator(".direction-check");
  const runDirection = direction.locator(".direction-run");
  const clearDirection = direction.locator(".direction-clear");
  assert.equal(directionRequests, 0);
  assert.equal(supplement.directionChecks?.length, 2);
  assert.equal(await direction.locator("select").inputValue(), "left");
  const originalText = await page.locator("#morning-text").textContent();
  await runDirection.click();
  await direction.getByText("2 possible bathroom approaches").waitFor({timeout: 18000});
  assert.equal(directionRequests - busyRetries, 2);
  assert.equal(photoReads.length, 0);
  assert.match(await direction.innerText(), /1 clearer.*1 with limited evidence/);
  assert.match(await direction.innerText(), /visible for 1 of 2/);
  // The intervening person notice is in the passage itself.
  assert.doesNotMatch(await direction.innerText(), /another room reporting/);
  assert.equal(await page.locator(".direction-save, .trip-remove:visible").count(), 0);
  const secondRow = direction.locator(".direction-row").last();
  await secondRow.locator("summary").click();
  assert.match(await secondRow.innerText(), /passage also registered a person/);
  await secondRow.locator("summary").click();
  const directionRow = direction.locator(".direction-row").first();
  await directionRow.locator("summary").click();
  assert.match(await directionRow.innerText(), /Only one burst/);
  for (const width of [320, 390, 1200]) {
    await page.setViewportSize({width, height: 850});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    if (process.env.AG_QA_DIR) await direction.screenshot({
      path: path.join(process.env.AG_QA_DIR, "direction-" + width + ".png")});
  }
  await page.setViewportSize({width: 390, height: 844});
  await directionRow.locator("button").last().click();
  await dialog.locator("img").waitFor();
  assert.match(await dialog.innerText(), /Main passage/);
  await dialog.getByText("Close").click();
  assert.equal(photoReads.length, 1);
  photoReads.length = 0;
  await direction.locator("select").selectOption("right");
  assert.equal(await direction.locator(".direction-row").count(), 0);
  await runDirection.click();
  await direction.getByText("2 possible bathroom approaches").waitFor();
  await clearDirection.click();
  assert.equal(await direction.locator(".direction-row").count(), 0);
  holdDirection = true;
  const pending = page.waitForRequest(r => r.url().includes("/direction/"));
  await runDirection.click();
  await pending;
  await clearDirection.click();
  const response = page.waitForResponse(r => r.url().includes("/direction/"));
  releaseDirection();
  await response;
  assert.equal(directionRequests - busyRetries, 5);
  assert.equal(await direction.locator(".direction-row").count(), 0);
  revokeDirection = true;
  await runDirection.click();
  await direction.getByText(/permissions changed/).waitFor();
  assert.equal(await direction.locator(".direction-row").count(), 0);
  assert.equal(await page.locator("#morning-text").textContent(), originalText);
  console.log("PASS opt-in directional replay, mixed support, evidence, mirrored side, stop and revocation");
  await page.locator(".brief-trip .review-photos").first().click();
  await dialog.locator("img").waitFor();
  assert.equal(photoReads.length, 1);
  assert.match(await dialog.innerText(), /Main passage/);
  const blob = await dialog.locator("img").getAttribute("src");
  // This synthetic disagreement is independent of the public image content.
  assert.equal(replayRequests, 0);
  const review = dialog.locator(".review-detection");
  await review.click();
  await dialog.getByText("The models disagree").waitFor();
  const outline = dialog.locator("svg rect.hub-vote");
  assert.equal(await outline.count(), 1);
  assert.equal(await dialog.locator("svg rect.second-vote").count(), 0);
  assert((await dialog.getByText("Next").boundingBox()).y < (await review.boundingBox()).y);
  assert(await dialog.evaluate(root => {
    const image = root.querySelector("img");
    const rect = root.querySelector("rect").getBoundingClientRect();
    const r = image.getBoundingClientRect();
    const scale = Math.min(r.width/image.naturalWidth, r.height/image.naturalHeight);
    const w = image.naturalWidth * scale, h = image.naturalHeight * scale;
    return Math.abs(rect.x - (r.x + (r.width-w)/2 + w*.15)) < 1 &&
      Math.abs(rect.y - (r.y + (r.height-h)/2 + h*.2)) < 1 &&
      Math.abs(rect.width - w*.4) < 1 && root.scrollWidth <= root.clientWidth + 1;
  }));
  if (process.env.AG_QA_DIR) {
    await dialog.screenshot({path: path.join(process.env.AG_QA_DIR, "review-example.png")});
  }
  await dialog.getByLabel("Show NanoDet outline").uncheck();
  assert.equal(await outline.getAttribute("visibility"), "hidden");
  await review.click();
  assert.equal(await outline.count(), 0);
  const inFlight = page.waitForRequest(r => r.url().endsWith("/review"));
  await review.click();
  await inFlight;
  await dialog.getByText("Next").click();
  await dialog.locator("img").waitFor();
  const returned = page.waitForResponse(r => r.url().endsWith("/review"));
  delayed();
  await returned;
  assert.equal(await dialog.locator("rect").count(), 0);
  assert.equal(await review.getAttribute("aria-expanded"), "false");
  assert.equal(replayRequests, 2);
  console.log("PASS full-frame replay, visible disagreement, opt-in and stale-result dismissal");
  assert.equal(photoReads.length, 2);
  assert.notEqual(photoReads[0], photoReads[1]);
  assert.notEqual(blob, await dialog.locator("img").getAttribute("src"));
  if (process.env.AG_YEAR) {
    // Simulate a still reaching its original deadline while the gallery stays open.
    await page.evaluate(id => {
      closeGallery();
      openGallery([{id, room: "Example", time: "2:15 AM", type: "person_detected",
                    expiresAt: hubNow() + 3200}], () => true);
    }, photoReads[1].split("/").at(-2));
    await dialog.locator("img").waitFor();
    await dialog.locator(".review-detection").click();
    await dialog.locator("rect").waitFor();
    await dialog.getByText(/photo has expired/).waitFor();
    assert.equal(await dialog.locator("img").getAttribute("src"), null);
    assert.equal(await dialog.locator("rect, .still-tools").count(), 0);
    assert(await page.locator("#morning-copy").isVisible());
    console.log("PASS expired photo released from open gallery with event detail preserved");
  }
  await page.keyboard.press("Escape");
  await dialog.waitFor({state: "detached"});
  const excluded = page.locator('.brief-trip[data-status="Excluded"]');
  await excluded.locator("summary").click();
  await excluded.getByText("Check Front room first").click();
  await dialog.locator("img").waitFor();
  assert.match(await dialog.innerText(), /Photo 2 of 3/);
  assert.match(await dialog.innerText(), /Front room/);
  await dialog.getByText("Previous").click();
  await dialog.locator("img").waitFor();
  assert.match(await dialog.innerText(), /Main passage/);
  await dialog.getByText("Close").click();
  console.log("PASS alternate room evidence opens first for an excluded pair");
  await page.locator(".review-jump").click();
  const evidence = page.locator(".passage-evidence-row").first();
  await evidence.locator("summary").click();
  assert.match(await evidence.innerText(), /uneven/);
  expired = true;
  await evidence.locator("button").click();
  await dialog.getByText(/Photo unavailable/).waitFor();
  assert.equal(await dialog.locator("img[src]").count(), 0);
  expired = false;
  await dialog.getByText("Close").click();
  await page.locator(".passage-highlight summary").first().click();
  await page.locator(".passage-highlight .review-photos").first().click();
  await dialog.locator("img").waitFor();
  await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
  await dialog.waitFor({state: "detached"});
  await checkCleared(page);
  await page.evaluate(() => window.dispatchEvent(new Event("pageshow")));
  await page.locator(".brief-story").waitFor();
  await evidence.locator("summary").click();
  await page.locator(".passage-highlight summary").first().click();
  console.log("PASS dated passage pairs, no image prefetch, photo navigation, dismissal, expiry and backgrounding");
  await page.locator(".brief-pauses summary").click();
  for (const width of [320, 390, 1200]) {
    await page.setViewportSize({width, height: 844});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (process.env.AG_QA_DIR) {
      await page.locator(".passage-lead").screenshot({path: path.join(process.env.AG_QA_DIR, "counts-" + width + ".png")});
    }
    if (process.env.AG_QA_DIR && width === 390) {
      await page.locator(".brief-chart").screenshot({path: path.join(process.env.AG_QA_DIR, "chart.png")});
      await page.locator(".brief-story").screenshot({path: path.join(process.env.AG_QA_DIR, "story.png")});
      await page.locator(".passage-evidence").screenshot({path: path.join(process.env.AG_QA_DIR, "evidence.png")});
    }
  }
  console.log("PASS automatic story, timeline navigation, review evidence, post-cutoff update and width checks");
  // A change at the viewer alone does not increment the hub settings version.
  await evidence.locator("button").click();
  await dialog.locator("img").waitFor();
  photoAccess = false;
  await dialog.waitFor({state: "detached"});
  assert.equal(await page.locator(".review-photos").count(), 0);
  assert.equal(await page.locator(".direction-check").count(), 0);
  assert(await page.locator(".passage-lead").isVisible());
  photoAccess = true;
  console.log("PASS withdrawing only photo access drops an open image and keeps the briefing");
  await checkWeek(page, base, narrative, supplement);
  await page.goto(base + "#morning=" + ending);
  await page.locator("#morning-copy").waitFor();
  denied = true;
  await page.locator("#viewer-retry").waitFor();
  await checkCleared(page);
  assert.equal(await page.locator("#key:visible, #lock:visible, #settings-open:visible").count(), 0);
  denied = false;
  await page.locator("#viewer-retry").click();
  await page.locator("#morning-copy").waitFor();
  assert.equal(await page.locator("#morning-date").inputValue(), ending);
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", {configurable: true, value: true});
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await checkCleared(page);
  await page.evaluate(() => {
    delete document.hidden;
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await page.locator("#morning-copy").waitFor();
  assert.equal(await page.locator("#morning-date").inputValue(), ending);
  await checkDownload(page, ending, digest);
  await checkNotices(page, base);
  await page.evaluate(() => { location.hash = "settings"; });
  await page.locator("#overview").waitFor();
  await checkCleared(page);
  assert.equal(await page.locator("#settings:visible, #settings-open:visible").count(), 0);
  await checkReconnect(page, base, ending);
  await checkOverviewExpiry(page, base, token);
  assert.equal(unexpected, 0);
  await page.close();
  console.log("PASS dated read-only links, missing and invalid mornings, access withdrawal, retry and settings suppression");
}

async function checkPair(page, base, date, format, expire) {
  const endpoint = base + "api/mornings/" + date;
  const initial = page.waitForResponse(endpoint + "/context");
  await page.goto(base + "#morning=" + date);
  const context = await (await initial).json();
  const legacy = format === "legacy";
  const saved = page.locator(legacy ? ".brief-pair" : ".brief-trip");
  const motion = page.locator(".passage-pattern");
  const selected = page.locator(".trip-current");
  await selected.waitFor();
  assert.match(await selected.innerText(), /1 possible.*Not yet reviewed.*2 unreviewed/s);
  const text = await page.locator("#morning-text").textContent();
  const original = context.outingReviews.items.find(item => item.refs.includes("trip0"));
  const movement = context.tripHistory[0].entries.find(item => item.index === 0);
  assert.notEqual(original.id, movement.id);
  await saved.locator("summary").click();
  await motion.locator("summary").click();
  const gallery = page.locator(".review-gallery");
  async function checkGallery(row, caption) {
    await row.locator(".review-photos").click();
    await gallery.locator("img[src]").waitFor();
    assert.match(await gallery.innerText(), caption);
    await gallery.getByText("Close").click();
  }
  if (legacy) {
    assert.match(text, /1:10:05 AM/);
    assert.equal(await saved.locator(".review-photos").count(), 0);
    await checkGallery(motion, /1:10:15 AM.*Main passage/);
  } else {
    await checkGallery(saved, /1:11:05 AM.*Main passage/);
    await checkGallery(motion, /1:10:30 AM.*Front room/);
    assert.doesNotMatch(await motion.innerText(), /No person detection in Front room/);
  }
  async function write(row, id, assessment) {
    if (assessment) await row.locator("select").selectOption(assessment);
    const response = page.waitForResponse(endpoint + "/outing");
    await row.getByText(assessment ? "Save review" : "Clear review").click();
    assert.equal((await response).request().postDataJSON().outing, id);
    await row.getByText(assessment ? /Review saved/ : /Review cleared/).waitFor();
  }
  assert.match(await motion.locator("summary").innerText(), /1:10 AM.*1:14 AM.*Possible outing/s);
  await write(saved, original.id, "bathroom");
  assert.match(await saved.locator("summary").innerText(), /Likely bathroom/);
  assert.doesNotMatch(await motion.locator("summary").innerText(), /Possible bathroom trip|Caregiver/);
  assert.equal(await motion.locator("select").inputValue(), "");
  await write(motion, movement.id, "uncertain");
  await page.locator(".direction-run").click();
  await page.locator(".direction-save").waitFor({timeout: 24000});
  assert.match(await selected.innerText(), /Not saved/);
  const rows = page.locator(".trip-entry");
  const linked = rows.filter({hasText: "Caregiver · Likely bathroom"});
  const independent = rows.filter({hasText: "Caregiver · Uncertain"});
  await page.locator(".direction-row summary").click();
  await page.getByText("Review this trip").click();
  assert.equal(await independent.locator("select").inputValue(), "uncertain");
  assert(await independent.evaluate(el => el.open));
  assert.equal(await linked.locator(".review-photos").count(), legacy ? 0 : 1);
  await page.locator(".direction-save").click();
  await page.locator(".trip-status").filter({hasText: /Directions saved/}).waitFor();
  assert.match(await selected.innerText(), /Direction agreement unavailable for 1 likely trip/);
  // The original snapshot and both assessments survive a context without stills.
  expire();
  await page.reload();
  await selected.waitFor();
  assert.equal(await page.locator("#morning-text").textContent(), text);
  assert.equal(await page.locator(".review-photos, .direction-run").count(), 0);
  assert.match(await selected.innerText(), /1 likely.*0 unreviewed.*1 uncertain.*Direction agreement unavailable/s);
  await page.locator(".trip-list > summary").click();
  assert.match(await linked.locator(".trip-verdict").textContent(), /Direction agreement unavailable/);
  assert.match(await independent.locator(".trip-verdict").textContent(), /Saved direction/);
  await motion.locator("summary").click();
  await write(motion, movement.id, null);
  assert.match(await saved.locator("summary").innerText(), /Likely bathroom/);
  await saved.locator("summary").click();
  await write(saved, original.id, null);
  assert.match(await selected.innerText(), /Not yet reviewed.*2 unreviewed/s);
  await page.locator(".trip-remove").click();
  await page.locator(".trip-confirm").click();
  await page.getByText("Saved directions cleared.").waitFor();
  console.log("PASS " + format + " exact-pair evidence, separate edits, direction, reload without photos and clearing");
}

async function checkCorrections(browser, base, token, date, pairFormat = null) {
  // Only simulate the viewer proxy. Use the disposable dashboard's real
  // archive, version checks and context responses, including across tabs.
  const context = await browser.newContext({viewport: {width: 390, height: 844}, locale: "en-US"});
  context.setDefaultTimeout(6500);
  const endpoint = base + "api/mornings/" + date + "/correction";
  const outingEndpoint = base + "api/mornings/" + date + "/outing";
  const directionEndpoint = base + "api/mornings/" + date + "/directions";
  let directionWrites = 0, expired = false;
  const errors = [];
  context.on("page", p => p.on("pageerror", error => errors.push(error.message)));
  await context.route("**/*", async route => {
    const req = route.request(), headers = req.headers();
    const api = req.url().startsWith(base + "api/");
    // WebKit routes the local image blob through the simulated viewer too.
    if (req.resourceType() === "image" && req.url().startsWith("blob:" + base)) return route.continue();
    const write = req.method() === "POST" && [endpoint, outingEndpoint, directionEndpoint].includes(req.url()) &&
      headers.origin === new URL(base).origin && headers["content-type"] === "application/json";
    if (!req.url().startsWith(base) || (req.method() !== "GET" && !write) ||
        (api && (headers["x-guardian-viewer"] !== "1" || headers.authorization || headers["x-guardian-browser"]))) {
      errors.push("Unexpected viewer request");
      return route.abort();
    }
    if (write && req.url() === directionEndpoint) directionWrites++;
    if (expired && req.url().endsWith("/context")) {
      // Simulate only photo expiry. Keep the actual persisted review and direction response.
      const response = await route.fetch({headers: {...headers, authorization: "Bearer " + token,
        "X-Guardian-Still-Index": "1"}});
      const json = await response.json();
      delete json.stills;
      delete json.directionChecks;
      return route.fulfill({response, json});
    }
    if (api) return route.continue({headers: {...headers, authorization: "Bearer " + token,
      ...(write && req.url() !== endpoint ? {"X-Guardian-Outing-Editor": "1"} : {}),
      ...(req.url().endsWith("/context") || req.url().includes("/direction/") || req.url() === directionEndpoint ?
          {"X-Guardian-Still-Index": "1"} : {})}});
    if (req.resourceType() !== "document") return route.continue();
    const response = await route.fetch();
    const body = (await response.text()).replace('<html lang="en">',
      '<html lang="en" data-tailnet-viewer data-routine-editor data-outing-editor>');
    await route.fulfill({response, body});
  });
  if (pairFormat) {
    await checkPair(await context.newPage(), base, date, pairFormat, () => { expired = true; });
    assert.deepEqual(errors, []);
    await context.close();
    return;
  }
  const open = async () => {
    const p = await context.newPage();
    await p.goto(base + "#morning=" + date);
    await p.locator(".brief-routine .routine-edit > summary").click();
    return p;
  };
  const page = await open(), other = await open();
  const card = page.locator(".brief-routine");
  const editor = card.locator(".routine-edit");
  const original = await page.locator("#morning-text").textContent();
  {
    const trip = page.locator('.brief-trip[data-status="Excluded"]').first();
    await trip.locator("summary").click();
    const input = trip.locator(".outing-review select");
    await input.selectOption("incorrect");
    for (const width of [320, 390]) {
      await page.setViewportSize({width, height: 844});
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      assert(await trip.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
    }
    const [outcome] = await Promise.all([page.waitForResponse(outingEndpoint), trip.getByText("Save review").click()]);
    assert.equal(outcome.status(), 200);
    assert.deepEqual(Object.keys(outcome.request().postDataJSON()).sort(), ["assessment", "date", "outing", "version"]);
    const reviewed = await outcome.json();
    assert(!reviewed.stills && !reviewed.outingTargets);
    const entry = reviewed.outingReviews.items.find(item => item.assessment === "incorrect");
    assert.equal(entry.original, "Excluded");
    await trip.getByText("Review saved. Original unchanged.").waitFor();
    assert.match(await page.locator(".outing-tally").innerText(), /1 of .*reviewed/);
    assert.match(await trip.locator("summary").innerText(), /Excluded/);
    if (process.env.AG_QA_DIR) {
      await trip.screenshot({path: path.join(process.env.AG_QA_DIR, "outing-example.png")});
    }
    const stale = other.locator('.brief-trip[data-status="Excluded"]').first();
    await stale.locator("summary").click();
    await stale.locator(".outing-review select").selectOption("elsewhere");
    const [blocked] = await Promise.all([other.waitForResponse(outingEndpoint), stale.getByText("Save review").click()]);
    assert.equal(blocked.status(), 409);
    await stale.getByText(/Reopen the report before editing/).waitFor();
    const restored = await open();
    assert.match(await restored.locator('.brief-trip[data-status="Excluded"]').first().innerText(), /Incorrect detection/);
    assert.equal(await restored.locator("#morning-text").textContent(), original);
    // An interrupted write is ambiguous. Only the caregiver may repeat it.
    let attempts = 0;
    await restored.route(outingEndpoint, route => {
      attempts++;
      return route.fulfill({status: 503, body: ""});
    });
    const interrupted = restored.locator('.brief-trip[data-status="Excluded"]').first();
    await interrupted.locator("summary").click();
    await interrupted.locator(".outing-review select").selectOption("uncertain");
    await interrupted.getByText("Save review").click();
    await interrupted.getByText(/Save could not be verified/).waitFor();
    await restored.route(base + "api/state", route => route.fulfill({status: 503, body: ""}), {times: 1});
    await restored.locator("#viewer-retry").waitFor();
    await checkCleared(restored);
    await interrupted.waitFor();
    assert.match(await interrupted.innerText(), /Incorrect detection/);
    assert.equal(attempts, 1);
    await restored.close();
    await input.selectOption("uncertain");
    await trip.getByText("Save review").click();
    await trip.locator(".outing-label").filter({hasText: "Uncertain"}).waitFor();
    await trip.getByText("Clear review").click();
    await trip.getByText("Review cleared.").waitFor();
    assert.equal(await trip.locator(".outing-label").isVisible(), false);
    assert.equal(await page.locator("#morning-text").textContent(), original);
    await trip.locator("summary").click();
    console.log("PASS individual outing edit, original assessment, stale tab, reload, clear and text integrity");
  }
  // Run the actual fixture model and save the returned findings, never a fabricated verdict.
  {
    const history = page.locator(".trip-history"), selected = history.locator(".trip-current");
    await page.getByRole("button", {name: "Bathroom trip history"}).click();
    assert(await history.evaluate(el => el === document.activeElement));
    assert.match(await selected.innerText(), /Not saved.*Not yet reviewed.*unreviewed/s);
    const run = page.locator(".direction-run"), save = page.locator(".direction-save");
    await run.click();
    await save.waitFor({timeout: 24000});
    assert.equal(directionWrites, 0);
    await page.locator(".direction-clear").click();
    assert.equal(await save.count(), 0);
    assert.match(await selected.innerText(), /Not saved/);
    await run.click();
    await save.waitFor({timeout: 24000});
    const row = page.locator(".direction-row").first();
    await row.locator("summary").click();
    await row.getByText("Review this trip").click();
    const candidate = history.locator(".trip-entry[open]");
    assert.equal(await candidate.count(), 1);
    assert.match(await candidate.innerText(), /Only one burst/);
    await candidate.locator("select").selectOption("bathroom");
    await candidate.getByText("Save review").click();
    await candidate.getByText("Review saved. Original unchanged.").waitFor();
    assert.match(await selected.innerText(), /Not saved.*1 likely.*unreviewed.*0 uncertain/s);
    assert.equal(directionWrites, 0);
    const [response] = await Promise.all([page.waitForResponse(directionEndpoint), save.click()]);
    assert.equal(response.status(), 200);
    assert.equal(directionWrites, 1);
    const payload = response.request().postDataJSON();
    assert.deepEqual(Object.keys(payload).sort(), ["date", "receipts", "side", "version"]);
    assert.equal(payload.receipts.length, 2);
    assert.equal(payload.side, "left");
    const result = await response.json();
    assert.deepEqual(Object.keys(result).sort(), ["date", "digest", "tripHistory"]);
    assert.doesNotMatch(JSON.stringify(result), /receipt|photos|expiresAt|"box"/);
    assert.equal(result.tripHistory[0].checked, 2);
    await history.getByText(/Directions saved/).waitFor();
    assert.match(await selected.innerText(), /Bathroom on the left.*2 of 2/);
    assert.match(await selected.innerText(), /Direction supported [01] of 1 checked/);
    await history.locator(".trip-trend > summary").click();
    assert.equal(await history.locator(".trip-day").count(), 7);
    assert.match(await history.locator(".trip-day").first().innerText(), /2 of 2 checked.*1 likely/s);
    for (const width of [320, 390, 1200]) {
      await page.setViewportSize({width, height: 844});
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      assert(await history.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      if (process.env.AG_QA_DIR) await history.screenshot({
        path: path.join(process.env.AG_QA_DIR, "history-" + width + ".png")});
    }
    const restored = await open();
    const prior = restored.locator(".trip-history");
    assert.match(await prior.locator(".trip-current").innerText(), /1 likely.*Bathroom on the left/s);
    assert.equal(await restored.locator(".direction-row").count(), 0);
    assert.equal(await restored.locator("#morning-text").textContent(), original);
    await prior.locator(".trip-remove").click();
    await prior.locator(".trip-cancel").click();
    assert.equal(directionWrites, 1);
    await prior.locator(".trip-remove").click();
    await prior.locator(".trip-confirm").click();
    await prior.getByText("Saved directions cleared.").waitFor();
    assert.match(await prior.locator(".trip-current").innerText(), /Not saved.*1 likely/s);
    await history.locator(".trip-remove").click();
    await history.locator(".trip-confirm").click();
    await history.getByText(/saved history changed/).waitFor();
    await candidate.locator("select").selectOption("uncertain");
    await candidate.getByText("Save review").click();
    await selected.getByText(/1 uncertain/).waitFor();
    assert.match(await selected.innerText(), /None marked likely/);
    await candidate.getByText("Clear review").click();
    await candidate.getByText("Review cleared.").waitFor();
    assert.match(await selected.innerText(), /0 uncertain/);
    await restored.goto(base + "#morning=" + date + "&trips");
    await restored.locator(".trip-trend[open] .trip-day").first().waitFor();
    assert.match(await prior.locator(".trip-current").innerText(), /Not yet reviewed.*0 uncertain/s);
    assert.equal(directionWrites, 3);
    await restored.close();
    await page.setViewportSize({width: 390, height: 844});
    console.log("PASS explicit direction save and clear, stale edit, partial review, trend, narrow layout and reload");
  }
  assert.match(await card.locator(".routine-arrival").innerText(), /Unknown/);
  assert.equal(await editor.getByLabel("Bedroom arrival", {exact: true}).count(), 1);
  await editor.locator("input[name=bedtime]").fill("23:14");
  await editor.locator("input[name=arrival]").fill("00:31");
  await editor.locator("input[name=start]").fill("06:48");
  for (const width of [320, 390]) {
    await page.setViewportSize({width, height: 844});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert(await editor.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
    if (process.env.AG_QA_DIR && width === 390) {
      await card.screenshot({path: path.join(process.env.AG_QA_DIR, "edit-times.png")});
    }
  }
  const [saved] = await Promise.all([page.waitForResponse(endpoint), editor.locator(".routine-save").click()]);
  assert.equal(saved.status(), 200);
  const payload = saved.request().postDataJSON();
  assert.match(payload.version, /^[a-f0-9]{64}$/);
  assert.deepEqual(payload, {date, version: payload.version, bedtime: "23:14", arrival: "00:31", start: "06:48"});
  await card.locator(".routine-status").filter({hasText: "Correction saved"}).waitFor();
  const [changed, previous] = (await saved.json()).week.rows;
  assert.match(changed.routine.bedtime.time, /^8:31 PM/);
  assert.equal(changed.routine.arrival.time, null);
  assert.equal(changed.routine.start.time, null);
  assert.equal(changed.correction.bedtime.delta, 163);
  assert.equal(changed.correction.arrival.delta, null);
  assert.equal(changed.correction.start.delta, null);
  assert.notEqual(changed.correction.version, payload.version);
  // This tab opened before the first save and cannot silently overwrite it.
  const stale = other.locator(".brief-routine");
  await stale.locator("input[name=bedtime]").fill("23:51");
  const [conflict] = await Promise.all([other.waitForResponse(endpoint), stale.locator(".routine-save").click()]);
  assert.equal(conflict.status(), 409);
  await stale.locator(".routine-status").filter({hasText: /changed/i}).waitFor();
  assert.equal(await stale.locator("input[name=bedtime]").inputValue(), "23:51");
  await other.close();
  await page.reload();
  await card.locator(".routine-corrected-bedtime").waitFor();
  assert.match(await card.locator(".routine-bedtime").innerText(), /8:31 PM/);
  assert.match(await card.locator(".routine-arrival").innerText(), /Unknown/);
  assert.match(await card.locator(".routine-start").innerText(), /Unknown/);
  assert.match(await card.locator(".routine-corrected-bedtime").innerText(), /11:14 PM/);
  assert.match(await card.locator(".routine-corrected-arrival").innerText(), /12:31 AM/);
  assert.match(await card.locator(".routine-corrected-start").innerText(), /6:48 AM/);
  assert.match(await page.locator(".passage-split").innerText(), /1 began before the corrected morning start at 6:48 AM/);
  const comparison = page.locator(".week-comparison");
  assert.match(await comparison.innerText(), /163 min/);
  assert.match(await comparison.innerText(), /No estimate to compare/);
  const current = page.locator(".week-night.current > summary");
  assert.match(await current.innerText(), /11:14 PM/);
  assert.match(await current.innerText(), /12:31 AM/);
  assert.match(await current.innerText(), /6:48 AM/);
  // Change arrival only from the weekly editor. Both views must agree.
  const selected = page.locator(".week-night.current");
  if (!await selected.evaluate(row => row.open)) await current.click();
  await selected.locator(".routine-edit > summary").click();
  assert.equal(await selected.locator("input[name=arrival]").inputValue(), "00:31");
  await selected.locator("input[name=arrival]").fill("00:41");
  await selected.locator(".routine-save").click();
  await card.locator(".routine-corrected-arrival").filter({hasText: "12:41 AM"}).waitFor();
  assert.match(await current.innerText(), /12:41 AM/);
  assert.match(await current.innerText(), /11:14 PM/);
  assert.match(await current.innerText(), /6:48 AM/);
  const prior = page.locator(".week-night").nth(1);
  const priorDate = await prior.getAttribute("data-date");
  if (!await prior.evaluate(row => row.open)) await prior.locator(":scope > summary").click();
  await prior.locator(".routine-edit > summary").click();
  await prior.locator("input[name=bedtime]").fill("00:05");
  await prior.locator("input[name=arrival]").fill("23:39");
  await page.setViewportSize({width: 320, height: 730});
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  const [priorSave] = await Promise.all([page.waitForResponse(endpoint), prior.locator(".routine-save").click()]);
  assert.equal(priorSave.status(), 200);
  assert.deepEqual(priorSave.request().postDataJSON(), {
    date: priorDate, version: previous.correction.version, bedtime: "00:05", arrival: "23:39", start: null
  });
  await prior.locator(":scope > summary").filter({hasText: /12:05 AM/}).waitFor();
  assert.match(await prior.locator(".routine-corrected-arrival").innerText(), /11:39 PM/);
  assert.match(await current.innerText(), /11:14 PM/);
  // Only the night without a saved report has a comparable arrival estimate.
  const known = page.locator(".week-night").nth(3);
  await known.locator(":scope > summary").click();
  const evidence = await known.locator(".week-arrival-reason").innerText();
  assert.match(evidence, /Front room.*Main passage.*Study/);
  assert.match(evidence, /9:14 PM.*9:16 PM/);
  await known.locator(".routine-edit > summary").click();
  await known.locator("input[name=arrival]").fill("21:27");
  await known.locator(".routine-save").click();
  await known.locator(".routine-corrected-arrival").filter({hasText: /9:27 PM.*\+11 min/}).waitFor();
  const arrivals = comparison.locator("p").filter({hasText: /Bedroom arrival/i});
  assert.match(await arrivals.innerText(), /3 corrections/);
  assert.match(await arrivals.innerText(), /11 min/);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.reload();
  await card.locator(".routine-corrected-arrival").waitFor();
  assert.match(await card.locator(".routine-corrected-arrival").innerText(), /12:41 AM/);
  assert.match(await known.locator(".week-arrival").innerText(), /9:16 PM/);
  assert.match(await known.locator(".routine-corrected-arrival").innerText(), /9:27 PM/);
  assert.equal(await page.locator("#morning-text").textContent(), original);
  const [file] = await Promise.all([page.waitForEvent("download"), page.locator("#morning-save").click()]);
  assert.equal(fs.readFileSync(await file.path(), "utf8"), original);
  await editor.locator("summary").click();
  assert.equal(await editor.locator("input[name=bedtime]").inputValue(), "23:14");
  await editor.locator(".routine-clear-arrival").click();
  await editor.locator(".routine-save").click();
  await card.locator(".routine-status").filter({hasText: "Correction saved"}).waitFor();
  assert.equal(await card.locator(".routine-corrected-arrival").count(), 0);
  assert.equal(await current.locator(".routine-corrected-arrival").count(), 0);
  assert.match(await arrivals.innerText(), /2 corrections/);
  assert.match(await arrivals.innerText(), /11 min/);
  await page.reload();
  await editor.locator("summary").click();
  assert.equal(await editor.locator("input[name=bedtime]").inputValue(), "23:14");
  assert.equal(await editor.locator("input[name=arrival]").inputValue(), "");
  assert.equal(await editor.locator("input[name=start]").inputValue(), "06:48");
  await editor.locator(".routine-clear-bedtime").click();
  await editor.locator(".routine-clear-start").click();
  await editor.locator(".routine-save").click();
  await card.locator(".routine-status").filter({hasText: "Correction removed"}).waitFor();
  await page.reload();
  await card.waitFor();
  assert.equal(await card.locator(".routine-corrected-bedtime, .routine-corrected-arrival, .routine-corrected-start").count(), 0);
  assert.match(await card.locator(".routine-bedtime").innerText(), /8:31 PM/);
  assert.match(await prior.locator(":scope > summary").innerText(), /12:05 AM/);
  assert.match(await prior.locator(".routine-corrected-arrival").innerText(), /11:39 PM/);
  assert.deepEqual(errors, []);
  await context.close();
  console.log("PASS phone corrections, arrival edits in both views, weekly differences, stale tab, original bytes and clearing");
}

async function checkNumbers(browser, base, token, date) {
  const context = await browser.newContext({viewport: {width: 390, height: 844}, locale: "en-US"});
  context.setDefaultTimeout(7000);
  const errors = [], endpoint = base + "api/nightly-numbers";
  let manager = false, available = true, posts = 0;
  context.on("page", p => p.on("pageerror", error => errors.push(error.message)));
  await context.route("**/*", async route => {
    const req = route.request(), headers = req.headers();
    const api = req.url().startsWith(base + "api/"), numbers = req.url().startsWith(endpoint);
    const write = manager && req.method() === "POST" && req.url() === endpoint &&
      headers.origin === new URL(base).origin && headers["content-type"] === "application/json";
    if (!req.url().startsWith(base) || (req.method() !== "GET" && !write) ||
        (api && (headers["x-guardian-viewer"] !== "1" || headers.authorization || headers["x-guardian-browser"]))) {
      errors.push("Unexpected viewer request");
      return route.abort();
    }
    if (write) posts++;
    if (req.url() === base + "api/state" && !available) {
      const response = await route.fetch({headers: {...headers, authorization: "Bearer " + token}});
      return route.fulfill({response, json: {...await response.json(), nightly_numbers: false}});
    }
    if (api) return route.continue({headers: {...headers, authorization: "Bearer " + token,
      ...(numbers ? {"X-Guardian-Numbers": write ? "manage" : "read"} : {})}});
    if (req.resourceType() !== "document") return route.continue();
    const response = await route.fetch();
    const body = (await response.text()).replace('<html lang="en">',
      '<html lang="en" data-tailnet-viewer' + (manager ? " data-numbers-editor" : "") + '>');
    return route.fulfill({response, body});
  });
  const p = await context.newPage(), card = p.locator(".numbers-summary"), panel = p.locator("#numbers-history");
  await p.goto(base + "#morning=" + date);
  await card.waitFor();
  const before = await p.locator("#morning-text").textContent();
  assert.match(await card.innerText(), /interrupted|Clock change/i);
  assert.match(await card.innerText(), /Recent 7/);
  assert.match(await card.innerText(), /Fixed 14/);
  assert.match(await card.locator("tbody tr").first().innerText(), /8.*6 nights.*5.*14 nights/s);
  await card.locator("summary").click();
  await panel.locator(":scope > summary").click();
  await panel.locator("form").waitFor();
  assert.equal(await panel.locator(".numbers-control").count(), 0);
  for (const width of [320, 390, 1200]) {
    await p.setViewportSize({width, height: 844});
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    for (const target of [card, panel]) assert(await target.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
  }
  await p.setViewportSize({width: 390, height: 844});
  await card.locator("summary").click();
  if (process.env.AG_QA_DIR) await card.screenshot({path: path.join(process.env.AG_QA_DIR, "numbers-gap.png")});
  const earlier = days => new Date(Date.parse(date)-days*86400000).toISOString().slice(0, 10);
  async function through(days) {
    await panel.locator("input").fill(earlier(days));
    await Promise.all([p.waitForResponse(endpoint + "/" + earlier(days)), panel.getByText("Show", {exact:true}).click()]);
    await panel.locator(".numbers-comparison").waitFor();
  }
  await through(1);
  assert.match(await panel.innerText(), /8 movement periods after midnight.*median was 8, up from 5/s);
  if (process.env.AG_QA_DIR) await panel.screenshot({path: path.join(process.env.AG_QA_DIR, "numbers-example.png")});
  await through(34);
  assert.match(await panel.innerText(), /2 of 14 nights/);
  await panel.locator(".numbers-records > summary").click();
  assert.equal(await panel.locator(".numbers-records li").count(), 2);
  available = false;
  await panel.waitFor({state:"hidden"});
  assert.equal(await panel.locator("#numbers-content").textContent(), "");
  assert.equal(await card.textContent(), "");
  assert.equal(await p.locator("#morning-text").textContent(), before);
  available = manager = true;
  await p.reload();
  await card.waitFor();
  await panel.locator(":scope > summary").click();
  await panel.locator(".numbers-control > summary").click();
  await panel.getByText("Clear and stop…").click();
  assert.match(await panel.innerText(), /Clear 36 nights/);
  await panel.getByText("Cancel").click();
  assert.equal(posts, 0);
  await panel.getByText("New reference…").click();
  await panel.getByText("Start new reference", {exact:true}).click();
  await panel.getByText(/New reference starts/).waitFor();
  assert.match(await panel.innerText(), /36 nights saved/);
  await card.waitFor({state:"hidden"});
  await panel.locator(".numbers-control > summary").click();
  await panel.getByText("Clear and stop…").click();
  await panel.getByText("Clear numbers and stop").click();
  await panel.getByText(/Nightly numbers cleared/).waitFor();
  await p.reload();
  // Wait for the dated briefing above the controls to finish laying out.
  await p.locator("#morning-copy").waitFor();
  await panel.locator(":scope > summary").click();
  await panel.getByText(/Collection is off/).waitFor();
  assert.equal(await panel.locator(".numbers-table").count(), 0);
  await panel.locator(".numbers-control > summary").click();
  await panel.getByText("Resume…").click();
  await panel.getByText("Start new reference", {exact:true}).click();
  await panel.getByText(/New reference starts/).waitFor();
  assert.match(await panel.innerText(), /No numbers saved yet/);
  assert.equal(posts, 3);
  assert.equal(await p.locator("#morning-text").textContent(), before);
  await p.locator('a[href="#timeline"]').click();
  // The fragment navigation dispatches hashchange after the link click.
  await p.locator('#timeline:not([hidden])').waitFor();
  assert.deepEqual(await panel.evaluate(el => [el.hidden, el.open]), [true, false]);
  assert.equal(await panel.locator("#numbers-content").textContent(), "");
  assert.deepEqual(errors, []);
  await context.close();
  console.log("PASS reference, interrupted night, date pages, withdrawal, mobile layout, restart, clear and resume");
}

async function check() {
  const [port, ...args] = process.argv.slice(2);
  const [ending, starting, digest, exampleStart, narrative] = args;
  const base = "http://localhost:" + port + "/";
  const token = fs.readFileSync(0, "utf8");
  if (ending === "--pairs" || process.env.AG_NUMBERS) {
    const browser = process.env.AG_GALLERY_WEBKIT ? await require("playwright").webkit.launch({headless: true})
      : await chromium.launch({channel: process.env.AG_BROWSER || "chrome", headless: true});
    try {
      if (ending === "--pairs") {
        const [, legacyDate, modernDate] = args;
        await checkCorrections(browser, base, token, modernDate, "modern");
        await checkCorrections(browser, base, token, legacyDate, "legacy");
      } else await checkNumbers(browser, base, token, narrative);
    } finally { await browser.close(); }
    return;
  }
  if (process.env.AG_GALLERY_WEBKIT) {
    const browser = await require("playwright").webkit.launch({headless: true});
    try {
      await checkReadOnly(browser, base, token, ending, digest, starting, exampleStart, narrative);
      await checkCorrections(browser, base, token, narrative);
    } finally { await browser.close(); }
    return;
  }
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
    assert(await $("#morning-briefing").isVisible());
    if (process.env.AG_YEAR) {
      await $('a[href="#timeline"]').click();
      await $("#events li").first().waitFor();
      assert.match(await $("#timeline-range").innerText(), /1 year.*15 days/);
      for (const width of [320, 390, 1200]) {
        await page.setViewportSize({width, height: 860});
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        if (process.env.AG_QA_DIR) {
          await page.screenshot({path: path.join(process.env.AG_QA_DIR, "year-" + width + ".png")});
        }
      }
      assert(await page.evaluate(() => {
        const h = latest.history;
        return h.photo_retention_days === 15 && /15 days/.test(stillsCaption()) &&
          eventDeadline("2032-02-29T18:30:00Z", h) === Date.parse("2033-03-01T00:00:00Z") &&
          eventDeadline("2032-11-07T11:15:00Z", h) === Date.parse("2033-11-07T11:15:00Z");
      }));
      const firstPage = await $("#events time").first().getAttribute("datetime");
      await $("#timeline-date").fill(exampleStart);
      await $("#timeline-range").filter({hasText: "Through " + exampleStart}).waitFor();
      await $("#events time").first().waitFor();
      const through = await $("#events time").evaluateAll(times => times.map(t => localDate(new Date(t.dateTime))));
      assert(through.length > 0 && through.every(date => date <= exampleStart));
      await $("#newer").click();
      await page.waitForFunction(() => !document.querySelector("#timeline-date").value);
      assert.equal(await $("#events time").first().getAttribute("datetime"), firstPage);
      console.log("PASS annual timeline, narrow layouts, photo caption and leap-day deadlines");
    }
    await $('a[href="#overnight"]').click();
    await $("#night-form").waitFor();
    await checkCleared(page);
    await $("#morning-save").waitFor();
    assert.equal(page.url(), base + "#overnight");
    assert.equal(await page.title(), "Overnight activity · AmbientGuardian");
    assert.equal(await $("vite-error-overlay, #webpack-dev-server-client-overlay, nextjs-portal").count(), 0);
    await $("#morning-date").selectOption(starting);
    await $("#morning-read").click();
    await $("#morning-copy").waitFor();
    assert.match(await $("#morning-text").textContent(), /2 possible trips/);
    assert.equal(await $("#morning-read").getAttribute("aria-expanded"), "true");
    const saved = await $("#morning-text").textContent();
    await $("#morning-close").click();
    await checkCleared(page);
    // Earlier exports have the same tables but no passage analysis.
    const oldCopy = saved.replace(/Passage review \|[\s\S]*?(?=Rooms with records)/, "");
    await page.route(base + "api/mornings/" + starting + ".txt",
      route => route.fulfill({contentType: "text/plain", body: oldCopy}), {times: 1});
    await $("#morning-read").click();
    await $("#morning-briefing").waitFor();
    assert.match(await $("#morning-briefing").innerText(), /no passage review/i);
    assert.equal(await $(".brief-pair").count(), 0);
    assert.equal(await $(".brief-room").count(), 3);
    assert.equal(await $("#morning-text").textContent(), oldCopy);
    await $("#morning-close").click();
    // Unrecognized snapshot text stays readable and is never interpreted as markup.
    const legacy = "AmbientGuardian | Overnight activity\nEarlier format\n<b>Study</b>\n";
    await page.route(base + "api/mornings/" + starting + ".txt",
      route => route.fulfill({contentType: "text/plain", body: legacy}), {times: 1});
    await $("#morning-read").click();
    await $("#morning-text").waitFor();
    assert.equal(await $("#morning-text").textContent(), legacy);
    assert.equal(await $("#morning-text b").count(), 0);
    assert.equal(await $(".brief-pair").count(), 0);
    await $("#morning-date").selectOption(ending);
    await checkCleared(page);
    await $("#morning-read").click();
    await $("#morning-copy").waitFor();
    assert.equal(crypto.createHash("sha256").update(await $("#morning-text").textContent()).digest("hex"), digest);
    await $("#morning-read").click();
    await checkDownload(page, ending, digest);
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
    await checkCleared(page);
    await $('a[href="#overview"]').click();
    await $("#check-panel summary").waitFor();
    assert.equal(await $("#passage").textContent(), "");
    await $("#check-panel summary").click();
    await $("#checks > div").first().waitFor();
    assert.deepEqual(await $(".sample-gap").allTextContents(), Array(2).fill("4 checks without a usable reply."));
    assert.match(await $(".sample-return").innerText(), /Gap ended after 3 missed checks/);
    assert.match(await $("#checks").innerText(), /Gaps ended 1/);
    assert.match(await $("#checks").innerText(), /3 checks without either result/);
    const losses = $("#checks .check-losses").first();
    assert.equal(await losses.locator("strong").textContent(), "4 checks without either result");
    assert.deepEqual(await losses.locator("li span").allTextContents(),
      ["Too old on arrival", "Previous check still running", "Frame did not advance"]);
    assert.deepEqual(await losses.locator("li b").allTextContents(), ["2", "1", "1"]);
    assert.match(await $("#checks").innerText(), /person detection on 1 check\. Motion and light replies still arrived/);
    assert.equal(await $("#location").innerText(), "Current location unknown");
    for (const width of [320, 390, 1200]) {
      await page.setViewportSize({width, height: 925});
      await page.evaluate(() => scrollTo(0, 0));
      assert(await page.evaluate(() => document.documentElement.scrollWidth === innerWidth));
      if (process.env.AG_QA_DIR) {
        await page.screenshot({path: path.join(process.env.AG_QA_DIR, "gap-" + width + ".png")});
        await $("#check-panel").screenshot({path: path.join(process.env.AG_QA_DIR, "losses-" + width + ".png")});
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
    for (const id of ["camera-summary", "camera-time", "camera-rooms"]) {
      assert.equal(await $("#" + id).textContent(), "");
    }
    assert.equal(await $("#checks").innerText(), "");
    await checkCleared(page);
    for (const id of ["morning-status", "morning-feedback", "passage", "night-rooms", "night-counts"]) {
      assert.equal(await $("#" + id).innerText(), "");
    }
    assert.deepEqual(errors, []);
    console.log("PASS paired briefing, legacy text, passage pairs, saved bytes, filters, groups, paging, layout, lock and console");
    await checkReadOnly(browser, base, token, ending, digest, starting, exampleStart, narrative);
    await checkCorrections(browser, base, token, narrative);
  } finally {
    await browser.close();
  }
}

check().catch(error => { console.error(error.stack); process.exitCode = 1; });
