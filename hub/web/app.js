"use strict";

const el = id => document.getElementById(id);
const dateFormat = new Intl.DateTimeFormat(undefined, {
  year: "numeric", month: "short", day: "numeric", hour: "numeric",
  minute: "2-digit", second: "2-digit", timeZoneName: "short"
});
const dayFormat = new Intl.DateTimeFormat(undefined, {weekday: "long", month: "long", day: "numeric", year: "numeric"});
const timeFormat = new Intl.DateTimeFormat(undefined, {hour: "numeric", minute: "2-digit", second: "2-digit", timeZoneName: "short"});
const text = (id, value) => {
  const node = el(id);
  if (node.textContent !== value) node.textContent = value;
};
const label = {positive: "Person detected", negative: "No person detected", unknown: "Unknown", disabled: "Excluded"};
let key = "", latest = null, received = null, disconnected = false, timer;
let session = 0, editorVersion = null, displayedRows = "";
const eventNames = {
  person_detected: "Person detected", view_brighter: "Room brightened", view_darker: "Room dimmed",
  motion_in_view: "Movement in view", doorway_motion: "Doorway movement"
};
const directions = {left_to_right: "left to right", right_to_left: "right to left",
  top_to_bottom: "top to bottom", bottom_to_top: "bottom to top"};
let eventSignature = "", roomSignature = "", openEvent = null, previewUrl = null, previewVersion = 0;

function clock() { return {mono: performance.now(), wall: Date.now()}; }
function secondsSince(point) {
  return Math.max(0, performance.now() - point.mono, Date.now() - point.wall) / 1000;
}
function ago(seconds) {
  const n = Math.max(0, Math.floor(seconds));
  if (!n) return "Just now";
  if (n < 60) return n + (n === 1 ? " second ago" : " seconds ago");
  if (n < 3600) return Math.floor(n / 60) + " min ago";
  return Math.floor(n / 3600) + " h ago";
}
function show(section) {
  if (section !== "timeline") closePreview();
  for (const id of ["pair", "overview", "timeline", "settings"]) el(id).hidden = id !== section;
  el("lock").hidden = section === "pair";
  el("views").hidden = section !== "timeline" && section !== "overview";
  for (const link of el("views").querySelectorAll("a")) {
    if (link.hash === "#" + section) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  document.title = (section === "timeline" ? "Event timeline" : section === "settings" ? "Device settings" : "Room overview") + " · AmbientGuardian";
  window.scrollTo(0, 0);
}
function showRoute() {
  show(location.hash === "#timeline" ? "timeline" : "overview");
  render();
}
window.addEventListener("hashchange", () => { if (latest) showRoute(); });
function reset() {
  ++session;
  clearTimeout(timer);
  key = ""; latest = null; received = null; editorVersion = null; displayedRows = "";
  eventSignature = ""; roomSignature = ""; el("events").replaceChildren(); text("activity-empty", "");
  el("timeline-room").replaceChildren(new Option("All rooms", "")); el("timeline-type").value = "";
  el("key").value = "";
  el("key-file").value = "";
  for (const id of ["location","last-room","last-time","elapsed","explanation","sources","mode","editor","notice","pair-message"]) text(id, "");
  el("last-time").removeAttribute("datetime");
  show("pair");
}
function element(tag, value, className) {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}
function closePreview() {
  ++previewVersion; openEvent = null;
  el("event-preview").hidden = true;
  el("preview-image").hidden = true; el("preview-image").removeAttribute("src"); el("preview-image").alt = "";
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = null; text("preview-message", ""); text("preview-caption", "");
}
function eventName(event) {
  const name = eventNames[event.type] || "Room activity";
  return directions[event.direction] ? name + " · " + directions[event.direction] : name;
}
async function viewStill(event) {
  closePreview();
  const version = previewVersion;
  openEvent = event.id;
  text("preview-caption", [eventName(event), event.room, event.label, dateFormat.format(new Date(event.at))].join(" · "));
  el("event-preview").hidden = false;
  el("close-preview").focus();
  text("preview-message", "Loading still…");
  try {
    const blob = await request("/api/events/" + encodeURIComponent(event.id) + "/image", "GET", undefined, true);
    if (version !== previewVersion) return;
    if (blob.type !== "image/jpeg") throw new Error();
    previewUrl = URL.createObjectURL(blob);
    el("preview-image").src = previewUrl;
    el("preview-image").alt = "Event still from " + event.label + " in " + event.room;
    el("preview-image").hidden = false; text("preview-message", "");
  } catch {
    if (version === previewVersion) text("preview-message", "Still unavailable.");
  }
}
el("close-preview").addEventListener("click", () => {
  const id = openEvent;
  closePreview();
  [...el("events").querySelectorAll("button")].find(button => button.dataset.id === id)?.focus();
});
function renderEvents(lost) {
  const available = Array.isArray(latest.events);
  const all = available && !lost ? latest.events : [];
  const roomSelect = el("timeline-room");
  const rooms = [...new Set([...latest.sources.map(s => s.room), ...all.map(e => e.room)])].sort((a,b) => a.localeCompare(b));
  const roomKey = JSON.stringify(rooms);
  if (roomSignature !== roomKey) {
    const previous = roomSelect.value;
    roomSelect.replaceChildren(new Option("All rooms", ""), ...rooms.map(room => new Option(room, room)));
    if (rooms.includes(previous)) roomSelect.value = previous;
    roomSignature = roomKey;
  }
  const type = el("timeline-type").value;
  const events = all.filter(e => (!roomSelect.value || e.room === roomSelect.value) && (!type || e.type === type));
  if (openEvent && !events.some(e => e.id === openEvent && e.has_image)) closePreview();
  let message = "";
  if (lost) message = "Waiting for the dashboard connection.";
  else if (!available) message = "This hub has no event timeline available.";
  else if (!all.length) {
    const enabled = latest.sources.filter(s => s.enabled);
    message = "No events recorded in the last 15 minutes.";
    if (!enabled.length) message += " No devices are included.";
    else if (enabled.every(s => s.age_s === null || s.age_s + secondsSince(received) >= 2)) {
      message += " Waiting for fresh camera observations.";
    }
  }
  else if (!events.length) message = "No events match these filters.";
  text("activity-empty", message);
  const signature = JSON.stringify(events);
  if (signature === eventSignature) return;
  eventSignature = signature;
  const groups = document.createDocumentFragment();
  let previousDay, list;
  const focusedId = document.activeElement?.dataset.id;
  for (const event of events) {
    const at = new Date(event.at), day = dayFormat.format(at);
    if (day !== previousDay) {
      list = document.createElement("ol");
      list.setAttribute("aria-label", day);
      groups.append(element("h2", day), list);
      previousDay = day;
    }
    const row = document.createElement("li"), details = document.createElement("div");
    const when = element("time", timeFormat.format(at), "event-time");
    when.dateTime = event.at;
    details.append(element("strong", eventName(event)), element("span", event.room + " · " + event.label, "sub"));
    row.append(when, details);
    if (event.has_image) {
      const button = element("button", "View still");
      button.dataset.id = event.id;
      button.addEventListener("click", () => viewStill(event));
      row.append(button);
    }
    list.append(row);
  }
  el("events").replaceChildren(groups);
  if (focusedId) [...el("events").querySelectorAll("button")].find(b => b.dataset.id === focusedId)?.focus({preventScroll:true});
}
for (const id of ["timeline-room", "timeline-type"]) el(id).addEventListener("change", render);
function render() {
  if (!latest) return;
  const elapsed = secondsSince(received);
  const lost = disconnected || elapsed >= 2;
  if (!el("timeline").hidden) { renderEvents(lost); return; }
  if (el("overview").hidden) return;
  const seen = latest.last_seen;
  text("last-room", seen ? seen.room : "No sighting yet");
  text("last-time", seen ? dateFormat.format(new Date(seen.at)) : "");
  if (seen) el("last-time").dateTime = seen.at;
  else el("last-time").removeAttribute("datetime");
  text("elapsed", seen ? ago(seen.age_s + elapsed) : "Since this hub session started");
  const rows = [];
  let freshRoom = false;
  for (const source of latest.sources) {
    let status = source.status, detail = source.reason;
    const expired = source.age_s === null || source.age_s + elapsed >= 2;
    if (source.enabled && lost) {
      status = "unknown"; detail = "Waiting for the hub";
    } else if (["positive", "negative"].includes(status) && expired) {
      status = "unknown"; detail = "Waiting for fresh evidence";
    }
    if (status === "positive" && source.room === latest.current.room) freshRoom = true;
    let scene = "Waiting for a fresh reading";
    if (!source.enabled) scene = "Excluded";
    else if (!lost && !expired && source.scene_supported === true) scene = "Reporting";
    else if (!lost && !expired && source.scene_supported === false) scene = "Unsupported by source";
    rows.push([source.room, source.label, status, status === "unknown" ? detail : "", scene]);
  }
  const rowKey = JSON.stringify(rows);
  if (displayedRows !== rowKey) {
    displayedRows = rowKey;
    el("sources").replaceChildren(...rows.map(([name, device, status, detail, scene]) => {
      const tr = document.createElement("tr"), room = document.createElement("td"), evidence = document.createElement("td");
      room.append(element("strong", name), element("span", device, "sub"));
      evidence.append(element("span", label[status], "status " + status));
      if (detail) evidence.append(element("span", detail, "sub"));
      tr.append(room, evidence, element("td", scene));
      return tr;
    }));
  }
  const known = !lost && latest.current.room && freshRoom;
  text("location", known ? latest.current.room : "Current location unknown");
  text("explanation", lost ? "Dashboard connection interrupted." :
    latest.current.room && !known ? "Waiting for fresh evidence." : latest.current.reason);
  text("mode", latest.demo ? "Public fixture demo" : "Paired devices");
}
async function request(path, method = "GET", body, image = false) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 2200);
  try {
    const headers = {Authorization: "Bearer " + key};
    if (body) headers["Content-Type"] = "application/json";
    const response = await fetch(path, {
      method, headers, cache: "no-store", credentials: "omit", redirect: "error",
      body: body ? JSON.stringify(body) : undefined, signal: controller.signal
    });
    if (!response.ok) {
      const error = new Error("Request failed");
      error.status = response.status;
      throw error;
    }
    return image ? await response.blob() : await response.json();
  } finally { clearTimeout(timeout); }
}
async function poll(id) {
  if (id !== session || !key) return;
  const started = clock();
  try {
    const data = await request("/api/state");
    if (id !== session) return;
    const first = !latest;
    latest = data; received = started; disconnected = false;
    if (first) { showRoute(); el("key").value = ""; text("pair-message", ""); }
    render();
  } catch (error) {
    if (id !== session) return;
    if (error.status === 401 || error.status === 403 || !latest) {
      reset();
      text("pair-message", error.status === 401 || error.status === 403
        ? "Check the dashboard key and try again." : "Could not reach the hub. Check the connection and try again.");
      return;
    }
    disconnected = true; render();
  }
  if (id === session) timer = setTimeout(() => poll(id), 450);
}
el("unlock-form").addEventListener("submit", event => {
  event.preventDefault();
  key = el("key").value.trim();
  if (!key) return;
  text("pair-message", "Connecting…");
  poll(++session);
});
el("open-key").addEventListener("click", () => el("key-file").click());
el("key-file").addEventListener("change", async () => {
  const file = el("key-file").files[0];
  if (!file) return;
  el("key-file").value = "";
  const id = session;
  try {
    if (file.size > 1024) throw new Error();
    const value = (await file.text()).trim();
    if (id !== session) return;
    if (!/^[A-Za-z0-9._~+/=-]{32,256}$/.test(value)) throw new Error();
    el("key").value = value;
    el("unlock-form").requestSubmit();
  } catch {
    if (id === session) text("pair-message", "Choose the dashboard pairing file created by GuardianHub.");
  }
});
el("lock").addEventListener("click", () => { reset(); el("key").focus(); });
window.addEventListener("pagehide", reset);
document.addEventListener("visibilitychange", () => { if (document.hidden) closePreview(); else render(); });
window.addEventListener("offline", () => { disconnected = true; render(); });
setInterval(render, 250);

function field(group, name, caption, value, type = "text") {
  const wrap = element("label", type === "checkbox" ? "" : caption);
  const input = document.createElement("input");
  input.type = type; input.name = name;
  if (type === "checkbox") {
    input.checked = value; wrap.className = "enable"; wrap.append(input, caption);
  } else {
    input.required = true; input.maxLength = 64; input.value = value; wrap.append(input);
  }
  group.append(wrap);
}
function edit() {
  editorVersion = latest.settings_version;
  el("editor").replaceChildren();
  for (const source of latest.sources) {
    const group = document.createElement("fieldset"), fields = element("div", "", "fields");
    group.dataset.id = source.id;
    group.append(element("legend", source.label), fields);
    field(fields, "label", "Device name", source.label);
    field(fields, "room", "Room name", source.room);
    field(group, "enabled", "Include in pilot", source.enabled, "checkbox");
    if ("event_images" in source) field(group, "event_images", "Keep event stills in memory for up to 15 minutes", source.event_images, "checkbox");
    el("editor").append(group);
  }
  text("notice", ""); show("settings");
}
el("settings-open").addEventListener("click", edit);
el("cancel").addEventListener("click", () => { text("notice", ""); show("overview"); render(); });
el("settings-form").addEventListener("submit", async event => {
  event.preventDefault();
  const id = session;
  const sources = [...el("editor").children].map(group => ({
    id: group.dataset.id, label: group.elements.label.value.trim(),
    room: group.elements.room.value.trim(), enabled: group.elements.enabled.checked,
    ...(group.elements.event_images ? {event_images: group.elements.event_images.checked} : {})
  }));
  const button = event.submitter || el("settings-form").querySelector("button");
  button.disabled = true;
  try {
    const started = clock();
    const data = await request("/api/settings", "POST", {sources, version: editorVersion});
    if (id !== session) return;
    clearTimeout(timer); ++session;
    latest = data; received = started; disconnected = false;
    show("overview"); render(); text("notice", "Device settings saved."); poll(session);
  } catch (error) {
    if (id !== session) return;
    text("notice", error.status === 409 ? "Settings changed in another browser. Go back and reopen Device settings to review them." :
      error.status === 400 ? "Check each device and room name, then try again." : "Could not confirm the save. Check the connection and reopen settings.");
  } finally { button.disabled = false; }
});
