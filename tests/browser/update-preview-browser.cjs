// Optional real-browser check for the standalone example. No server or live profile.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {chromium, webkit} = require("playwright");

const html = fs.readFileSync(path.join(__dirname, "../../experiments/update-preview.html"), "utf8");
const url = "https://preview.invalid/";
const layouts = [[320, 640], [390, 844], [1280, 800]];
const blocked = new Set(["current", "stopped", "failed"]);

async function focus(page, key, id) {
  await page.keyboard.press(key);
  await page.waitForFunction(id => document.activeElement.id === id, id);
  assert(await page.locator("#" + id).evaluate(e =>
    e.matches(":focus-visible") && parseFloat(getComputedStyle(e).outlineWidth) >= 2), id);
}

async function keyboard(page) {
  await focus(page, "Tab", "example");
  await page.keyboard.press("ArrowDown");
  assert.equal(await page.inputValue("#example"), "approval");
  await focus(page, "Tab", "reset");
  await focus(page, "Tab", "review");
  await focus(page, "Enter", "close");
  await focus(page, "Shift+Tab", "next");
  await focus(page, "Tab", "close");
  await focus(page, "Tab", "alternate");
  await focus(page, "Escape", "review");
  await focus(page, "Enter", "close");
  await focus(page, "Tab", "alternate");
  await focus(page, "Enter", "review");
  assert.match(await page.textContent("#window"), /Paused by owner/);
  await focus(page, "Shift+Tab", "reset");
  await page.keyboard.press("Enter");
  assert.match(await page.textContent("#window"), /Waiting for approval/);
  await focus(page, "Tab", "review");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await page.locator("#activity[open] summary:focus-visible").waitFor();
}

async function fit(page, state) {
  const failures = await page.evaluate(() => {
    const errors = [];
    const root = document.documentElement;
    if (root.scrollWidth > innerWidth) errors.push("page scrolls horizontally");
    for (const el of document.querySelectorAll("header,main,h1,h2,.notice,.row,dt,dd,dl,button,select,summary,dialog,p,li")) {
      const rect = el.getBoundingClientRect();
      if (!rect.width) continue;
      if (rect.left < -1 || rect.right > innerWidth + 1 || el.scrollWidth > el.clientWidth + 1)
        errors.push(el.id || el.tagName);
      if (el.tagName === "BUTTON" && el.scrollHeight > el.clientHeight + 1) errors.push("short button");
    }
    const select = document.querySelector("select");
    const style = getComputedStyle(select);
    const ctx = document.createElement("canvas").getContext("2d");
    ctx.font = style.fontSize + " " + style.fontFamily;
    const width = ctx.measureText(select.selectedOptions[0].text).width;
    if (width + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) > select.clientWidth + 1)
      errors.push("clipped example");
    return errors;
  });
  assert.deepEqual(failures, [], state);
}

async function exercise(browser, width, height, large) {
  const context = await browser.newContext({viewport:{width,height}, locale:"en-US", offline:true,
                                            serviceWorkers:"block"});
  const attempted = [], errors = [];
  await context.route("**/*", route => {
    const request = route.request();
    attempted.push(request.url());
    if (attempted.length === 1 && request.url() === url && request.resourceType() === "document")
      return route.fulfill({contentType:"text/html; charset=utf-8", body:html});
    return route.abort();
  });
  try {
    const page = await context.newPage();
    page.on("pageerror", e => errors.push(e.message));
    page.on("websocket", () => errors.push("socket"));
    page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
    page.setDefaultTimeout(4000);
    await page.goto(url);
    // Isolate text growth, leaving the viewport unchanged.
    if (large) await page.evaluate(() => {
      const root = document.documentElement;
      root.style.fontSize = 2 * parseFloat(getComputedStyle(root).fontSize) + "px";
    });
    await keyboard(page);
    const names = await page.locator("#example option").evaluateAll(opts => opts.map(o => o.value));
    assert.equal(names.length, 10);
    for (const name of names) {
      const state = [width, large ? "double" : "normal", name].join(" ");
      await page.selectOption("#example", name);
      await page.locator("#reset").click();
      await page.locator("summary").click();
      await page.locator("#activity[open]").waitFor();
      await fit(page, state);
      await page.locator("#review").focus();
      await focus(page, "Enter", "close");
      await fit(page, state + " dialog");
      const buttons = page.locator("#sheet button:visible");
      assert.equal(await buttons.count() === 1, blocked.has(name), state);
      const last = await buttons.last().getAttribute("id");
      await focus(page, "Shift+Tab", last);
      await focus(page, "Tab", "close");
      await focus(page, "Escape", "review");
    }
    assert.deepEqual(attempted, [url]);
    assert.deepEqual(errors, []);
    assert.deepEqual(await context.storageState({indexedDB:true}), {cookies:[], origins:[]});
    assert.equal(await page.evaluate(async () => sessionStorage.length + (await caches.keys()).length), 0);
  } finally {
    await context.close();
  }
}

async function main() {
  for (const engine of [chromium, webkit]) {
    const browser = await engine.launch(engine === chromium ? {channel:process.env.AG_BROWSER || "chrome"} : {});
    try {
      for (const [w, h] of layouts) {
        for (const large of [false, true]) await exercise(browser, w, h, large);
        console.log("PASS", engine.name(), w, "10 examples, keyboard, normal and double text, offline");
      }
    } finally {
      await browser.close();
    }
  }
}
main().catch(error => {console.error(error); process.exitCode = 1;});
