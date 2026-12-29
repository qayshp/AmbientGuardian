// Run via timeline.py. The browser gets a fresh session and one loopback origin.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium, webkit } = require("playwright");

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
  assert.equal(new Set(dates).size, 202);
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
  await timeline.getByRole("button", {name: "View still", exact: true}).click();
  await timeline.waitForFunction(() => document.querySelector("#preview-image").naturalWidth > 0);
  assert.match(await timeline.locator("#preview-caption").innerText(), /Study · Moved camera/);
  await timeline.locator("#close-preview").click();
  await room.selectOption({label: "Elsewhere"});
  await waitRows(1);
  assert.equal(await rows.getByText("Elsewhere · Other camera", {exact: true}).count(), 1);
  assert.deepEqual(errors, []);
}

async function run() {
  const port = Number(process.argv[2]);
  assert(Number.isInteger(port) && port > 0 && port <= 65535);
  const key = fs.readFileSync(0, "utf8");
  const browser = process.env.AG_GALLERY_WEBKIT === "1"
    ? await webkit.launch()
    : await chromium.launch({channel: process.env.AG_BROWSER || "chrome"});
  try {
    const context = await browser.newContext({viewport: {width: 390, height: 844}, serviceWorkers: "block"});
    await check(context, "http://localhost:" + port, key);
  } finally {
    await browser.close();
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
