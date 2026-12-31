"use strict";

const el = id => document.getElementById(id);
// The gateway authenticates each request. Each editing capability needs a separate grant.
const tailnetViewer = document.documentElement.hasAttribute("data-tailnet-viewer");
const editRoutine = !tailnetViewer || document.documentElement.hasAttribute("data-routine-editor");
const editOutings = !tailnetViewer || document.documentElement.hasAttribute("data-outing-editor");
const editNumbers = !tailnetViewer || document.documentElement.hasAttribute("data-numbers-editor");
const numbersView = typeof movementHistory === "function" ? movementHistory(el, element, request, editNumbers) : null;
el("viewer-mode").hidden = !tailnetViewer;
if (tailnetViewer && editRoutine) el("viewer-mode").textContent = "Edit times";
if (tailnetViewer && editOutings) el("viewer-mode").textContent = editRoutine ? "Edit times & outings" : "Edit outings";
if (tailnetViewer && editNumbers) el("viewer-mode").textContent = editRoutine || editOutings ? "Editing enabled" : "Manage numbers";
el("settings-open").hidden = tailnetViewer;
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
let latest = null, received = null, disconnected = false, timer;
let session = 0, editorVersion = null, displayedRows = "";
let auth = {}, authBusy = false, passkeyPrompt;
const bindingKey = "ag-browser-binding-v1";
const pendingLockKey = "ag-pending-lock-v1";
const newBinding = () => Array.from(crypto.getRandomValues(new Uint8Array(32)), byte => byte.toString(16).padStart(2, "0")).join("");
let binding, bindingSaved = false;
if (!tailnetViewer) {
  binding = newBinding();
  try {
    if (!/^[0-9a-f]{64}$/.test(localStorage.getItem(bindingKey))) localStorage.setItem(bindingKey, binding);
    binding = localStorage.getItem(bindingKey); bindingSaved = true;
  } catch { /* One-page pairing remains available when browser storage is disabled. */ }
}
const eventNames = {
  person_detected: "Person detected", view_brighter: "Room brightened", view_darker: "Room dimmed",
  motion_in_view: "Movement in view", doorway_motion: "Doorway movement"
};
const directions = {left_to_right: "left to right", right_to_left: "right to left",
  top_to_bottom: "top to bottom", bottom_to_top: "bottom to top"};
let roomSignature = "", openEvent = null, previewUrl = null, previewVersion = 0;
let archiveEpoch = 0, page = null, archiveRooms = [], pageError = null, loadingPage = false, extended = false;
let liveSignature = "", pageAnchor = null;
let renderedRows = [], renderedPage = null, renderedPolicy = "", nextExpiry = Infinity;

function clearPage() {
  ++archiveEpoch;
  page = null; pageError = null; loadingPage = false; extended = false; pageAnchor = null;
  renderedRows = []; renderedPage = null; renderedPolicy = ""; nextExpiry = Infinity;
  closePreview(); el("events").replaceChildren();
}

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
  numbersView?.hide();
  closeMorning();
  el("overnight").classList.remove("dated");
  text("night-title", "Overnight activity");
  if (linkedMorning) {
    linkedMorning = null;
    el("night-form").hidden = false;
    el("morning-date").replaceChildren();
  }
  clearNight();
  for (const id of ["pair", "viewer-status", "overview", "timeline", "overnight", "settings"]) el(id).hidden = id !== section;
  el("lock").hidden = tailnetViewer || section === "pair";
  el("views").hidden = section === "pair" || section === "viewer-status" || section === "settings";
  el("camera-status").hidden = el("views").hidden || !latest;
  el("camera-context").hidden = section !== "overnight";
  for (const link of el("views").querySelectorAll("a")) {
    if (link.hash === "#" + section) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  document.title = (section === "overnight" ? "Overnight activity" : section === "timeline" ? "Event timeline" :
    section === "settings" ? "Device settings" : "Room overview") + " · AmbientGuardian";
  window.scrollTo(0, 0);
}
function showRoute() {
  clearPage();
  if (!tailnetViewer && location.hash === "#settings") { edit(); return; }
  if (location.hash.startsWith("#morning")) {
    show("overnight");
    // A saved date is the hub's ending morning. Don't infer a live window
    // from the phone's time zone or substitute the newest available file.
    const date = /^#morning=(\d{4}-\d{2}-\d{2})(?:&trips)?$/.exec(location.hash)?.[1];
    const valid = date && !date.startsWith("0000") && Number.isFinite(Date.parse(date)) &&
      new Date(date).toISOString().slice(0, 10) === date;
    linkedMorning = {date: valid ? date : "", opened: false, trips: location.hash.endsWith("&trips")};
    el("overnight").classList.add("dated");
    text("night-title", "Morning briefing");
    document.title = "Morning briefing · AmbientGuardian";
    el("night-form").hidden = true;
  } else if (location.hash === "#overnight") {
    show("overnight");
    loadNight();
  } else show(location.hash === "#timeline" ? "timeline" : "overview");
  render();
}
window.addEventListener("hashchange", () => { if (latest) showRoute(); });
function reset() {
  ++session;
  clearTimeout(timer);
  if (passkeyPrompt) passkeyPrompt.abort();
  latest = null; received = null; editorVersion = null; displayedRows = ""; liveSignature = "";
  clearPage(); archiveRooms = [];
  roomSignature = ""; text("activity-empty", ""); text("timeline-message", "");
  text("history-issue", ""); el("history-issue").hidden = true; text("timeline-range", "");
  el("timeline-room").replaceChildren(new Option("All rooms", "")); el("timeline-type").value = "";
  el("individual-sightings").checked = false;
  el("period-gap").value = "";
  syncPeriodControls();
  el("timeline-date").value = "";
  el("night-form").reset();
  el("morning").hidden = true;
  el("morning-date").replaceChildren();
  el("morning-save").disabled = false;
  text("morning-status", ""); text("morning-feedback", "");
  el("night-group").value = "room";
  el("check-panel").open = false;
  el("camera-status").open = false;
  el("camera-status").hidden = true;
  el("camera-rooms").replaceChildren();
  text("camera-summary", ""); text("camera-time", "");
  cameraRows = "";
  el("check-panel").hidden = true;
  el("checks").replaceChildren();
  text("check-status", "");
  el("key").value = "";
  el("key-file").value = "";
  for (const id of ["location","last-room","last-time","elapsed","explanation","sources","mode","editor","room-editor","merge-summary","notice","pair-message","passkey-message"]) text(id, "");
  for (const id of ["merge-from", "merge-into"]) el(id).replaceChildren();
  el("merge-rooms").open = false;
  el("last-time").removeAttribute("datetime");
  auth = {...auth, authenticated: false, can_register: false};
  if (tailnetViewer) {
    text("viewer-message", "Dashboard unavailable. Check that Tailscale is connected on an approved device.");
    el("viewer-retry").hidden = false;
    show("viewer-status");
    return;
  }
  updateAccess();
  show("pair");
}
function element(tag, value, className) {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}
// Only the currently open still can request a replay. The SVG uses the
// decoded image aspect ratio and the same centered contain fit as the pixels.
function detectionReview(image, key, active, missing) {
  if (!latest?.still_review || !/^[0-9a-f]{24}$/.test(key)) return null;
  const frame = element("div", "", "still-frame");
  const controls = element("div", "", "still-tools");
  const toggle = element("button", "Show detection box", "review-detection");
  toggle.type = "button";
  toggle.setAttribute("aria-expanded", "false");
  const response = element("div", "", "still-response");
  response.setAttribute("role", "status");
  const svg = name => document.createElementNS("http://www.w3.org/2000/svg", name);
  const layer = svg("svg");
  layer.setAttribute("aria-hidden", "true");
  const w = image.naturalWidth, h = image.naturalHeight;
  layer.setAttribute("viewBox", "0 0 " + w + " " + h);
  image.replaceWith(frame);
  frame.append(image, layer);
  controls.append(toggle, response);
  frame.after(controls);
  let ticket = 0, shown = false;
  function clear() {
    ++ticket;
    shown = false;
    layer.replaceChildren();
    response.replaceChildren();
    toggle.textContent = "Show detection box";
    toggle.setAttribute("aria-expanded", "false");
  }
  function vote(name, role, result, style) {
    const row = element("div", "", "still-vote " + style);
    const words = !result ? "Unavailable" : result.found ? "Person candidate" : "No person detected";
    const detail = element("span", name + " · " + role, "sub");
    row.append(element("strong", words), detail);
    if (result) {
      const numbers = element("div", "Score " + result.score.toFixed(3) +
        " · Cutoff " + result.threshold.toFixed(2), "sub");
      row.append(numbers);
      if (result.found && result.box) {
        const [x, y, right, bottom] = result.box;
        const rect = svg("rect");
        for (const [attr, value] of Object.entries({x: w*x, y: h*y, width: w*(right-x), height: h*(bottom-y)})) {
          rect.setAttribute(attr, value);
        }
        rect.setAttribute("class", style);
        rect.setAttribute("vector-effect", "non-scaling-stroke");
        layer.append(rect);
        const control = element("label");
        const show = element("input");
        show.type = "checkbox"; show.checked = true;
        show.setAttribute("aria-label", "Show " + name + " outline");
        show.onchange = () => rect.setAttribute("visibility", show.checked ? "visible" : "hidden");
        control.append(show, style === "hub-vote" ? "Solid gold box" : "Dashed blue box");
        row.append(control);
      }
    }
    response.append(row);
  }
  toggle.onclick = async () => {
    if (shown) { clear(); return; }
    if (!active()) return;
    const version = ++ticket;
    shown = true;
    toggle.setAttribute("aria-expanded", "true");
    toggle.textContent = "Hide review";
    response.textContent = "Checking this photo locally…";
    try {
      const result = await request("/api/events/" + key + "/review");
      if (!active() || ticket !== version) return;
      if (result.status === "low_contrast") {
        response.textContent = "Too little contrast to assess this photo.";
        return;
      }
      if (result.status !== "ok") {
        clear();
        response.textContent = result.status === "busy" ? "Another check just ran. Try again in a moment."
          : "The local check is unavailable. You can still review the photo.";
        return;
      }
      const disagree = result.yolox && result.nano.found !== result.yolox.found;
      response.replaceChildren(element("strong", disagree ? "The models disagree" : "Local photo review"));
      vote("NanoDet", "Hub model replay", result.nano, "hub-vote");
      vote("YOLOX", "Second opinion", result.yolox, "second-vote");
      const note = "These are new checks of this still. Scores use different scales and don’t give probabilities. " +
        "The original event and trip estimate are unchanged.";
      response.append(element("p", note, "sub"));
    } catch (error) {
      if (!active() || ticket !== version) return;
      clear();
      if ([401, 403].includes(error.status)) { reset(); return; }
      if (error.status === 404) { missing(); return; }
      response.textContent = "Couldn’t check this photo. Try again.";
    }
  };
  return () => { clear(); frame.replaceWith(image); controls.remove(); };
}
let closeDetection = null, previewOrigin = null;
function releasePhoto() {
  closeDetection?.(); closeDetection = null;
  ++previewVersion; openEvent = null;
  el("preview-image").hidden = true; el("preview-image").removeAttribute("src"); el("preview-image").alt = "";
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = null; text("preview-message", ""); text("preview-caption", "");
  el("preview-retry").hidden = true;
}
function closePreview(restore = false) {
  releasePhoto();
  const origin = previewOrigin;
  previewOrigin = null;
  const figure = el("event-preview");
  figure.hidden = true;
  // Park the single viewer outside the list before its rows are replaced.
  el("events").before(figure);
  if (!origin) return;
  origin.button.setAttribute("aria-expanded", "false");
  if (restore && origin.button.getClientRects().length) {
    origin.button.focus({preventScroll: true});
    window.scrollBy(0, origin.button.getBoundingClientRect().top - origin.top);
  }
}
function eventName(event) {
  const name = eventNames[event.type] || "Room activity";
  return directions[event.direction] ? name + " · " + directions[event.direction] : name;
}
function deviceLabel(event) {
  return latest.sources.find(source => source.id === event.source_id)?.label ?? event.label;
}
function roomId(id) {
  const aliases = latest.room_aliases;
  return aliases && Object.hasOwn(aliases, id) ? aliases[id] : id;
}
function roomLabel(id) {
  id = roomId(id);
  const rooms = latest.rooms;
  return rooms && Object.hasOwn(rooms, id) ? rooms[id] : id;
}
function eventDeviceCaption(event) {
  return roomLabel(event.room) + " · " + deviceLabel(event);
}
function viewStill(event, button) {
  if (previewOrigin?.button === button) { closePreview(true); return; }
  const top = button.getBoundingClientRect().top;
  closePreview();
  previewOrigin = {button, top, period: button.closest(".activity-period")};
  button.setAttribute("aria-expanded", "true");
  const figure = el("event-preview");
  button.after(figure);
  figure.hidden = false;
  el("close-preview").focus({preventScroll: true});
  loadStill(event);
  // Keep the tapped row in context even when it was at the bottom of a phone screen.
  const inset = document.querySelector(".timeline-bar").getBoundingClientRect().height + 8;
  const target = Math.max(inset, Math.min(top, window.innerHeight * .23));
  window.scrollBy(0, button.getBoundingClientRect().top - target);
}
function galleryPosition() {
  const photos = previewOrigin.period?.photos || [];
  const index = photos.findIndex(e => e.id === openEvent);
  return {photos, index};
}
function updatePhotoControls() {
  const {photos, index} = galleryPosition();
  const multiple = index >= 0 && photos.length > 1;
  el("preview-prev").hidden = el("preview-next").hidden = !multiple;
  el("preview-prev").disabled = index <= 0;
  el("preview-next").disabled = index >= photos.length - 1;
  const event = previewOrigin.event;
  const label = [eventName(event), eventDeviceCaption(event), dateFormat.format(new Date(event.image_at || event.at))];
  if (multiple) label.unshift("Photo " + (index + 1) + " of " + photos.length);
  text("preview-caption", label.join(" · "));
}
async function loadStill(event) {
  releasePhoto();
  previewOrigin.event = event;
  const version = previewVersion;
  openEvent = event.image_id || event.id;
  updatePhotoControls();
  text("preview-message", "Loading still…");
  try {
    const blob = await request("/api/events/" + encodeURIComponent(openEvent) + "/image", "GET", undefined, true);
    if (version !== previewVersion) return;
    if (blob.type !== "image/jpeg") throw new Error();
    previewUrl = URL.createObjectURL(blob);
    el("preview-image").src = previewUrl;
    await el("preview-image").decode();
    if (version !== previewVersion) return;
    el("preview-image").alt = "Event still from " + deviceLabel(event) + " in " + roomLabel(event.room);
    el("preview-image").hidden = false; text("preview-message", "");
    closeDetection = detectionReview(el("preview-image"), openEvent, () => version === previewVersion &&
      !document.hidden, closePreview);
  } catch (error) {
    if (version === previewVersion && [401, 403].includes(error.status)) { reset(); return; }
    if (version === previewVersion) {
      text("preview-message", "Still unavailable.");
      el("preview-retry").hidden = false;
    }
  }
}
el("close-preview").addEventListener("click", () => closePreview(true));
el("preview-retry").addEventListener("click", () => loadStill(previewOrigin.event));
for (const [id, delta] of [["preview-prev", -1], ["preview-next", 1]]) {
  el(id).addEventListener("click", () => {
    const {photos, index} = galleryPosition();
    if (photos[index + delta]) loadStill(photos[index + delta]);
  });
}
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && previewOrigin) { event.preventDefault(); closePreview(true); }
});
function knownRoomIds() {
  return new Set([...Object.keys(latest.rooms || {}), ...latest.sources.map(s => s.room),
    ...archiveRooms, ...(latest.events || []).map(e => e.room)].map(roomId));
}
function updateRooms() {
  const roomSelect = el("timeline-room"), ids = knownRoomIds();
  const previous = roomId(roomSelect.value);
  if (previous) ids.add(previous);
  const rooms = Array.from(ids, id => [id, roomLabel(id)]).sort((a,b) => a[1].localeCompare(b[1]));
  const roomKey = JSON.stringify(rooms);
  if (roomSignature !== roomKey) {
    roomSelect.replaceChildren(new Option("All rooms", ""), ...rooms.map(([id, name]) => new Option(name, id)));
    if (ids.has(previous)) roomSelect.value = previous;
    roomSignature = roomKey;
  }
}
function readingHistory() {
  return extended || !!el("timeline-date").value || window.scrollY > 8 || !!el("events").querySelector("details[open]");
}

async function loadPage(before = null, jumpToNewest = false) {
  const epoch = ++archiveEpoch, id = session, anchor = liveSignature;
  const params = new URLSearchParams();
  if (!el("period-gap").value && !el("individual-sightings").checked) params.set("group", "sightings");
  if (before) params.set("before", before);
  else if (el("timeline-date").value && !jumpToNewest) {
    // Use the viewer's local day, just like the timeline headings.
    // The next midnight may be 23 or 25 hours away.
    const end = new Date(el("timeline-date").value + "T00:00");
    end.setDate(end.getDate() + 1);
    params.set("until", +end);
  }
  if (el("timeline-room").value) params.set("room", roomId(el("timeline-room").value));
  if (el("timeline-type").value) params.set("type", el("timeline-type").value);
  loadingPage = true; pageError = null;
  render();
  try {
    const data = await request("/api/events" + (params.toString() ? "?" + params : ""));
    if (epoch !== archiveEpoch || id !== session) return;
    if (!Array.isArray(data.events) || !Array.isArray(data.rooms)) throw new Error();
    if (before) {
      const seen = new Set(page.events.map(event => event.id));
      data.events = page.events.concat(data.events.filter(event => !seen.has(event.id)));
      archiveRooms = [...new Set([...archiveRooms, ...data.rooms])];
      extended = true;
    } else {
      // A fetch started at the top can finish after the viewer starts scrolling.
      if (page && !jumpToNewest && (readingHistory() || openEvent)) return;
      archiveRooms = data.rooms;
      pageAnchor = anchor;
      extended = false;
    }
    page = {...data, receivedAt: performance.now()};
    if (jumpToNewest) { el("timeline-date").value = ""; closePreview(); window.scrollTo(0, 0); }
  } catch (error) {
    if (epoch !== archiveEpoch || id !== session) return;
    if ([401, 403].includes(error.status)) { reset(); return; }
    pageError = {before, jumpToNewest};
  } finally {
    if (epoch === archiveEpoch && id === session) { loadingPage = false; render(); }
  }
}
function renderEvents(lost) {
  const history = latest.history;
  const day = el("timeline-date");
  el("timeline-day").hidden = history?.event_retention !== "calendar_year";
  if (!el("timeline-day").hidden) {
    day.min = localDate(new Date(history.event_cutoff_ms + 1));
    day.max = localDate(new Date(history.as_of_ms));
  }
  const hasUpdates = page && pageAnchor !== liveSignature;
  if (!lost && !loadingPage && !pageError && (!page ||
      (hasUpdates && !readingHistory() && !openEvent && history?.status !== "degraded"))) {
    loadPage(); return;
  }
  updateRooms();
  const duration = history?.event_retention === "calendar_year" ? "Events up to 1 year · Photos up to 15 days"
    : history?.persistent ? "Last " + history.retention_days + " days" : history ? "This session" : "Recent events";
  text("timeline-range", day.value ? "Through " + day.value + " · Newest first" :
    duration + (history?.event_retention === "calendar_year" ? "" : " · Newest first"));
  el("older").hidden = !page?.next_cursor;
  el("newer").hidden = !page || (!readingHistory() && !hasUpdates);
  text("newer", day.value ? "Back to newest" : hasUpdates ? "Show new events" : "Back to newest");
  el("older").disabled = el("newer").disabled = lost || loadingPage;
  el("retry-events").hidden = !pageError; el("retry-events").disabled = lost;
  updateTimelineRows();
  if (lost && openEvent) closePreview();
  const status = lost ? "Dashboard connection interrupted. Live updates are paused."
    : pageError ? "Could not load events. Check the connection and try again."
    : loadingPage && page ? "Loading events…" : "";
  text("timeline-message", status);
  el("timeline-message").hidden = !status;
  let message = "";
  if (!page && loadingPage) message = "Loading events…";
  else if (page && !renderedRows.length && (day.value || el("timeline-room").value || el("timeline-type").value)) message = "No events match these filters.";
  else if (page && !renderedRows.length) {
    const enabled = latest.sources.filter(s => s.enabled);
    message = "No events recorded.";
    if (!enabled.length) message += " No devices are included.";
    else if (enabled.every(s => s.age_s === null || s.age_s + secondsSince(received) >= 2)) {
      message += " Waiting for fresh camera observations.";
    }
  }
  text("activity-empty", message);
  el("activity-empty").hidden = !message;
}

function eventDeadline(at, history) {
  const date = new Date(at);
  if (history.event_retention !== "calendar_year") return +date + history.retention_days * 86400000;
  if (date.getUTCMonth() === 1 && date.getUTCDate() === 29) date.setUTCHours(0, 0, 0, 0);
  return date.setUTCFullYear(date.getUTCFullYear() + 1);
}
function hubNow() {
  const now = latest?.history?.as_of_ms;
  return Number.isFinite(now) && received ? now + secondsSince(received) * 1000 : null;
}
function updateTimelineRows() {
  const history = latest.history, days = history?.retention_days;
  const policy = latest.settings_version + "/" + days + "/" + history?.photo_retention_days;
  const now = performance.now();
  if (!page || (page === renderedPage && policy === renderedPolicy && now < nextExpiry)) return;
  const updateCaptions = policy !== renderedPolicy;
  renderedPage = page; renderedPolicy = policy; nextExpiry = Infinity;
  // Expiry follows the hub clock even while the viewer keeps a loaded batch open.
  const archiveTime = hubNow() ?? (page.serverTime + now - page.receivedAt);
  const permitted = new Set(latest.sources.filter(s => s.enabled && s.event_images).map(s => s.id));
  const events = [];
  function retained(at, photo = false) {
    if (!days || !Number.isFinite(archiveTime)) return true;
    const deadline = photo ? Date.parse(at) + (history.photo_retention_days ?? 15) * 86400000
      : eventDeadline(at, history);
    const remaining = deadline - archiveTime;
    if (remaining > 0) nextExpiry = Math.min(nextExpiry, now + remaining);
    return remaining > 0;
  }
  for (const event of page.events) {
    if (!retained(event.at)) continue;
    const hasImage = event.has_image && permitted.has(event.source_id) && retained(event.image_at || event.at, true);
    const clipped = event.count > 1 && !retained(event.first_at);
    events.push(hasImage === event.has_image && !clipped ? event
      : {...event, has_image: hasImage, count: clipped ? 1 : event.count});
  }
  if (openEvent && !events.some(e => (e.image_id || e.id) === openEvent && e.has_image)) closePreview();
  renderTimelineRows(events, updateCaptions);
}

function eventRow(event) {
  const row = element("li"), details = element("div");
  row.dataset.eventId = event.id;
  const at = new Date(event.at);
  const when = element("time", timeFormat.format(at), "event-time");
  when.dateTime = event.at;
  details.append(element("strong", eventName(event)), element("span", eventDeviceCaption(event), "sub event-device"));
  if (event.count > 1) {
    const first = new Date(event.first_at);
    const start = dayFormat.format(first) === dayFormat.format(at) ? timeFormat.format(first) : dateFormat.format(first);
    details.append(element("span", event.count + " sightings · First seen " + start, "sub"));
    when.title = "Most recent sighting";
    when.setAttribute("aria-label", "Last seen " + timeFormat.format(at));
  }
  row.append(when, details);
  if (event.has_image) {
    const button = element("button", "View still");
    when.id = "event-time-" + event.id;
    details.id = "event-detail-" + event.id;
    button.setAttribute("aria-describedby", when.id + " " + details.id);
    button.dataset.id = event.image_id || event.id;
    button.setAttribute("aria-controls", "event-preview");
    button.setAttribute("aria-expanded", "false");
    button.addEventListener("click", () => viewStill(event, button));
    row.append(button);
  }
  return row;
}

// The timeline is newest first. Keep a separate chain for each historical room.
// A row hidden by the server filters cannot split or bridge a period.
function activityPeriods(events, gap) {
  const periods = [], last = new Map();
  for (const event of events) {
    const room = roomId(event.room), at = new Date(event.at), day = dayFormat.format(at);
    let group = last.get(room);
    if (!group || group.day !== day || group.start - at > gap) {
      group = {room, day, end: at, rows: [], photos: [], counts: new Map()};
      last.set(room, group);
      periods.push(group);
    }
    group.start = at;
    group.rows.push(event);
    if (event.has_image) group.photos.push(event);
    group.counts.set(event.type, (group.counts.get(event.type) || 0) + 1);
  }
  // More than one room can still reach the cursor. Never treat an unfinished
  // page as a complete account of the oldest activity.
  if (page.next_cursor && events.length) {
    const boundary = new Date(events[events.length - 1].at);
    for (const group of last.values()) {
      group.partial = group.day === dayFormat.format(boundary) && group.start - boundary <= gap;
    }
  }
  return periods;
}
function periodSummary(group) {
  const {start, end, counts, photos} = group;
  const seconds = Math.floor((end - start) / 1000);
  const span = seconds >= 60 ? Math.floor(seconds / 60) + "m " + seconds % 60 + "s" : seconds + "s";
  const times = timeFormat.format(start) + (seconds ? " – " + timeFormat.format(end) : "");
  const signals = {person_detected: "Person", motion_in_view: "Motion", doorway_motion: "Doorway",
    view_brighter: "Brightened", view_darker: "Dimmed"};
  const totals = Array.from(counts, ([type, n]) => (signals[type] || "Other") + " " + n);
  totals.push(photos.length + (photos.length === 1 ? " photo" : " photos"));
  const parts = [element("strong", times),
    element("span", roomLabel(group.room) + (seconds ? " · " + span : "") + " · " +
      group.rows.length + (group.rows.length === 1 ? " event" : " events")),
    element("span", totals.join(" · "))];
  if (group.partial) parts.push(element("span", "May continue on older pages", "period-partial"));
  return parts;
}
function newPeriod(group) {
  const panel = element("details", "", "activity-period");
  panel.dataset.newest = group.rows[0].id;
  const browse = element("button", "Browse photos", "period-photos");
  browse.setAttribute("aria-controls", "event-preview");
  browse.setAttribute("aria-expanded", "false");
  browse.addEventListener("click", () => viewStill(panel.photos[0], browse));
  panel.addEventListener("toggle", () => {
    if (!panel.open && previewOrigin?.period === panel) closePreview();
  });
  panel.append(element("summary"), browse, element("ol"));
  return panel;
}
function renderPeriods(events, append) {
  const container = el("events");
  const expanded = new Set(Array.from(container.querySelectorAll("details[open]"), d => d.dataset.newest));
  if (!append) {
    closePreview();
    container.replaceChildren();
  }
  // Appending older records can only extend existing groups or add new ones
  // at the end. Keep existing controls, the open photo and focus in place.
  const panels = container.querySelectorAll(".activity-period");
  let day, index = 0;
  for (const group of activityPeriods(events, Number(el("period-gap").value) * 60000)) {
    let panel = panels[index++];
    if (!panel) {
      if (day !== group.day) container.append(element("h2", group.day));
      panel = newPeriod(group);
      panel.open = expanded.has(panel.dataset.newest);
      container.append(panel);
    }
    day = group.day;
    panel.photos = group.photos;
    panel.querySelector("summary").replaceChildren(...periodSummary(group));
    panel.querySelector(".period-photos").hidden = !group.photos.length;
    const list = panel.querySelector("ol");
    for (const event of group.rows.slice(list.childElementCount)) list.append(eventRow(event));
  }
  if (previewOrigin) updatePhotoControls();
}

function renderTimelineRows(events, updateCaptions) {
  const container = el("events");
  const append = events.length >= renderedRows.length && renderedRows.every((row, index) => row === events[index]);
  const start = append ? renderedRows.length : 0;
  renderedRows = events;
  if (el("period-gap").value) {
    renderPeriods(events, append && !updateCaptions);
    return;
  }
  if (!append) closePreview();
  if (append && updateCaptions) {
    container.querySelectorAll(".event-device").forEach((node, index) => {
      const caption = eventDeviceCaption(events[index]);
      if (node.textContent !== caption) node.textContent = caption;
    });
  }
  if (append && start === events.length) return;
  const groups = document.createDocumentFragment();
  let list = start ? container.lastElementChild : null;
  let previousDay = list?.getAttribute("aria-label");
  const focusedId = document.activeElement?.dataset.id;
  for (const event of events.slice(start)) {
    const day = dayFormat.format(new Date(event.at));
    if (day !== previousDay) {
      list = document.createElement("ol");
      list.setAttribute("aria-label", day);
      groups.append(element("h2", day), list);
      previousDay = day;
    }
    list.append(eventRow(event));
  }
  if (append) container.append(groups);
  else container.replaceChildren(groups);
  if (focusedId && !append) {
    [...container.querySelectorAll("button")].find(b => b.dataset.id === focusedId)?.focus({preventScroll:true});
  }
}
function syncPeriodControls() {
  const grouped = !!el("period-gap").value;
  el("individual-sightings").closest("label").hidden = grouped;
  el("period-help").hidden = !grouped;
}
for (const id of ["timeline-room", "timeline-type", "individual-sightings", "timeline-date", "period-gap"]) {
  el(id).addEventListener("change", () => { syncPeriodControls(); clearPage(); render(); });
}
el("older").addEventListener("click", () => { if (page?.next_cursor) loadPage(page.next_cursor); });
el("newer").addEventListener("click", () => loadPage(null, true));
el("retry-events").addEventListener("click", () => { if (pageError) loadPage(pageError.before, pageError.jumpToNewest); });
// A report is a local-time snapshot. It never uses the grouped timeline or loads stills.
const nightSignals = [
  ["Person detections", ["person_detected"]],
  ["Motion", ["motion_in_view", "doorway_motion"]],
  ["Brightened", ["view_brighter"]],
  ["Dimmed", ["view_darker"]]
];
const nightClock = new Intl.DateTimeFormat(undefined, {
  month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short"
});
let nightVersion = 0, nightExpiry;
function clearNight() {
  ++nightVersion;
  clearTimeout(nightExpiry);
  el("passage").hidden = true;
  el("passage").replaceChildren();
  for (const id of ["night-counts", "night-rooms", "night-range", "night-snapshot", "night-empty", "night-status"]) {
    el(id).replaceChildren();
  }
  el("night-all").onclick = null;
  el("night-group").onchange = null;
  el("night-more").onclick = null;
  text("night-group-note", "");
  text("night-breakdown", "Recorded activity");
  el("night-report").hidden = true;
}
function localDate(date) {
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()].map(n => String(n).padStart(2, "0")).join("-");
}
function nightWindow() {
  const today = new Date();
  const date = el("night-date"), from = el("night-from").value, to = el("night-to").value;
  date.max = localDate(today);
  if (!date.value) {
    if (new Date(date.max + "T" + from) > today) today.setDate(today.getDate() - 1);
    date.value = localDate(today);
  }
  if (!from || !to || from === to) throw new Error("Choose different start and end times.");
  // Construct each boundary in local civil time so a clock change alters the elapsed interval.
  const last = new Date(date.value + "T12:00");
  if (to < from) last.setDate(last.getDate() + 1);
  function boundary(day, time) {
    const d = new Date(day + "T" + time);
    if (!Number.isFinite(+d) || localDate(d) !== day || d.getHours() * 60 + d.getMinutes() !==
        Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5))) {
      throw new Error("That local time doesn't exist. Choose a different time.");
    }
    return d;
  }
  const start = boundary(date.value, from), end = boundary(localDate(last), to);
  if (start > new Date()) throw new Error("Choose a window that has already started.");
  return {start, end};
}
// A display grouping of the selected records. No duration or trip inference.
function groupRecords(rows, mode) {
  const groups = new Map();
  let previous = -Infinity, number = 0;
  for (const row of rows) {
    let key = row.room_id;
    if (mode === "hour") {
      const stamp = new Date(row.at);
      // Distinguish both occurrences of a repeated local hour.
      key = [localDate(stamp), stamp.getHours(), stamp.getTimezoneOffset()].join("/");
    } else if (mode !== "room") {
      const stamp = Date.parse(row.at);
      if (stamp - previous > Number(mode) * 60000) number++;
      previous = stamp;
      key = number;
    }
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(row);
  }
  return Array.from(groups.values());
}
function nightGroup(rows, byTime) {
  const details = document.createElement("details");
  const summary = document.createElement("summary");
  const times = (rows.length > 1 ? "First " : "") + nightClock.format(new Date(rows[0].at)) +
    (rows.length > 1 ? " · Last " + nightClock.format(new Date(rows.at(-1).at)) : "");
  const rooms = [...new Set(rows.map(row => row.room_label))].join(", ");
  summary.append(element("strong", byTime ? times : rooms),
    element("span", rows.length.toLocaleString() + (rows.length === 1 ? " record" : " records"), "night-number"),
    element("span", byTime ? rooms : times, "sub"));
  if (byTime) {
    const signals = nightSignals.map(([name, types]) => {
      const n = rows.filter(row => types.includes(row.type)).length;
      return n ? name + " " + n.toLocaleString() : "";
    });
    summary.append(element("span", signals.filter(Boolean).join(" · "), "sub"));
  }
  const list = document.createElement("ol");
  const more = element("button", "Show more records");
  more.type = "button";
  let offset = 0;
  function appendRecords() {
    for (const row of rows.slice(offset, offset + 50)) {
      const line = document.createElement("li");
      const when = element("time", dateFormat.format(new Date(row.at)));
      when.dateTime = row.at;
      line.append(when, element("strong", eventName(row)),
        element("span", byTime ? row.room_label + " · " + row.device_label : row.device_label, "sub"));
      list.append(line);
      ++offset;
    }
    more.hidden = offset === rows.length;
    if (!more.hidden) more.textContent = "Show more records (" + (rows.length - offset).toLocaleString() + " left)";
  }
  details.addEventListener("toggle", () => { if (details.open && !offset) appendRecords(); });
  more.onclick = appendRecords;
  details.append(summary, list, more);
  return details;
}
function showPassage(story) {
  const box = el("passage");
  box.replaceChildren();
  box.hidden = !story;
  if (!story) return;
  box.append(element("h2", "Passage review"),
    element("p", "Experimental · Hub local time · All signals in this window", "sub"));
  if (story.reason) {
    box.append(element("p", story.reason));
    return;
  }
  const seen = element("table", "", "passage-seen");
  seen.createCaption().textContent = "Person detections by room";
  const head = seen.createTHead().insertRow();
  for (const title of ["Room", "First", "Last"]) head.append(element("th", title));
  const body = seen.createTBody();
  for (const room of story.times) {
    const row = body.insertRow();
    row.append(element("th", room.room), element("td", room.first_minute),
      element("td", room.count === 1 ? "Only once" : room.last_minute));
  }
  box.append(seen, element("p", story.groups + (story.unpaired ? " " + story.unpaired + " unpaired." : ""), "sub"));
  const totals = element("div", "", "passage-totals");
  totals.append(element("strong", story.headline));
  if (story.elapsed) totals.append(element("span", story.elapsed + " between groups in total"));
  totals.append(element("p", story.away));
  box.append(totals);
  if (story.meaning) box.append(element("p", story.meaning));
  else box.append(element("p", story.explanation));
  function detail(title, lines, duration) {
    const row = document.createElement("details");
    const summary = element("summary", title);
    if (duration) summary.append(element("span", duration + " between groups"));
    row.append(summary);
    for (const line of lines) if (line) row.append(element("p", line));
    box.append(row);
  }
  if (story.entries.length) {
    box.append(element("p", story.limits[0], "sub"));
    box.append(element("h3", story.passage + " sightings"));
    for (const entry of story.entries) detail(entry.clocks, [entry.observed, entry.context], entry.gap);
  }
  if (story.single.length) detail("Other sequences outside the count", story.single);
  detail("How to read these times", [story.elapsed ? story.explanation : "", ...story.limits, story.rule]);
}
function showNight(data, start, end) {
  const rows = data.events, now = data.as_of_ms;
  const caveats = [now < end ? "In progress" : "Updated", dateFormat.format(now)];
  if (!data.history.persistent) caveats.push("This session only");
  else if (+start <= (data.history.event_cutoff_ms ?? now - data.history.retention_days * 86400000)) {
    caveats.push("Outside retention for part or all of this window");
  }
  if (data.history.status === "degraded" || data.history.unsaved_dropped) caveats.push("History incomplete");
  text("night-range", nightClock.format(start) + " – " + nightClock.format(end));
  text("night-snapshot", caveats.join(" · "));
  showPassage(data.passage_review);
  let selected = null;
  const buttons = nightSignals.map(([title, types], index) => {
    const count = rows.filter(row => types.includes(row.type)).length;
    const button = element("button", "");
    button.type = "button";
    button.append(element("span", title), element("strong", count.toLocaleString()));
    button.onclick = () => filter(selected === index ? null : index);
    return button;
  });
  function filter(index) {
    selected = index;
    buttons.forEach((button, i) => button.setAttribute("aria-pressed", String(index === i)));
    const mode = el("night-group").value;
    const visible = index === null ? rows : rows.filter(row => nightSignals[index][1].includes(row.type));
    const groups = groupRecords(visible, mode);
    el("night-all").hidden = index === null;
    text("night-breakdown", index === null ? "Recorded activity" : nightSignals[index][0]);
    let note = "";
    if (mode === "hour") note = "Only hours with matching records appear. Times use this device’s clock.";
    else if (mode !== "room") {
      note = groups.length.toLocaleString() + (groups.length === 1 ? " time group. " : " time groups. ") +
        "A new group starts after a gap of more than " + mode +
        " minutes between selected records. A group can span hours without indicating continuous activity.";
    }
    text("night-group-note", note);
    text("night-empty", groups.length ? "" : rows.length ? "No records for this signal." :
      "No retained records for this window. Activity may have gone unobserved.");
    el("night-rooms").replaceChildren();
    let offset = 0;
    function appendGroups() {
      const batch = groups.slice(offset, offset + 25);
      el("night-rooms").append(...batch.map(group => nightGroup(group, mode !== "room")));
      offset += batch.length;
      el("night-more").hidden = offset === groups.length;
    }
    el("night-more").onclick = appendGroups;
    appendGroups();
  }
  el("night-group").onchange = () => filter(selected);
  el("night-all").onclick = () => filter(null);
  el("night-counts").replaceChildren(...buttons);
  filter(null);
  text("night-status", "");
  el("night-report").hidden = false;
  if (rows.length && data.history.persistent) {
    const deadline = eventDeadline(rows[0].at, data.history), started = performance.now();
    function expireNight() {
      const left = deadline - (now + performance.now() - started);
      // Longer timers overflow the browser's signed 32-bit delay.
      if (left > 0) {
        nightExpiry = setTimeout(expireNight, Math.min(left, 86400000));
        return;
      }
      clearNight();
      text("night-status", "Some records have expired. Show the report again to update it.");
    }
    expireNight();
  }
}
async function loadNight() {
  if (linkedMorning) return;
  clearNight();
  const version = nightVersion;
  let range;
  try { range = nightWindow(); }
  catch (error) { text("night-status", error.message); return; }
  const {start, end} = range;
  text("night-status", "Reading saved records…");
  try {
    const data = await request("/api/overnight?" + new URLSearchParams({start: +start, end: +end}));
    if (version !== nightVersion) return;
    if (data.settings_version !== latest.settings_version) {
      text("night-status", "Room settings changed. Show the report again to refresh.");
      return;
    }
    showNight(data, start, end);
  } catch (error) {
    if (version !== nightVersion) return;
    if ([401, 403].includes(error.status)) { reset(); return; }
    text("night-status", error.status === 422 ? "Too many records. Choose a shorter window." :
      "Couldn't read the history. Check the connection and try again.");
  }
}
el("night-form").addEventListener("input", clearNight);
el("night-date").addEventListener("focus", event => { event.target.max = localDate(new Date()); });
el("night-form").addEventListener("submit", event => { event.preventDefault(); loadNight(); });

let morningRequest = 0, linkedMorning = null, closeGallery = null, photoRevision = 0;
let clearDirections = null;

// Fetch only the requested photo, through the same grant as the timeline.
// Closing, backgrounding or stepping through the gallery invalidates late replies.
function openGallery(photos, current, initial = 0) {
  if (!current() || document.hidden || !photos.length) return;
  closeGallery?.();
  const box = element("dialog", "", "review-gallery");
  box.setAttribute("aria-label", "Retained event photos");
  const close = element("button", "Close");
  const count = element("strong");
  const heading = element("div", "", "section-title");
  heading.append(count, close);
  const caption = element("p");
  caption.setAttribute("aria-live", "polite");
  const status = element("p", "", "sub");
  status.setAttribute("role", "status");
  const image = element("img");
  const actions = element("div", "", "review-actions");
  const prev = element("button", "Previous"), next = element("button", "Next");
  actions.append(prev, next);
  actions.hidden = photos.length === 1;
  box.append(heading, caption, image, status, actions);
  let index = 0, version = 0, url = null, expiry = null;
  let removeReview = null;
  function clear() {
    removeReview?.(); removeReview = null;
    clearTimeout(expiry);
    ++version;
    image.hidden = true;
    image.removeAttribute("src");
    image.alt = "";
    if (url) URL.revokeObjectURL(url);
    url = null;
  }
  function dismiss() {
    if (closeGallery !== dismiss) return;
    closeGallery = null;
    clear();
    box.close();
    box.remove();
  }
  async function display(i) {
    clear();
    index = i;
    const photo = photos[i], ticket = version;
    const active = () => ticket === version && box.open && current() && !document.hidden;
    count.textContent = "Photo " + (index + 1) + " of " + photos.length;
    caption.textContent = [photo.time, photo.room, eventName(photo)].join(" · ");
    box.scrollTop = 0;
    prev.disabled = i === 0;
    next.disabled = i === photos.length - 1;
    status.textContent = "Loading photo…";
    if (Number.isFinite(photo.expiresAt) && hubNow() !== null) {
      const left = photo.expiresAt - hubNow();
      if (left <= 0) {
        status.textContent = "This photo has expired. The event is still in the report.";
        return;
      }
      expiry = setTimeout(() => {
        if (active()) {
          clear();
          status.textContent = "This photo has expired. The event is still in the report.";
        }
      }, left);
    }
    try {
      const blob = await request("/api/events/" + photo.id + "/image", "GET", undefined, true);
      if (!active()) return;
      if (blob.type !== "image/jpeg") throw new Error();
      image.src = url = URL.createObjectURL(blob);
      await image.decode();
      if (!active()) return;
      image.alt = "Event still · " + caption.textContent;
      image.hidden = false;
      removeReview = detectionReview(image, photo.id, active, () => {
        clear();
        status.textContent = "This photo is no longer available. The event is still in the report.";
      });
      // Keep navigation beside the image when the optional model results expand.
      if (removeReview) box.querySelector(".still-tools").before(actions);
      status.textContent = "Hub time · Selected stills, not continuous footage.";
    } catch (error) {
      if (!active()) return;
      clear();
      if ([401, 403].includes(error.status)) { reset(); return; }
      status.textContent = "Photo unavailable. It may have expired. The event is still in the report.";
    }
  }
  closeGallery = dismiss;
  close.onclick = dismiss;
  box.onclose = dismiss;
  box.oncancel = dismiss;
  prev.onclick = () => display(index - 1);
  next.onclick = () => display(index + 1);
  document.body.append(box);
  box.showModal();
  display(initial);
}

function closeMorning() {
  clearDirections?.(); clearDirections = null;
  closeGallery?.();
  numbersView?.closeReport();
  ++morningRequest;
  el("morning-briefing").replaceChildren();
  el("morning-briefing").hidden = true;
  el("morning-original").open = false;
  text("morning-text", "");
  el("morning-copy").hidden = true;
  el("morning-read").setAttribute("aria-expanded", "false");
  text("morning-read", "Read report");
  el("morning-read").disabled = false;
  el("morning-save").disabled = false;
  text("morning-feedback", "");
}
function renderMornings(lost) {
  numbersView?.sync(latest, lost);
  const reports = latest.morning_reports, dates = el("morning-date");
  const available = reports?.mornings || [];
  el("morning").hidden = !reports && !linkedMorning;
  if (el("morning").hidden) { closeMorning(); return; }
  const messages = {
    starting: "Checking for saved mornings…",
    catching_up: "Saving missed reports, newest first.",
    error: "A report could not be saved or verified. The hub will retry. Check local storage.",
    too_large: "Too many records to save a night. Review shorter windows below."
  };
  text("morning-status", lost ? "Connection interrupted. Saved dates may have changed." :
    messages[reports?.status] || "");
  if (available.join() !== Array.from(dates.options, o => o.value).join()) {
    if (!linkedMorning) closeMorning();
    const previous = linkedMorning?.date ?? (dates.selectedIndex > 0 ? dates.value : "");
    // The file date is a calendar label from the hub. Never shift it to the phone's time zone.
    const format = new Intl.DateTimeFormat("en-US", {month: "short", day: "numeric", year: "numeric", timeZone: "UTC"});
    dates.replaceChildren(...available.map(date => new Option(format.format(new Date(date)), date)));
    if (available.includes(previous)) dates.value = previous;
  }
  const missing = linkedMorning && (!linkedMorning.date || !available.includes(linkedMorning.date));
  el("morning-actions").hidden = !available.length || !!missing;
  if (!linkedMorning) return;
  const {date, opened} = linkedMorning;
  if (missing) {
    if (opened) closeMorning();
    linkedMorning.opened = false;
    dates.selectedIndex = -1;
    text("morning-feedback", date ? "No saved report for " + date + ". It may be pending or expired." :
      "This morning report link has an invalid date. Open Overnight activity to choose a saved report.");
  } else if (!opened && !lost) {
    linkedMorning.opened = true;
    dates.value = date;
    openMorning(true);
  }
}
el("morning-date").addEventListener("change", () => {
  closeMorning();
  if (linkedMorning) location.hash = "morning=" + el("morning-date").value;
});
el("morning-close").addEventListener("click", () => {
  closeMorning();
  el("morning-read").focus();
});
el("morning-read").addEventListener("click", () => {
  if (!el("morning-copy").hidden) closeMorning();
  else openMorning(true);
});
el("morning-save").addEventListener("click", () => openMorning(false));
async function readMorning(copy, date) {
  if (typeof parseMorningSnapshot !== "function") return null;
  const saved = parseMorningSnapshot(copy, date);
  if (!saved?.bathroom || !latest?.night_slots || !crypto.subtle) return saved;
  // Optional, separately labelled context. A slow or unavailable addition
  // cannot replace the saved document or change the file we download.
  try {
    const extra = await request("/api/mornings/" + date + "/context");
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(copy));
    const hex = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
    if (extra.date === date && extra.digest === hex) {
      saved.digest = hex;
      saved.correctionUnavailable = extra.correctionUnavailable === true;
      saved.outingReviews = extra.outingReviews;
      saved.outingUnavailable = extra.outingUnavailable === true;
      if (!saved.story && extra.story?.replay === true) saved.story = extra.story;
      if (typeof extra.morning === "string") saved.morning = extra.morning;
      if (extra.week?.end === date) saved.week = extra.week;
      if (saved.week && extra.passageActivity) {
        saved.passageActivity = extra.passageActivity;
        saved.stills = extra.stills;
        saved.directionChecks = extra.directionChecks;
        saved.tripHistory = extra.tripHistory;
        saved.morningDates = latest?.morning_reports?.mornings;
      }
      if (extra.morningPassage) {
        saved.morningPassage = extra.morningPassage;
        saved.stills = {...(saved.stills || {}), ...(extra.stills || {})};
        saved.morningOutingReviews = extra.morningOutingReviews;
        saved.morningOutingUnavailable = extra.morningOutingUnavailable === true;
        saved.morningDirectionChecks = extra.morningDirectionChecks;
        saved.morningTripHistory = extra.morningTripHistory;
        saved.morningDates = latest?.morning_reports?.mornings;
      }
    }
  } catch (error) {
    if ([401, 403].includes(error.status)) throw error;
  }
  return saved;
}
async function openMorning(preview) {
  const id = session, date = el("morning-date").value, photoGrant = photoRevision;
  if (!latest?.morning_reports?.mornings.includes(date)) return;
  // Downloading the original leaves the visible briefing and its edit session intact.
  const version = preview ? ++morningRequest : morningRequest;
  el("morning-read").disabled = true;
  el("morning-save").disabled = true;
  text("morning-feedback", preview ? "Opening report…" : "Preparing text…");
  try {
    const data = await request("/api/mornings/" + date + ".txt", "GET", null, true);
    const copy = preview ? await data.text() : null;
    if (session !== id || version !== morningRequest) return;
    const saved = preview ? await readMorning(copy, date) : null;
    if (session !== id || version !== morningRequest) return;
    if (el("overnight").hidden || date !== el("morning-date").value) {
      text("morning-feedback", "");
      return;
    }
    if (preview) {
      text("morning-text", copy);
      const brief = el("morning-briefing");
      const current = () => id === session && version === morningRequest && auth.authenticated &&
        !el("overnight").hidden && el("morning-date").value === date;
      async function saveCorrection(body) {
        if (!current()) return;
        let updated;
        try {
          updated = await request("/api/mornings/" + date + "/correction", "POST", body);
        } catch (error) {
          if (current() && error.status === 401) reset();
          throw error;
        }
        if (!current()) return;
        if (updated.date !== date || updated.digest !== saved.digest || updated.correctionUnavailable) {
          throw new Error("Could not verify updated context");
        }
        return updated.week;
      }
      async function saveOuting(body) {
        if (!current() || !editOutings) return;
        try {
          const result = await request("/api/mornings/" + date + "/outing", "POST", body);
          if (!current()) return;
          if (result.digest !== saved.digest || result.date !== date || result.outingUnavailable) throw new Error();
          return (body.window === "morning" ? result.morningOutingReviews?.items : result.outingReviews?.items)
            ?.find(item => item.id === body.outing);
        } catch (error) {
          if (current() && error.status === 401) reset();
          throw error;
        }
      }
      async function saveDirections(body) {
        const active = () => current() && editOutings && photoGrant === photoRevision;
        if (!active() || document.hidden) return;
        try {
          const result = await request("/api/mornings/" + date + "/directions", "POST", body);
          if (!active() || result.digest !== saved.digest || result.date !== date) throw new Error();
          return (result.morningTripHistory || result.tripHistory)?.find(row => row.date === date);
        } catch (error) {
          if (current() && error.status === 401) reset();
          throw error;
        }
      }
      // Keep the exact text usable even with older exports or an unavailable script.
      try {
        const review = photoGrant === photoRevision ?
          (photos, initial) => openGallery(photos, () => photoGrant === photoRevision && current(), initial) : null;
        clearDirections?.(); clearDirections = null;
        const direction = review && latest?.still_review ? {
          active: () => current() && !document.hidden && photoGrant === photoRevision,
          now: hubNow,
          onClear(fn) { clearDirections = fn; },
          async check(side, token) {
            if (!this.active()) throw new Error();
            const path = "/api/mornings/" + date + "/direction/" + side + "/" + token;
            return request(path);
          }
        } : null;
        if (saved) brief.replaceChildren(morningBriefing(saved, editRoutine && saved.digest ? saveCorrection : null,
          review, editOutings && saved.digest ? saveOuting : null, direction,
          editOutings && saved.digest && review ? saveDirections : null));
      } catch {
        brief.replaceChildren();
      }
      brief.hidden = !brief.childElementCount;
      if (!brief.hidden) numbersView?.report(brief, date);
      el("morning-original").open = brief.hidden;
      el("morning-copy").hidden = false;
      el("morning-read").setAttribute("aria-expanded", "true");
      text("morning-read", "Close report");
      text("morning-feedback", brief.hidden ? "Showing the original text. A formatted view is unavailable." :
        linkedMorning ? "" : "Saved copy. The live review below may have newer information.");
      if (linkedMorning?.trips) {
        const history = brief.querySelector(".trip-history");
        if (history) {
          history.querySelector(".trip-trend").open = true;
          history.focus({preventScroll: true});
          history.scrollIntoView({block: "start"});
        }
      }
      return;
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(data);
    link.download = "overnight-" + date + ".txt";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    text("morning-feedback", "Keep this copy private. It stays on your device after the hub clears the original.");
  } catch (error) {
    if (session !== id || version !== morningRequest) return;
    if ([401, 403].includes(error.status)) { reset(); return; }
    text("morning-feedback", "Report unavailable. Check the selected morning and try again.");
  } finally {
    if (session === id && version === morningRequest) {
      el("morning-read").disabled = false;
      el("morning-save").disabled = false;
    }
  }
}
// Receipt ages come from the hub's monotonic clock. Reconstruct approximate
// wall times from the same snapshot, never the handset's clock or last_seen.
let cameraRows = "";
function cameraTime(age = 0) {
  const stamp = latest.history?.as_of_ms ?? latest.serverTime;
  return Number.isFinite(stamp) ? dateFormat.format(new Date(stamp - age * 1000)) : "";
}
function cameraDuration(seconds) {
  const n = Math.floor(seconds);
  if (n < 60) return n + " s";
  const mins = Math.floor(n / 60);
  return mins < 60 ? mins + " min " + n % 60 + " s" : Math.floor(mins / 60) + " h " + mins % 60 + " min";
}
function cameraRow(source, elapsed, sinceReply) {
  const name = roomLabel(source.room), device = source.label;
  const h = latest.source_health?.[source.id];
  const row = {name, device, tone: "waiting", notes: []};
  if (!source.enabled) return {...row, state: "Disabled", notes: ["Excluded in device settings."]};
  if (!h) return {...row, state: "Status unavailable", pending: true};
  const seen = Number.isFinite(h.last_reply_s);
  const age = seen ? h.last_reply_s + sinceReply : null;
  const when = seen && cameraTime(h.last_reply_s);
  if (seen) row.notes.push("Last update " + (when || ago(age)) + ".");
  else row.notes.push("No usable update yet this session. Duration unknown.");
  if (h.gap || h.consecutive > 0) {
    row.tone = h.gap ? "interrupted" : "waiting";
    row.state = !seen ? "Never reported this session" : h.gap ? "Updates unavailable" : "Delayed";
    if (h.gap) row.gap = seen ? "No update for " + cameraDuration(age) : "No update yet";
    else row.pending = true;
    const delay = Math.ceil(h.retry_in_s - sinceReply);
    const retry = delay > 0 ? "Retry in about " + delay + " s." : "Waiting for another check.";
    row.notes.push(h.consecutive + (h.consecutive === 1 ? " missed check. " : " missed checks. ") + retry +
      (h.gap ? " Cause unknown." : ""));
    return row;
  }
  if (!seen) return {...row, state: "Waiting for first update", pending: true};
  // A slow history poll may outlive the evidence. Do not invent a failed
  // check between two good samples, or keep claiming person availability.
  const fresh = Number.isFinite(source.age_s) && source.age_s + elapsed < 2;
  const person = fresh && ["positive", "negative"].includes(source.status);
  const scene = fresh && source.scene_supported === true;
  if (person || scene) {
    row.tone = "reporting";
    row.state = person ? "Reporting" : "Motion and light only";
    if (!person) row.notes.push("Person detection unavailable. " + (source.reason || ""));
    else if (!scene) row.notes.push("No motion and light reading.");
  } else {
    row.state = "Awaiting next reading";
    if (age >= 6) {
      row.pending = true;
      row.notes.push(cameraDuration(age) + " since last update. Cause unknown.");
    }
  }
  if (Number.isFinite(h.last_recovery_s)) {
    const since = h.last_recovery_s + elapsed;
    row.notes.push("Last gap ended " + (cameraTime(h.last_recovery_s) || ago(since)) +
      " after " + h.last_gap_checks + " missed checks.");
    row.recovered = since < 60 && !row.pending;
    if (row.recovered && (person || scene)) row.state = "Restored · " + row.state;
  }
  return row;
}
function renderCameraStatus(lost, elapsed) {
  const panel = el("camera-status");
  if (panel.hidden) return;
  const at = cameraTime();
  text("camera-time", at ? (lost ? "Last check " : "As of ") + at : "Check time unavailable");
  // Count time on screen from receipt. Keep the stricter request-start
  // bound for expiring current person and scene evidence.
  const sinceReply = secondsSince(latest.receipt);
  const rows = lost ? [] : latest.sources.map(source => cameraRow(source, elapsed, sinceReply));
  const enabled = latest.sources.filter(s => s.enabled).length;
  const gaps = rows.filter(row => row.gap);
  const pending = rows.filter(row => row.pending);
  const restored = rows.filter(row => row.recovered);
  panel.classList.toggle("interrupted", gaps.length > 0);
  panel.classList.toggle("waiting", !gaps.length && (lost || !enabled || pending.length > 0));
  // Two devices can share a room, including after a room merge.
  const identify = row => rows.some(other => other !== row && other.name === row.name) ?
    row.name + " (" + row.device + ")" : row.name;
  const lines = gaps.map(row => identify(row) + " · " + row.gap);
  if (pending.length) lines.push("Waiting on " + pending.map(identify).join(", "));
  if (restored.length) lines.push("Gap ended · " + restored.map(identify).join(", "));
  text("camera-summary", lost ? "Dashboard disconnected. Camera status unknown." :
    !enabled ? "No cameras enabled" : lines.join("\n") ||
      "No gaps flagged · " + enabled + (enabled === 1 ? " camera enabled" : " cameras enabled"));
  const key = JSON.stringify(rows);
  if (key === cameraRows) return;
  cameraRows = key;
  el("camera-rooms").replaceChildren(...rows.map(row => {
    const card = element("div", "", row.tone);
    card.append(element("strong", row.name), element("span", row.device, "sub"), element("b", row.state));
    for (const note of row.notes) card.append(element("p", note));
    return card;
  }));
}
function gapMessage(health, elapsed) {
  if (!health) return "";
  if (!health.gap) {
    if (health.consecutive || !Number.isFinite(health.last_recovery_s) || health.last_recovery_s + elapsed >= 60) return "";
    return "Gap ended after " + health.last_gap_checks + " missed checks";
  }
  const when = health.last_reply_s === null ? "" : " Last usable reply " + ago(health.last_reply_s + elapsed) + ".";
  const delay = Math.ceil((health.retry_in_s || 0) - elapsed);
  return health.consecutive + " checks without a usable reply." + when +
    (delay > 0 ? " Retry in about " + delay + " s." : "");
}
// One category per settled check with neither signal. An old hub only supplies
// the combined deadline count and retry count.
const lossLabels = {
  deadline: "Missed deadline", busy: "Previous check still running", retry: "Waiting to retry",
  repeat: "Frame did not advance", arrival: "Too old on arrival",
  processing: "Expired during processing", publication: "Expired before recording",
  stale: "Stale frame", unpaired: "Pairing unavailable", unauthorized: "Access denied",
  source_unreachable: "Source unreachable", camera_unavailable: "Camera unavailable",
  low_contrast: "Low contrast with no scene reply", unusable_frame: "Unusable image",
  model_unavailable: "Detector unavailable", other: "Other unusable checks"
};

function renderChecks(lost, elapsed) {
  const panel = el("check-panel");
  panel.hidden = !latest.sample_checks;
  if (panel.hidden || !panel.open) return;
  text("check-status", lost ? "Disconnected. Showing the last received counts." : "");
  const devices = [];
  for (const source of latest.sources) {
    if (!source.enabled || !Object.hasOwn(latest.sample_checks, source.id)) continue;
    const info = latest.sample_checks[source.id];
    const health = latest.source_health?.[source.id];
    const row = element("div", "");
    row.append(element("strong", roomLabel(source.room) + " · " + source.label));
    const counts = info.total ? [
      info.total.toLocaleString() + (info.total === 1 ? " check" : " checks"),
      "Usable person results " + info.person_usable.toLocaleString(),
      "Motion and light replies " + info.scene_received.toLocaleString(),
      health?.losses ? "" : "Missed deadlines " + info.missed.toLocaleString(),
      info.interrupted ? "Interrupted by settings " + info.interrupted.toLocaleString() : ""
    ].filter(Boolean).join(" · ") : "Waiting for first check";
    row.append(element("span", counts, "sub"));
    if (health) {
      if (health.low_contrast_scene) {
        const n = health.low_contrast_scene.toLocaleString();
        row.append(element("span", "Low contrast prevented person detection on " + n +
          (health.low_contrast_scene === 1 ? " check." : " checks.") + " Motion and light replies still arrived.", "sub"));
      }
      if (health.losses) {
        const reasons = Object.keys(lossLabels).filter(key => health.losses[key] > 0)
          .sort((a, b) => health.losses[b] - health.losses[a]);
        const total = reasons.reduce((n, key) => n + health.losses[key], 0);
        if (total) {
          const detail = element("div", "", "check-losses");
          detail.append(element("strong", total.toLocaleString() +
            (total === 1 ? " check without either result" : " checks without either result")));
          const list = element("ul", "");
          for (const key of reasons) {
            const item = element("li", "");
            item.append(element("span", lossLabels[key]), element("b", health.losses[key].toLocaleString()));
            list.append(item);
          }
          detail.append(list);
          row.append(detail);
        }
      }
      const history = [
        health.losses ? "" : "Checks waiting for retry " + health.backoff,
        "Longest run without a usable reply " + health.longest,
        "Gaps ended " + health.recoveries,
        !lost && health.last_recovery_s !== null ? "Last gap ended " + ago(health.last_recovery_s + elapsed) : ""
      ].filter(Boolean).join(" · ");
      row.append(element("span", history, "sub"));
    }
    devices.push(row);
  }
  el("checks").replaceChildren(...(devices.length ? devices : [element("p", "No enabled devices")]));
}
el("check-panel").addEventListener("toggle", () => { if (el("check-panel").open) render(); });
function render() {
  if (!latest) return;
  const issue = latest.history?.status === "degraded" ? latest.history.message || "The local event archive needs attention." :
    ["error", "too_large"].includes(latest.morning_reports?.status) ? "Check Overnight activity. A saved morning report needs attention." : "";
  text("history-issue", issue); el("history-issue").hidden = !issue;
  const elapsed = secondsSince(received);
  // Only the history screens poll more slowly. Live evidence still expires after two seconds.
  const lost = disconnected || elapsed >= (tailnetViewer && el("overview").hidden ? 5 : 2);
  renderCameraStatus(lost, elapsed);
  if (!el("overnight").hidden) renderMornings(lost);
  if (!el("timeline").hidden) { renderEvents(lost); return; }
  if (el("overview").hidden) return;
  renderChecks(lost, elapsed);
  const seen = latest.last_seen;
  text("last-room", seen ? roomLabel(seen.room) : "No sighting yet");
  text("last-time", seen ? dateFormat.format(new Date(seen.at)) : "");
  if (seen) el("last-time").dateTime = seen.at;
  else el("last-time").removeAttribute("datetime");
  text("elapsed", seen ? ago(seen.age_s + elapsed) : "Since this hub session started");
  const rows = [];
  const freshRooms = new Set();
  let agedOut = false, incomplete = false;
  for (const source of latest.sources) {
    let status = source.status, detail = source.reason;
    const health = latest.source_health?.[source.id];
    const expired = source.age_s === null || source.age_s + elapsed >= 2;
    // The hub also says "Observation expired" when a late reply never
    // qualified. Only a successful check resets consecutive losses.
    const expiredAtHub = status === "unknown" && detail === "Observation expired" &&
      health?.consecutive === 0 && health.last_reply_s != null;
    if (source.enabled && lost) {
      status = "unknown"; detail = "Waiting for the hub";
    } else if (source.enabled && expired && (expiredAtHub || ["positive", "negative"].includes(status))) {
      agedOut = true;
      status = "unknown"; detail = "Waiting for the next check";
    } else if (source.enabled && status === "unknown") {
      incomplete = true;
    }
    if (status === "positive") freshRooms.add(roomId(source.room));
    let scene = "Waiting for a fresh reading";
    if (!source.enabled) scene = "Excluded";
    else if (!lost && !expired && source.scene_supported === true) scene = "Reporting";
    else if (!lost && !expired && source.scene_supported === false) scene = "Unsupported by source";
    const gap = source.enabled && !lost ? gapMessage(health, secondsSince(latest.receipt)) : "";
    rows.push([roomLabel(source.room), source.label, status, status === "unknown" ? detail : "", scene,
               gap, Boolean(health?.gap)]);
  }
  const rowKey = JSON.stringify(rows);
  if (displayedRows !== rowKey) {
    displayedRows = rowKey;
    el("sources").replaceChildren(...rows.map(([name, device, status, detail, scene, gap, interrupted]) => {
      const tr = document.createElement("tr"), room = document.createElement("td"), evidence = document.createElement("td");
      room.append(element("strong", name), element("span", device, "sub"));
      if (gap) room.append(element("span", gap, interrupted ? "sample-gap" : "sample-return"));
      evidence.append(element("span", label[status], "status " + status));
      if (detail) evidence.append(element("span", detail, "sub"));
      tr.append(room, evidence, element("td", scene));
      return tr;
    }));
  }
  // Expiring one side of a conflict cannot confirm the other room.
  const known = !lost && latest.current.room && freshRooms.has(roomId(latest.current.room));
  text("location", known ? roomLabel(latest.current.room) : "Current location unknown");
  let explanation = latest.current.reason;
  if (lost) explanation = "Dashboard connection interrupted.";
  else if (!known && (latest.current.room || (agedOut && freshRooms.size < 2))) {
    explanation = incomplete ? "Coverage incomplete. Waiting for fresh evidence." : "Waiting for the next camera check.";
  }
  text("explanation", explanation);
  text("mode", latest.demo ? "Public fixture demo" : "Paired devices");
}
async function request(path, method = "GET", body, asBlob = false, pairingKey) {
  const correction = editRoutine && method === "POST" && /^\/api\/mornings\/\d{4}-\d\d-\d\d\/correction$/.test(path);
  const outing = editOutings && method === "POST" && /^\/api\/mornings\/\d{4}-\d\d-\d\d\/(?:outing|directions)$/.test(path);
  const numbers = editNumbers && method === "POST" && path === "/api/nightly-numbers";
  if (tailnetViewer && (pairingKey || (!correction && !outing && !numbers && (method !== "GET" || body)))) throw new Error("Read-only viewer");
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(),
    correction || outing || numbers || path.startsWith("/api/overnight?") || path.endsWith("/review") || path.includes("/direction/") ? 12000 : tailnetViewer ? 5500 : 2200);
  try {
    const headers = tailnetViewer ? {"X-Guardian-Viewer": "1"} : {"X-Guardian-Browser": binding};
    if (pairingKey) headers.Authorization = "Bearer " + pairingKey;
    if (body) headers["Content-Type"] = "application/json";
    const response = await fetch(path, {
      method, headers, cache: "no-store", credentials: tailnetViewer ? "omit" : "same-origin", redirect: "error",
      body: body ? JSON.stringify(body) : undefined, signal: controller.signal
    });
    if (!response.ok) {
      const error = new Error("Request failed");
      error.status = response.status;
      throw error;
    }
    if (asBlob) return await response.blob();
    const data = await response.json();
    if (path.startsWith("/api/events") || path === "/api/state" || path === "/api/settings") {
      data.serverTime = Date.parse(response.headers.get("date"));
      if (!path.startsWith("/api/events")) data.receipt = clock();
    }
    return data;
  } finally { clearTimeout(timeout); }
}
// Restore only the viewer's state read. Each attempt must pass the gateway
// again. Never retry a write, an evidence request or a denied session.
const reconnectSeconds = [1, 3, 8];
function viewerFailure(error, attempt) {
  reset();
  const delay = reconnectSeconds[attempt];
  const temporary = [502, 503, 504].includes(error.status) ||
    error.name === "AbortError" || error instanceof TypeError;
  if (!temporary || !delay || document.hidden || !navigator.onLine) return;
  const expected = session;
  text("viewer-message", "Connection interrupted. Trying again in " + delay + (delay === 1 ? " second." : " seconds."));
  timer = setTimeout(() => {
    if (expected === session && !document.hidden && navigator.onLine) connectViewer(attempt + 1);
  }, delay * 1000);
}
async function poll(id, attempt = 0) {
  if (id !== session || !auth.authenticated) return;
  const started = clock();
  let reading = true;
  try {
    const data = await request("/api/state");
    reading = false;
    if (id !== session) return;
    const first = !latest, previous = latest;
    const settingsChanged = previous && data.settings_version !== previous.settings_version;
    const roomsMerged = settingsChanged && JSON.stringify(previous.room_aliases || {}) !== JSON.stringify(data.room_aliases || {});
    const archiveRecovered = previous?.history?.status === "degraded" && data.history?.status === "ok";
    // The viewer can withdraw photo access independently of the hub settings.
    const accessChanged = previous && (data.sources.length !== previous.sources.length ||
      data.sources.some((source, index) => {
        const prior = previous.sources[index];
        return source.id !== prior?.id || source.enabled !== prior.enabled || source.event_images !== prior.event_images;
      }));
    latest = data; received = started; disconnected = false;
    liveSignature = JSON.stringify(data.events || []);
    if (roomsMerged) clearPage();
    if (accessChanged || archiveRecovered) pageAnchor = null;
    if (accessChanged) {
      ++photoRevision;
      clearDirections?.(); clearDirections = null;
      el("morning-briefing").querySelectorAll(".direction-check").forEach(panel => panel.remove());
      closeGallery?.();
      el("morning-briefing").querySelectorAll(".review-photos").forEach(button => button.remove());
      closePreview();
      if (tailnetViewer) clearPage();
    }
    if (settingsChanged || archiveRecovered) {
      if (!el("overnight").hidden) loadNight();
      if (settingsChanged) { closePreview(); closeGallery?.(); }
      if (!el("settings").hidden) {
        for (const checkbox of el("editor").querySelectorAll('input[name="event_images"]')) {
          checkbox.parentElement.lastChild.textContent = stillsCaption();
        }
      }
    }
    if (first) { showRoute(); el("key").value = ""; text("pair-message", ""); }
    render();
  } catch (error) {
    if (id !== session) return;
    if (tailnetViewer) {
      if (reading) viewerFailure(error, attempt);
      else reset();
      return;
    }
    if (error.status === 401 || error.status === 403 || !latest) {
      reset();
      text("pair-message", error.status === 401 || error.status === 403
        ? "Your session has ended. Unlock the dashboard to continue." : "Could not reach the hub. Check the connection and refresh.");
      return;
    }
    disconnected = true; render();
  }
  // Reading history needs fewer round trips. Check the grant again on every request.
  const reviewing = tailnetViewer && el("overview").hidden;
  if (id === session) timer = setTimeout(() => poll(id), reviewing ? 2500 : 450);
}
function updateAccess() {
  const browserSupports = window.isSecureContext && !!window.PublicKeyCredential && !!navigator.credentials;
  const supported = auth.passkey_supported && browserSupports;
  const alternate = location.protocol === "http:" && ["127.0.0.1", "[::1]"].includes(location.hostname);
  el("passkey-login").hidden = !(supported && auth.passkey_registered);
  el("open-key").classList.toggle("primary", el("passkey-login").hidden);
  el("register-passkey").hidden = !(supported && auth.can_register);
  el("pair-address").hidden = el("setup-address").hidden = !alternate;
  if (alternate) {
    const url = new URL(location.href);
    url.hostname = "localhost";
    el("pair-address").firstElementChild.href = url.href;
    url.hash = "settings";
    el("setup-address").href = url.href;
  }
  let help;
  if (alternate) help = "Use the localhost address for passkeys. Open it, choose your viewer key file once, then add a passkey.";
  else if (!supported) help = "Passkeys are unavailable in this browser or on this hub. Use the viewer key to sign in.";
  else if (!auth.can_register) help = "To add another passkey, lock the dashboard and unlock it with the viewer key.";
  else if (auth.passkey_registered) help = "A passkey is set up. You can add another for this dashboard.";
  else help = "Add a passkey to unlock this dashboard with your device next time.";
  if (!bindingSaved) help += " Allow browser storage to stay unlocked after refreshing.";
  text("access-help", help);
}
function setAuthBusy(value) {
  authBusy = value;
  for (const id of ["open-key", "passkey-login", "register-passkey"]) el(id).disabled = value;
  el("unlock-form").querySelector("button").disabled = value;
}
let pendingLock = false;
try { pendingLock = !tailnetViewer && sessionStorage.getItem(pendingLockKey) === "1"; } catch { /* Storage is optional. */ }
function setPendingLock(value) {
  pendingLock = value;
  try {
    if (value) sessionStorage.setItem(pendingLockKey, "1"); else sessionStorage.removeItem(pendingLockKey);
  } catch { /* Use the in-memory flag until the connection returns. */ }
}
async function lockDashboard() {
  reset();
  setPendingLock(true); setAuthBusy(true);
  text("pair-message", "Locking dashboard…");
  try {
    await request("/api/session/logout", "POST", {});
    setPendingLock(false);
    text("pair-message", "Dashboard locked.");
  } catch {
    text("pair-message", "Reconnect to finish locking the dashboard, then refresh.");
  } finally {
    setAuthBusy(pendingLock);
    if (!pendingLock) el("open-key").focus();
  }
}
function connectViewer(attempt = 0) {
  if (document.hidden || auth.authenticated) return;
  clearTimeout(timer);
  text("viewer-message", "Connecting to the dashboard…");
  el("viewer-retry").hidden = true;
  show("viewer-status");
  auth = {authenticated: true};
  return poll(++session, attempt);
}
async function restoreSession() {
  if (tailnetViewer) return connectViewer();
  if (pendingLock) { await lockDashboard(); return; }
  const id = ++session;
  setAuthBusy(true);
  try {
    const state = await request("/api/session");
    if (id !== session) return;
    auth = state; updateAccess();
    if (state.authenticated) await poll(id);
    else show("pair");
  } catch {
    if (id !== session) return;
    reset(); text("pair-message", "Could not reach the hub. Check the connection and refresh.");
  } finally {
    if (!pendingLock) setAuthBusy(false);
  }
}
el("unlock-form").addEventListener("submit", async event => {
  event.preventDefault();
  const value = el("key").value.trim();
  if (!value || authBusy) return;
  const id = ++session;
  setAuthBusy(true); el("key").value = "";
  text("pair-message", "Connecting…");
  try {
    const state = await request("/api/session", "POST", {}, false, value);
    if (id !== session) return;
    auth = state; updateAccess(); await poll(id);
  } catch (error) {
    if (id === session) text("pair-message", error.status === 401
      ? "Check the dashboard key and try again." : "Could not unlock the dashboard. Check the connection and try again.");
  } finally { if (!pendingLock) setAuthBusy(false); }
});
el("open-key").addEventListener("click", () => el("key-file").click());
function decodeBuffer(value) {
  return Uint8Array.from(atob(value.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
}
function encodeBuffer(buffer) {
  let data = "";
  for (const byte of new Uint8Array(buffer)) data += String.fromCharCode(byte);
  return btoa(data).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function publicKeyOptions(json, register) {
  if (register && PublicKeyCredential.parseCreationOptionsFromJSON) return PublicKeyCredential.parseCreationOptionsFromJSON(json);
  if (!register && PublicKeyCredential.parseRequestOptionsFromJSON) return PublicKeyCredential.parseRequestOptionsFromJSON(json);
  const options = {...json, challenge: decodeBuffer(json.challenge)};
  if (json.user) options.user = {...json.user, id: decodeBuffer(json.user.id)};
  for (const name of ["allowCredentials", "excludeCredentials"]) {
    if (json[name]) options[name] = json[name].map(item => ({...item, id: decodeBuffer(item.id)}));
  }
  return options;
}
function credentialJSON(credential) {
  if (credential.toJSON) return credential.toJSON();
  const response = {clientDataJSON: encodeBuffer(credential.response.clientDataJSON)};
  for (const name of ["attestationObject", "authenticatorData", "signature", "userHandle"]) {
    if (credential.response[name]) response[name] = encodeBuffer(credential.response[name]);
  }
  if (credential.response.getTransports) response.transports = credential.response.getTransports();
  return {id: credential.id, rawId: encodeBuffer(credential.rawId), type: credential.type,
    response, clientExtensionResults: credential.getClientExtensionResults()};
}
async function usePasskey(register) {
  if (authBusy) return;
  const id = session, target = register ? "passkey-message" : "pair-message";
  const path = "/api/passkeys/" + (register ? "register" : "login");
  setAuthBusy(true);
  const prompt = new AbortController();
  passkeyPrompt = prompt;
  text(target, "Follow your browser’s passkey prompt.");
  try {
    const {challenge_id, publicKey} = await request(path + "/options", "POST", {});
    if (id !== session) return;
    const options = {publicKey: publicKeyOptions(publicKey, register), signal: prompt.signal};
    const credential = register ? await navigator.credentials.create(options) : await navigator.credentials.get(options);
    if (!credential || id !== session) return;
    const state = await request(path + "/verify", "POST", {challenge_id, credential: credentialJSON(credential)});
    if (id !== session) return;
    auth = state; updateAccess();
    if (register) text(target, "Passkey added. You can use it next time you unlock this address.");
    else await poll(++session);
  } catch (error) {
    if (id !== session) return;
    if (error.name === "NotAllowedError" || error.name === "AbortError") text(target, "Passkey prompt dismissed or timed out.");
    else if (error.name === "InvalidStateError") text(target, "This device already has a passkey for this dashboard.");
    else if (register && [401,403].includes(error.status)) text(target, "Lock the dashboard and unlock it with the viewer key before adding a passkey.");
    else text(target, "Passkey verification did not finish. Try again or unlock with the viewer key.");
  } finally {
    if (passkeyPrompt === prompt) passkeyPrompt = null;
    if (!pendingLock) setAuthBusy(false);
  }
}
el("passkey-login").addEventListener("click", () => usePasskey(false));
el("register-passkey").addEventListener("click", () => usePasskey(true));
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
if (tailnetViewer) el("viewer-retry").addEventListener("click", restoreSession);
else el("lock").addEventListener("click", lockDashboard);
window.addEventListener("pagehide", reset);
window.addEventListener("pageshow", restoreSession);
window.addEventListener("online", () => { if (pendingLock || !latest) restoreSession(); });
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { clearDirections?.(); closeGallery?.(); }
  if (tailnetViewer) {
    if (document.hidden) reset();
    else restoreSession();
    return;
  }
  if (document.hidden) closePreview();
  else render();
});
window.addEventListener("offline", () => {
  if (tailnetViewer) { reset(); return; }
  disconnected = true; render();
});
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
function stillsCaption() {
  return latest.history?.persistent ? "Save event stills on this hub for up to " + (latest.history.photo_retention_days ?? 15) + " days"
    : "Keep event stills in memory for this session";
}
function draftRooms() {
  return [...el("room-editor").querySelectorAll("input")].map(input => [input.dataset.roomId, input.value.trim()]);
}
function updateAssignments() {
  const rooms = draftRooms();
  for (const select of el("editor").querySelectorAll('select[name="room"]')) {
    const previous = select.value;
    select.replaceChildren(new Option("Choose a room", ""), ...rooms.map(([id, name]) => new Option(name || "New room", id)));
    select.value = rooms.some(([id]) => id === previous) ? previous : "";
  }
  const known = knownRoomIds();
  const mergeRooms = rooms.filter(([id]) => known.has(id));
  el("merge-rooms").hidden = !latest.room_aliases || mergeRooms.length < 2;
  for (const id of ["merge-from", "merge-into"]) {
    const select = el(id), previous = select.value;
    select.replaceChildren(new Option("Choose a room", ""), ...mergeRooms.map(([id, name]) => new Option(name, id)));
    select.value = mergeRooms.some(([id]) => id === previous) ? previous : "";
  }
  updateMergeSummary();
}
function pendingRoomMerge() {
  if (el("merge-rooms").hidden || !el("merge-rooms").open) return null;
  const from = el("merge-from").value, into = el("merge-into").value;
  return from || into ? {from, into} : null;
}
function validRoomMerge(merge) {
  return merge?.from && merge.into && merge.from !== merge.into;
}
function updateMergeSummary() {
  const merge = pendingRoomMerge(), ready = validRoomMerge(merge);
  text("save-settings", ready ? "Merge rooms and save settings" : "Save settings");
  if (!ready) {
    text("merge-summary", merge ? "Choose two different rooms." : "Combine names for the same physical room.");
    return;
  }
  const names = new Map(draftRooms());
  text("merge-summary", "Events and devices from “" + names.get(merge.from) + "” will appear under “"
     + names.get(merge.into) + "”. The archive keeps the saved events and stills.");
}
function roomNameField(id, name) {
  const row = element("div", "", "room-name");
  field(row, "room-name", name ? "Rename " + name : "New room name", name);
  const input = row.querySelector("input");
  input.dataset.roomId = id;
  if (!name) {
    const remove = element("button", "Cancel adding");
    remove.type = "button";
    remove.addEventListener("click", () => {
      row.remove();
      updateAssignments();
      el("add-room").focus();
    });
    row.append(remove);
  }
  el("room-editor").append(row);
  return input;
}
function edit() {
  editorVersion = latest.settings_version;
  el("room-editor").replaceChildren();
  el("merge-rooms").open = false;
  for (const id of ["merge-from", "merge-into"]) el(id).replaceChildren();
  const rooms = Array.from(knownRoomIds(), id => [id, roomLabel(id)]).sort((a,b) => a[1].localeCompare(b[1]));
  for (const [id, name] of rooms) roomNameField(id, name);
  el("editor").replaceChildren();
  for (const source of latest.sources) {
    const group = document.createElement("fieldset"), fields = element("div", "", "fields");
    group.dataset.id = source.id;
    group.append(element("legend", source.label), fields);
    field(fields, "label", "Device name", source.label);
    const assignment = element("label", "Room assignment");
    const select = document.createElement("select");
    select.name = "room";
    select.required = true;
    for (const [id, name] of rooms) select.add(new Option(name, id));
    select.value = roomId(source.room);
    assignment.append(select);
    fields.append(assignment);
    field(group, "enabled", "Include in pilot", source.enabled, "checkbox");
    if ("event_images" in source) field(group, "event_images", stillsCaption(), source.event_images, "checkbox");
    el("editor").append(group);
  }
  updateAssignments();
  text("notice", ""); text("passkey-message", ""); updateAccess(); show("settings");
}
if (!tailnetViewer) el("settings-open").addEventListener("click", edit);
el("room-editor").addEventListener("input", updateAssignments);
for (const id of ["merge-from", "merge-into"]) el(id).addEventListener("change", updateMergeSummary);
el("merge-rooms").addEventListener("toggle", () => {
  if (!el("merge-rooms").open) {
    el("merge-from").value = el("merge-into").value = "";
  }
  updateMergeSummary();
});
el("add-room").addEventListener("click", () => {
  const input = roomNameField(crypto.randomUUID(), "");
  updateAssignments();
  input.focus();
});
el("cancel").addEventListener("click", () => {
  text("notice", "");
  if (location.hash === "#settings") location.hash = "overview";
  else { show("overview"); render(); }
});
el("settings-form").addEventListener("submit", async event => {
  event.preventDefault();
  const merge = pendingRoomMerge();
  if (merge && !validRoomMerge(merge)) {
    text("notice", "Choose two different rooms to merge, or close Merge rooms to save your other settings.");
    el(merge.from ? "merge-into" : "merge-from").focus();
    return;
  }
  const id = session;
  const sources = [...el("editor").children].map(group => ({
    id: group.dataset.id, label: group.elements.label.value.trim(),
    room: group.elements.room.value, enabled: group.elements.enabled.checked,
    ...(group.elements.event_images ? {event_images: group.elements.event_images.checked} : {})
  }));
  const button = event.submitter || el("settings-form").querySelector("button");
  button.disabled = true;
  try {
    const started = clock();
    const rooms = Object.fromEntries(draftRooms());
    const data = await request("/api/settings", "POST", {sources, rooms, version: editorVersion,
      ...(merge ? {merge_room: merge} : {})});
    if (id !== session) return;
    clearTimeout(timer); ++session;
    latest = data; received = started; disconnected = false;
    if (merge) clearPage();
    show("overview"); render();
    text("notice", merge ? "Rooms merged. Their events now appear together in the timeline." : "Device settings saved.");
    poll(session);
  } catch (error) {
    if (id !== session) return;
    text("notice", error.status === 409 ? "Settings changed in another browser. Go back and reopen Device settings to review them." :
      error.status === 400 ? "Give each room a distinct name and check each device assignment." : "Could not confirm the save. Check the connection and reopen settings.");
  } finally { button.disabled = false; }
});
