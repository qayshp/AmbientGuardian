// Optional component test for the offline simulator. No browser or network required.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");

const page = fs.readFileSync(path.join(__dirname, "../../experiments/update-preview.html"), "utf8");
const { window } = new JSDOM(page, { runScripts: "outside-only" });
const { document } = window;
const get = id => document.getElementById(id);
const read = id => get(id).textContent;
const press = id => {
  assert.equal(get(id).hidden, false, id + " must be visible");
  get(id).click();
};
const start = name => {
  get("example").value = name;
  get("example").dispatchEvent(new window.Event("change"));
};

assert.equal(document.querySelectorAll("[src],[href],[action],iframe,form").length, 0);
assert.ok(document.querySelector('meta[http-equiv="Content-Security-Policy"]').content.includes("default-src 'none'"));
assert.doesNotMatch(page, /\b(?:fetch|XMLHttpRequest|WebSocket|sendBeacon|localStorage|sessionStorage|indexedDB|cookie)\b/);
assert.equal(document.scripts.length, 1);
// Only simulate the modal's open flag. Real keyboard, focus and layout need a browser.
window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
window.HTMLDialogElement.prototype.close = function () { this.open = false; };
window.eval(document.scripts[0].textContent);

const outcomes = {
  rollback: ["1.7.2", "1.7.2", "1.8.0", "Paused for review"],
  approval: ["1.7.2", "1.7.2", "1.8.0", "Waiting for approval"],
  paused: ["1.7.2", "1.7.2", "1.8.0", "Paused by owner"],
  updating: ["1.8.0", "1.7.2", "1.8.0", "Checking recovery"],
  current: ["1.8.0", "1.8.0", "None", "No update pending"],
  delay: ["1.7.2", "1.7.2", "1.8.0", "Waiting for a safe time"],
  gap: ["1.7.2", "1.7.2", "1.8.0", "Waiting for coverage"],
  offline: ["1.7.2", "1.7.2", "Unknown", "Waiting for internet"],
  stopped: ["None", "1.7.2", "1.8.0", "Blocked by Stop"],
  failed: ["None", "1.7.2", "1.8.0", "Manual recovery needed"],
};
function check(name) {
  const [running, healthy, offered, policy] = outcomes[name];
  assert.deepEqual(["running", "healthy", "offered", "window"].map(read),
    [running, healthy, offered, policy + " · 10 AM – 2 PM"]);
  assert.equal(get("sheet").open, false);
}
function step(button, expected) {
  press("review");
  assert.equal(get("sheet").open, true);
  press(button);
  check(expected);
}

check("rollback");
assert.equal(get("example").options.length, Object.keys(outcomes).length);
for (const name of Object.keys(outcomes)) {
  start(name);
  check(name);
  press("review");
  if (["current", "stopped", "failed"].includes(name)) {
    assert.ok(get("next").hidden && get("alternate").hidden, "no action for " + name);
    assert.equal(get("next").onclick, null);
    assert.equal(get("alternate").onclick, null);
  }
  press("close");
  check(name);
}
start("rollback");
assert.match(read("status"), /All 3 sources are reporting/);
assert.match(read("status"), /rolled back/);
step("next", "approval");
step("alternate", "paused");
step("next", "approval");
step("next", "updating");
step("alternate", "rollback");
step("next", "approval");
step("next", "updating");
step("next", "current");
assert.match(read("log"), /passed its checks/);
press("reset");
check("rollback");
assert.doesNotMatch(read("log"), /passed its checks/);
start("gap");
assert.match(read("status"), /Coverage is incomplete/);
step("next", "approval");
for (const startState of ["offline", "delay"]) {
  start(startState);
  step("next", "approval");
}
start("delay");
step("alternate", "paused");
for (let i = 0; i < 7; ++i) {
  step("next", "approval");
  step("alternate", "paused");
}
assert.equal(get("log").children.length, 12);
window.close();
console.log("PASS — 10 invented examples, approval, pause, retry, rollback, Stop and reset");
