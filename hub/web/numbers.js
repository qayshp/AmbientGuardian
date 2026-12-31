"use strict";

// The original briefing and download stay usable even when this optional
// comparison cannot load. No private data in URLs beyond the ending date.
function movementHistory(el, node, request, editor) {
  const history = el("numbers-history"), content = el("numbers-content");
  if (!history || !content) return null;
  const endpoint = "/api/nightly-numbers";
  const metrics = [["periods", "Periods"], ["spacing", "Spacing"], ["gap", "Longest gap"]];
  const reasons = {
    unmeasured: "No comparable camera checks", coverage: "Too few scene checks",
    interrupted: "Camera checks interrupted", motion: "No recorded movement",
    unmatched: "Events and saved report differ", layout: "Before verified placement",
    clock: "Clock change"
  };
  const dateFormat = new Intl.DateTimeFormat("en-US", {month: "short", day: "numeric", year: "numeric", timeZone: "UTC"});
  const stamp = date => dateFormat.format(new Date(date));
  const amount = (key, value) => Number.isFinite(value) ? value + (key === "periods" ? "" : " min") : "—";
  const note = words => node("p", words, "brief-note");
  const nights = count => count === 1 ? "1 night" : count + " nights";
  const button = (label, run, cls) => {
    const item = node("button", label, cls);
    item.type = "button";
    item.addEventListener("click", run);
    return item;
  };
  const message = words => {
    const text = node("p", words, "numbers-message");
    text.setAttribute("role", "status");
    return text;
  };
  function table(labels, title) {
    const grid = node("table", "", "numbers-table");
    grid.setAttribute("aria-label", title);
    const header = grid.createTHead().insertRow();
    for (const label of labels) {
      const cell = node("th", label);
      cell.scope = "col";
      header.append(cell);
    }
    grid.createTBody();
    return grid;
  }

  function comparison(data) {
    const view = node("div", "", "numbers-comparison");
    const c = data.comparison, row = c?.selected;
    if (data.delayed) view.append(note("A nightly update is delayed. Earlier numbers are still available."));
    if (data.status === "paused") {
      view.append(note("The camera setup or measurement rule changed. Comparisons are paused until you start a new reference."));
      return view;
    }
    if (!c) return view;
    const fixed = c.referenceDates.length === c.required;
    const heading = fixed ? "Movement over time" :
      "Building the reference · " + c.referenceDates.length + " of " + c.required + " qualifying nights";
    view.append(node("strong", heading));
    if (!fixed) {
      const meter = node("progress", "", "numbers-progress");
      meter.max = c.required;
      meter.value = c.referenceDates.length;
      meter.setAttribute("max", c.required);
      meter.setAttribute("value", c.referenceDates.length);
      meter.setAttribute("aria-label", c.referenceDates.length + " of " + c.required + " qualifying nights");
      view.append(meter);
      const excluded = Array.isArray(c.excluded) ? c.excluded.filter(item =>
        item && typeof item.date === "string" && Object.hasOwn(reasons, item.quality)) : [];
      if (excluded.length) {
        view.append(node("p", "Left out of the last 7 nights: " + excluded.map(item =>
          stamp(item.date) + " · " + reasons[item.quality].toLowerCase()).join("; ") +
          ". Incomplete nights stay out of the reference.", "numbers-excluded"));
      }
    }
    if (!row) view.append(note("No compact record for this morning."));
    else if (row.quality !== "ok") {
      view.append(note((reasons[row.quality] || "Incomplete night") + ". This night is left out of both comparisons."));
    } else if (fixed && !c.referenceDates.includes(c.date)) {
      const base = c.reference.periods, count = row.periods;
      const recent = c.recent.periods.median;
      let words = count + (count === 1 ? " movement period" : " movement periods") + " after midnight. ";
      if (recent > base.high || recent < base.low) {
        const span = c.recentN === 7 ? "the last 7 nights" : c.recentN + " of the last 7 nights";
        words += "Across " + span + ", the median was " + recent +
          (recent > base.high ? ", up from " : ", down from ") + base.median + " in the fixed reference.";
      } else {
        words += "The fixed median is " + base.median + ".";
      }
      view.append(node("p", words, "numbers-lead"));
    }
    // Show a comparison table only when at least one median is available.
    // While the reference is building, an empty Fixed 14 column is omitted.
    const periods = fixed ? [c.recent, c.reference] : [c.recent];
    const hasTable = metrics.some(([key]) => periods.some(period => Number.isFinite(period?.[key]?.median)));
    if (hasTable) {
      const labels = fixed ? ["Motion", "This night", "Recent 7", "Fixed 14"] : ["Motion", "This night", "Recent 7"];
      const grid = table(labels, "Movement on " + stamp(c.date) + (fixed ? " and nightly medians" : ", recent medians and reference progress"));
      for (const [key, label] of metrics) {
        const tr = grid.tBodies[0].insertRow();
        const cell = node("th", label);
        cell.scope = "row";
        tr.append(cell);
        tr.insertCell().textContent = amount(key, row?.[key]);
        for (const period of periods) {
          const stat = period[key], td = tr.insertCell();
          td.textContent = amount(key, stat.median);
          if (stat.n) td.append(node("small", nights(stat.n)));
        }
      }
      view.append(grid, note(fixed ? "Recent and fixed columns show medians. Each night counts once." :
        "Recent column shows medians. Each night counts once; the fixed reference is still building."));
    }
    const details = node("details", "", "numbers-explain");
    details.append(node("summary", "How these nights compare"));
    details.append(note("A new period begins after 15 minutes without motion. Periods count starts from midnight to 7 AM. " +
      "Spacing is the median time between those starts. The longest gap runs from one period’s last movement to the next period’s first, from 10 PM to 7 AM."));
    details.append(note("Recent 7 uses up to seven calendar dates ending " + stamp(c.date) + ". " +
      nights(c.recentN) + " qualified outside the reference." + (c.overlap ? " " + nights(c.overlap) + " already in the reference stayed out." : "") +
      " Each median needs at least " + c.minimum + " nights with that measurement. A dash means insufficient evidence."));
    details.append(note("The first 14 qualifying nights stay fixed until you start again. Each needs recorded movement and enough scene checks from all three rooms. " +
      "Person detection can be limited in the dark. Nights with coverage gaps or unknown coverage, interruptions, a changed layout or a clock change stay out."));
    if (fixed) {
      for (const [key, label] of metrics) {
        const {low, high} = c.reference[key];
        if (Number.isFinite(low)) details.append(note(label + " in the middle half of the reference nights " +
          (low === high ? "stayed at " : "ranged from " + low + " to ") + amount(key, high) + "."));
      }
    }
    if (c.referenceDates.length) details.append(note("Reference mornings include " + c.referenceDates.map(stamp).join(", ") + "."));
    details.append(note("These numbers describe recorded movement. They cannot establish sleep, waking or bathroom visits."));
    view.append(details);
    return view;
  }

  let active = false, revision, acknowledged, writing = false, reportTicket = 0, historyTicket = 0, target, date;
  function closeReport() {
    ++reportTicket;
    target?.remove();
    target = date = null;
  }
  async function refreshReport() {
    if (!target?.isConnected) return;
    const ticket = ++reportTicket;
    target.replaceChildren();
    target.hidden = true;
    if (!active) return;
    try {
      const snapshot = await request(endpoint + "/" + date);
      if (ticket !== reportTicket || !active || !target?.isConnected) return;
      if (snapshot.comparison && snapshot.comparison.date !== date) return;
      const block = comparison(snapshot);
      if (!block.childElementCount) return;
      target.replaceChildren(block);
      target.hidden = false;
    } catch (error) {
      if (ticket !== reportTicket || !active || !target?.isConnected || [401,403,404].includes(error.status)) return;
      target.replaceChildren(note("The movement comparison is temporarily unavailable."));
      target.hidden = false;
    }
  }

  function controls(data) {
    const section = node("details", "", "numbers-control");
    const actions = node("div", "", "numbers-actions");
    const reset = data.status === "cleared";
    section.append(node("summary", reset ? "Start collecting again" : "Manage nightly numbers"),
      note("These choices apply to the whole hub. Camera settings, events, photos, corrections and saved reports stay unchanged."), actions);
    function preview(action) {
      const clear = action === "clear";
      const range = data.count ? " from " + stamp(data.first) + " to " + stamp(data.last) : "";
      const copy = clear
        ? "Clear " + nights(data.count) + range + " and the fixed reference? This cannot be undone. New numbers will stop until you restart."
        : "Use the next complete night to begin a new reference? Older numbers stay available. They won’t be reused for comparisons.";
      const cancel = button("Cancel", () => { menu(); actions.querySelector("button").focus(); });
      const confirm = button(clear ? "Clear numbers and stop" : "Start new reference", async () => {
        if (!actions.isConnected || !history.open || !active) return;
        const ticket = ++historyTicket;
        actions.replaceChildren(message("Saving…"));
        writing = true;
        try {
          const updated = await request(endpoint, "POST", {action, revision: data.revision});
          if (ticket !== historyTicket || !active || !history.open) return;
          // Keep the last polled version separate. A render using an older
          // state response must not replace the next confirmation dialog.
          acknowledged = updated.revision;
          draw(updated, clear ? "Nightly numbers cleared. Collection is off." : "New reference starts with the night ending " + stamp(updated.started) + ".");
          refreshReport();
        } catch (error) {
          if (ticket !== historyTicket || !active || !history.open) return;
          const why = error.status === 409 ? "The preview changed or the three rooms need checking. Reload before trying again." :
            error.status === 403 ? "This device cannot make that change." : "Unable to verify the change. Reload to check before trying again.";
          content.replaceChildren(message(why), button("Reload numbers", () => load()));
        } finally {
          writing = false;
        }
      }, clear ? "numbers-clear" : "primary");
      actions.replaceChildren(node("p", copy), cancel, confirm);
      cancel.focus();
    }
    function menu() {
      actions.replaceChildren(button(reset ? "Resume…" : "New reference…", () => preview("restart")));
      if (!reset) actions.append(button("Clear and stop…", () => preview("clear"), "numbers-clear"));
    }
    menu();
    return section;
  }

  function draw(data, notice) {
    const children = [];
    if (notice) children.push(message(notice));
    if (data.status === "cleared") {
      if (!notice) children.push(note("Collection is off. There are no compact nightly numbers."));
    } else {
      children.push(node("p", (data.count ? nights(data.count) + " saved from " + stamp(data.first) + " to " + stamp(data.last) + "." :
        "No numbers saved yet.") + (data.status === "active" ? " Reference collection begins with " + stamp(data.started) + "." : "")));
      if (data.shortened) children.push(note("Some older numbers have reached the storage limit. The current reference is protected."));
      if (data.count) {
        const form = node("form", "", "numbers-actions");
        const label = node("label", "Through morning");
        const input = node("input", "");
        Object.assign(input, {type: "date", value: data.through, required: true, min: data.first, max: data.last});
        label.append(input);
        form.append(label, node("button", "Show"));
        if (data.through !== data.last) form.append(button("Latest", () => load()));
        form.addEventListener("submit", event => { event.preventDefault(); load(input.value); });
        children.push(form);
      }
      const block = comparison(data);
      if (block.childElementCount) children.push(block);
      if (data.rows?.length) {
        const old = node("details", "", "numbers-records");
        old.append(node("summary", "See nightly values · " + nights(data.rows.length)));
        const rows = node("ol", "");
        for (const row of data.rows) {
          const item = node("li", "");
          const tag = row.epoch !== data.epoch ? "Earlier reference period" :
            data.comparison?.referenceDates.includes(row.date) ? "Fixed reference" : "";
          item.append(node("strong", stamp(row.date)));
          if (tag) item.append(node("span", tag));
          if (row.quality !== "ok") item.append(note(reasons[row.quality] + ". Left out of comparisons."));
          item.append(node("p", metrics.map(([k, label]) => label + " " + amount(k, row[k])).join(" · ")));
          rows.append(item);
        }
        old.append(rows);
        children.push(old);
      }
    }
    children.push(note("Compact numbers can outlast the year of detailed history while space allows. This view covers up to 31 calendar days at a time."));
    if (editor) children.push(controls(data));
    content.replaceChildren(...children);
  }

  async function load(day) {
    const ticket = ++historyTicket;
    content.replaceChildren(message("Reading nightly numbers…"));
    try {
      const data = await request(endpoint + (day ? "/" + day : ""));
      if (ticket === historyTicket && active && history.open) draw(data);
    } catch {
      if (ticket !== historyTicket || !active || !history.open) return;
      content.replaceChildren(message("Nightly numbers unavailable."), button("Try again", () => load()));
    }
  }
  history.addEventListener("toggle", () => {
    if (history.open && active) load();
    else { ++historyTicket; content.replaceChildren(); }
  });
  return {
    closeReport,
    hide() {
      active = false;
      revision = acknowledged = undefined;
      closeReport();
      ++historyTicket;
      history.hidden = true;
      history.open = false;
      content.replaceChildren();
    },
    sync(state, lost) {
      if (lost || state?.nightly_numbers !== true) {
        if (!active) return;
        active = false;
        history.hidden = true;
        history.open = false;
        ++historyTicket;
        content.replaceChildren();
        refreshReport();
      } else if (!writing && (!active || revision !== state.numbers_version)) {
        const alreadyShown = active && acknowledged && acknowledged === state.numbers_version;
        active = true;
        revision = state.numbers_version;
        acknowledged = undefined;
        history.hidden = false;
        if (alreadyShown) return;
        refreshReport();
        if (history.open) load();
      }
    },
    report(brief, ending) {
      closeReport();
      target = node("div", "", "numbers-summary");
      target.hidden = true;
      date = ending;
      const story = brief.querySelector(".brief-story");
      const anchor = story?.querySelector(".movement-spacing") || story?.querySelector("p:not(.brief-replay)");
      if (anchor) anchor.after(target);
      else brief.append(target);
      refreshReport();
    }
  };
}
