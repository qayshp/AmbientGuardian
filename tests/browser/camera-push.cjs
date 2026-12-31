// No live worker or push service. Run with node or through morning.py.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

async function checkPush() {
  const origin = "https://hub.example.invalid";
  const handlers = {}, visible = [], opened = [];
  let installs = 0;
  const self = {
    location: {origin},
    skipWaiting: async () => { installs++; },
    addEventListener: (name, action) => { handlers[name] = action; },
    registration: {showNotification: async (title, {body, data}) => visible.push({title, body, data})},
    clients: {openWindow: async url => opened.push(url)}
  };
  vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, "../../hub/web/push-worker.js"), "utf8"), {self});
  const fire = (name, data) => {
    let pending;
    handlers[name]({...data, waitUntil: action => { pending = action; }});
    return pending;
  };
  await fire("install", {});
  assert.equal(installs, 1);
  const title = "AmbientGuardian", overview = origin + "/#overview";
  const send = (body, navigate = overview, declarative = false) => {
    const notification = {body, title, navigate};
    return fire("push", {notification: declarative ? notification : undefined,
      data: {json: () => ({web_push: 8030, notification})}});
  };
  const click = data => fire("notificationclick", {notification: {data, close() {}}});
  const outage = " hasn't sent an update for 10 minutes. Tap to check.";
  const restored = " is sending updates again. Tap to check.";
  const report = origin + "/#morning=2031-08-10";
  for (const [body, url] of [
    ["Your morning report is ready. Tap to read it.", report],
    ["The Study camera" + outage, overview], ["The Study camera" + restored, overview],
    ["A camera" + outage, overview], ["A camera" + restored, overview]
  ]) {
    await send(body, url, true); // A browser-handled notice must never be duplicated.
    assert.equal(visible.length, 0);
    await send(body, url);
    assert.deepEqual(visible.pop(), {title, body, data: url});
    await click(url);
    assert.equal(opened.pop(), url);
  }
  for (const url of [overview + "&debug=1", origin + "/#settings", report + "/extra",
    "https://other.example.invalid/#overview", origin + "/#morning=2031-02-30"]) {
    await send("A camera" + outage, url);
    await click(url);
  }
  for (const room of ["", "Study\n", "Study\u202e", "https://other.invalid", "a".repeat(65)]) {
    await send("The " + room + " camera" + restored);
  }
  await send("Arbitrary body");
  assert.deepEqual(visible, []);
  assert.deepEqual(opened, []);
  console.log("PASS dated reminder, camera fallback and declarative handling, tap allowlist and malformed input");
}

module.exports = checkPush;
if (require.main === module) checkPush().catch(error => { console.error(error); process.exitCode = 1; });
