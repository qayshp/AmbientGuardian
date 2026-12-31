"use strict";

// Display verified snapshots and any dated review as text, never as markup.
function morningBriefing(report, saveCorrection = null, showPhotos = null, saveOuting = null, direction = null,
                         saveDirections = null) {
  const {date, total, rooms, hours, groups, fineGroups, passage, bathroom} = report;
  const fragment = document.createDocumentFragment();
  const node = (tag, content, css) => {
    const item = document.createElement(tag);
    if (css) item.className = css;
    if (content) item.textContent = content;
    return item;
  };
  const number = count => count.toLocaleString("en-US");
  const records = row => number(row.total) + (row.total === 1 ? " record" : " records");
  const note = value => node("p", value, "brief-note");
  const title = value => node("h3", value);
  const section = name => {
    const block = node("section", "", "brief-section");
    block.append(title(name));
    fragment.append(block);
    return block;
  };
  function fold(label, extra, css) {
    const box = node("details", "", css);
    const heading = node("summary");
    const content = node("span", label);
    if (extra) content.append(node("small", extra));
    heading.append(content);
    box.append(heading);
    return box;
  }
  // Preserve the host's wall times. Repeated hours on a clock-change night
  // keep their explicit offset even when the phone is in another time zone.
  function clock(value, precise = false) {
    const [time, offset] = value.split(" ");
    const [h, m, s] = time.split(":");
    return (+h % 12 || 12) + ":" + m + (precise && s ? ":" + s : "") +
      (+h < 12 ? " AM" : " PM") + (offset ? " " + offset : "");
  }
  const short = value => value.replace(/(\d+:\d\d):\d\d ([AP]M)/g, "$1 $2");
  const signals = [
    ["person", "Person detections"], ["motion", "Motion events"],
    ["up", "View brightened"], ["down", "View dimmed"]
  ];
  function counts(row) {
    const dl = node("dl", "", "brief-counts");
    for (const [key, label] of signals) {
      const item = node("div");
      item.append(node("dt", label), node("dd", number(row[key])));
      dl.append(item);
    }
    return dl;
  }
  function names(rows) {
    if (rows.length > 3) return number(rows.length) + " rooms";
    return new Intl.ListFormat("en", {type: "conjunction"}).format(rows.map(row => row.label));
  }
  const day = new Date(date).toLocaleDateString("en-US", {weekday: "long", timeZone: "UTC"});
  const period = node("div", "", "brief-period");
  period.append(node("strong", day + " morning"), node("span", "10 PM to 7 AM · Hub time"));
  fragment.append(period);

  const caution = node("div", "", "brief-caution");
  // A dark scene can still report motion and light.
  const interrupted = gap => ["No checks measured.", "No usable person checks or scene replies.",
    "Incomplete sampling schedule.", "Camera session or timing changed.",
    "Person checks available. No scene replies."].includes(gap.reason);
  if (report.storageProblem) caution.append(node("strong", "Storage problem"), node("p", "Some records may be missing."));
  if (bathroom) {
    const {gaps, rooms} = bathroom;
    const gapLine = gap => clock(gap.first) + " – " + clock(gap.last) + ". " + gap.reason;
    caution.append(node("strong", gaps.length ? "Camera coverage gaps" : "No gaps flagged in camera checks"));
    // Prefer a material data loss over noisy, brief low-contrast flags.
    const preview = new Map();
    for (const [i, room] of rooms.entries()) {
      const candidates = gaps.filter(gap => gap.index === i + 1);
      const loss = candidates.filter(interrupted);
      const first = report.story ?
        (loss.length ? loss : candidates).sort((a, b) => (b.until-b.from) - (a.until-a.from))[0] : candidates[0];
      if (!first) continue;
      const line = gapLine(first);
      if (!preview.has(line)) preview.set(line, []);
      preview.get(line).push(room);
    }
    if (report.story) caution.append(node("p", report.story.coverage));
    for (const [line, group] of preview) caution.append(node("p", names(group) + " · " + line));
    if (gaps.some(gap => gap.reason === "No checks measured.")) {
      caution.append(note("A dashboard restart can erase earlier checks while leaving events intact. " +
        "The missing interval does not tell us how long a camera was offline."));
    }
    if (!gaps.length && !report.story) caution.append(node("p", "Cameras can miss activity between checks."));
    const details = fold(gaps.length ? "All gaps (" + number(gaps.length) + ") and camera checks" : "Camera checks by room");
    for (const [i, room] of rooms.entries()) {
      details.append(node("strong", room.label),
        node("p", room.total ? number(room.person) + " of " + number(room.total) + " person checks usable · " +
          number(room.scene) + (room.scene === 1 ? " scene reply" : " scene replies") : "No check data available."));
      for (const gap of gaps) {
        if (gap.index === i + 1) details.append(node("p", gapLine(gap)));
      }
    }
    caution.append(details);
  } else {
    caution.append(node("strong", "Coverage unknown"),
      node("p", "Cameras may have missed activity. This report can’t identify gaps."));
  }
  fragment.append(caution);

  const week = validWeek(report.week) ? report.week : null;
  const activityReview = validPassageReview(report.passageActivity, week?.rows[0]) ? report.passageActivity : null;
  // Matched rows can appear in two sections. They share one saved value and revision.
  const answers = {bathroom: "Likely bathroom", elsewhere: "Another destination",
    incorrect: "Incorrect detection", uncertain: "Uncertain"};
  const validTag = value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
  let tripView;
  const reviews = report.outingReviews;
  const assessments = activityReview && Array.isArray(reviews?.items) && reviews.items.every(x =>
    validTag(x?.id) && validTag(x.version) && (x.assessment === null || Object.hasOwn(answers, x.assessment)) &&
    Array.isArray(x.refs) && x.refs.every(key => /^(trip|passage|motion)\d+$/.test(key))) ? reviews.items : [];
  const controls = new Map();
  const assessmentSummary = node("div", "", "outing-tally");
  if (report.outingUnavailable || reviews?.unmatched) {
    fragment.append(note(report.outingUnavailable ? "Outing reviews are unavailable. Original estimates are still shown." :
      "Earlier reviews no longer match the saved evidence. They are left out of these counts."));
  }
  function tally() {
    tripView?.refresh();
    const done = assessments.filter(item => item.assessment);
    if (!done.length) {
      assessmentSummary.hidden = !saveOuting;
      assessmentSummary.textContent = tripView ?
        "Use Bathroom trip history to review individual trips. The original estimate stays visible." :
        "Open a pair to add your own review. The original estimate stays visible.";
      return;
    }
    assessmentSummary.hidden = false;
    const parts = [];
    for (const [key, label] of Object.entries(answers)) {
      const count = done.filter(item => item.assessment === key).length;
      if (count) parts.push(label + " " + count);
    }
    assessmentSummary.replaceChildren(node("strong", "Caregiver review · " + done.length + " of " +
      assessments.length + " reviewed"), node("p", parts.join(" · ")),
      note("These labels are separate from the camera estimate. The same pair counts once."));
  }
  function outingForm(detail, ref) {
    const item = assessments.find(x => x.refs.includes(ref));
    if (!item || (!saveOuting && !item.assessment)) return;
    const box = node("div", "", "outing-review");
    const badge = node("small", "", "outing-label");
    const status = node("div", "", "sub");
    status.setAttribute("role", "status");
    const summary = detail.querySelector("summary span");
    summary?.append(badge);
    detail.append(box);
    const peers = controls.get(item.id) || [];
    controls.set(item.id, peers);
    const input = node("select");
    const save = node("button", "Save review", "primary");
    const clear = node("button", "Clear review");
    save.type = clear.type = "button";
    const update = (message = "", busy = false) => {
      badge.hidden = !item.assessment;
      badge.textContent = item.assessment ? "Caregiver · " + answers[item.assessment] : "";
      if (!saveOuting) return;
      input.disabled = busy;
      save.disabled = busy || !input.value || input.value === item.assessment;
      clear.hidden = !item.assessment;
      clear.disabled = busy;
      status.textContent = message;
    };
    update();
    if (!saveOuting) return;
    const legend = node("label", "Your assessment");
    for (const [value, label] of [["", "Choose a review"], ...Object.entries(answers)]) {
      const option = node("option", label);
      option.value = value;
      input.append(option);
    }
    legend.append(input);
    box.append(legend, save, clear, status);
    const refresh = (message, busy, sync) => {
      if (sync) input.value = item.assessment || "";
      update(message, busy);
    };
    peers.push(refresh);
    refresh("", false, true);
    input.onchange = () => {
      for (const apply of peers) if (apply !== refresh) apply("", false, true);
      update();
    };
    async function submit(assessment) {
      if (input.disabled) return;
      for (const apply of peers) apply("Saving…", true);
      try {
        const changed = await saveOuting({date, outing: item.id, version: item.version, assessment});
        if (changed?.id !== item.id || changed?.original !== item.original || !validTag(changed.version) ||
            changed.assessment !== assessment) throw new Error();
        Object.assign(item, {version: changed.version, assessment});
        tally();
        for (const apply of peers) apply(assessment ? "Review saved. Original unchanged." : "Review cleared.", false, true);
      } catch (error) {
        const conflict = error.status === 409, denied = [401, 403, 404].includes(error.status);
        const message = conflict ? "This review or its evidence changed. Reopen the report before editing." :
          denied ? "Review access is unavailable. Reopen the report." :
            "Save could not be verified. Reopen the report to check.";
        for (const apply of peers) apply(message, conflict || denied);
      }
    }
    save.onclick = () => { if (input.value) submit(input.value); };
    clear.onclick = () => submit(null);
  }
  const fields = [["bedtime", "Bedtime"], ["arrival", "Bedroom arrival"], ["start", "Morning start"]];
  // Older hubs supply only bedtime and morning start. Keep their two-field save format.
  const legacyFields = fields.filter(([key]) => key !== "arrival");
  const fieldsFor = routine => routine.arrival ? fields : legacyFields;
  const refreshCorrections = [];
  const shortDate = new Intl.DateTimeFormat("en-US", {month: "short", day: "numeric", timeZone: "UTC"});
  if (report.correctionUnavailable) {
    fragment.append(note("Caregiver corrections are unavailable. Showing the original estimates."));
  }
  const selected = week && estimateFor(week.rows[0]);
  if (selected) {
    const block = section("Estimated routine");
    block.classList.add("brief-routine");
    const times = node("dl", "", selected.arrival ? "routine-times with-arrival" : "routine-times");
    const evidence = fold("How these times were estimated", "", "routine-evidence");
    for (const [key, label] of fieldsFor(selected)) {
      const pair = node("div");
      pair.append(node("dt", label), node("dd", selected[key].time || "Unknown", "routine-" + key));
      times.append(pair);
      evidence.append(node("strong", label), node("p", selected[key].reason, "routine-" + key + "-reason"));
    }
    block.append(times);
    correctionPanel(block, week.rows[0]);
    const meaning = selected.arrival ?
      "Bedtime reflects when activity settled down, even in another room. Bedroom arrival may be earlier or later." :
      "These estimates reflect changes in activity.";
    block.append(note(meaning + " Cameras cannot tell who moved or confirm sleep or waking."), evidence);
  }

  tripView = tripHistory();
  const activity = document.createDocumentFragment();
  if (report.story) narrative(report.story);
  else {
    showOriginal();
    if (activityReview) passageReview(activityReview);
    if (report.morningPassage) morningPassageReview(report.morningPassage);
    comparison(week);
  }

  function validPassageReview(data, row) {
    const valid = v => typeof v === "string" && v.length > 0;
    return row?.saved && row.state === "records" && !report.storageProblem &&
      data?.room === bathroom?.rooms[1]?.label && data?.other === bathroom?.rooms[2]?.label &&
      Array.isArray(data?.items) && data.items.length === row.passage?.count &&
      Array.isArray(row.passage?.pairs) && row.passage.pairs.every(valid) &&
      data.items.every(x => valid(x?.start) && valid(x.end) && valid(x.key) &&
        Array.isArray(x.edges) && Array.isArray(x.bursts) && x.bursts.every(valid)) &&
      data.items.filter(x => x.paired).length === row.passage.pairs.length &&
      Array.isArray(data.highlights) && data.highlights.every(x => valid(x?.key) &&
        Number.isSafeInteger(x.count) && valid(x.start) && valid(x.end));
  }

  function photoButton(parent, key, label, checkOther = false) {
    const images = report.stills?.[key];
    if (!showPhotos || !Array.isArray(images) || !images.length ||
        !images.every(e => /^[a-f0-9]{24}$/.test(e?.id) &&
          [e.time, e.room, e.type].every(s => typeof s === "string"))) return;
    const focus = checkOther ? images.findIndex(image => image.otherPerson === true) : -1;
    let caption = images.length === 1 ? "View photo" : "View " + images.length + " photos";
    if (focus >= 0) {
      caption = "Check " + images[focus].room + (images.length > 1 ? " first · " + images.length + " photos" : " photo");
    } else if (checkOther) {
      parent.append(note("The selected photos do not show the other camera’s detection."));
    }
    const button = node("button", caption, "review-photos");
    button.type = "button";
    button.setAttribute("aria-label", button.textContent + " · " + label);
    button.onclick = () => showPhotos(images, Math.max(0, focus));
    parent.append(button);
  }

  function outingCounts(row) {
    const data = row?.outings;
    const time = t => typeof t === "string" && /^(?:[1-9]|1[0-2]):[0-5]\d AM(?: [+-]\d{4})?$/.test(t);
    if (!data || !row.saved || row.state !== "records" || report.storageProblem ||
        !Array.isArray(data.starts) || !data.starts.every(time) || new Set(data.starts).size !== data.starts.length ||
        typeof data.continued !== "boolean" || typeof data.shared !== "boolean" ||
        !Number.isSafeInteger(data.partial) || data.partial < 0) return null;
    if (row.date !== date) return data;
    // Keep malformed or mixed-version context out of the selected counts.
    const patterns = activityReview?.patterns;
    if (!Array.isArray(patterns) || patterns.length !== data.starts.length + data.partial) return null;
    let n = 0;
    for (const p of patterns) {
      if (!activityReview.items.some(x => x.key === p?.key) || typeof p.prolonged !== "boolean" ||
          !Array.isArray(p.motion) || p.motion.length !== 2 ||
          !p.motion.every(edge => Array.isArray(edge) && edge.length === 2 && edge.every(time)) ||
          !Array.isArray(p.sightings) || p.sightings.length !== 2 || !p.sightings.some(time) ||
          ![...p.sightings, p.inPassage, p.elsewhere, p.atOrigin, p.trail].every(t => t === null || time(t))) return null;
      if (p.sightings.every(time)) {
        if (p.motion[0][0] !== data.starts[n]) return null;
        n++;
      }
    }
    return n === data.starts.length ? data : null;
  }

  function passageCount(row) {
    const data = outingCounts(row);
    if (!data) return "";
    const n = data.starts.length;
    return n ? n + " possible outing" + (n === 1 ? "" : "s") : "Outings unknown";
  }

  function tripHistory() {
    if (!week || !activityReview || !Array.isArray(report.tripHistory)) return null;
    const days = report.tripHistory;
    let current = days.find(r => r?.date === date);
    const valid = r => r && week.rows.some(w => w.saved && w.date === r.date) &&
      [r.total, r.likely, r.unreviewed, r.uncertain, r.patterns].every(n => Number.isInteger(n) && n >= 0) &&
      r.likely + r.unreviewed + r.uncertain <= r.total && [null, "left", "right"].includes(r.side) &&
      (!r.side || r.stale || ([r.checked, r.clearer, r.limited, r.returns].every(n => Number.isInteger(n) && n >= 0) &&
        r.returns <= r.clearer + r.limited && r.clearer + r.limited <= r.checked && r.checked <= r.patterns));
    const items = new Map(assessments.map(x => [x.id, x]));
    const labels = {both: "Toward and back", toward: "Toward · return unclear", limited: "Limited approach",
      limited_return: "Limited approach · movement back", return: "Only movement back", conflict: "Conflicting directions",
      unclear: "Direction unclear"};
    const matches = row => valid(row) && row.date === date &&
      (row.directionsAvailable ? validTag(row.version) : row.version == null && !row.side) &&
      Array.isArray(row.entries) && row.total === row.entries.length && new Set(row.entries.map(e => e?.id)).size === row.total &&
      row.entries.every(e => items.has(e?.id) && typeof e.start === "string" && typeof e.end === "string" &&
        (e.index === null || (Number.isInteger(e.index) && activityReview.patterns?.[e.index])) &&
        (e.direction == null || Object.hasOwn(labels, e.direction)));
    if (!days.every(valid) || !current || !matches(current) || current.unavailable ||
        current.total !== assessments.length) return null;

    const canSave = !!saveDirections && current.directionsAvailable;
    const block = section("Bathroom trip history");
    block.classList.add("trip-history");
    block.tabIndex = -1;
    const selected = node("div", "", "trip-current");
    const status = node("p", "", "trip-status");
    status.setAttribute("role", "status");
    const manage = node("div", "", "trip-manage");
    const list = fold("Review individual trips", "", "trip-list");
    const trend = fold("Compare nights", "", "trip-trend");
    const controls = new Map(), editors = new Map();
    const fullDate = new Intl.DateTimeFormat("en-US", {month: "short", day: "numeric", year: "numeric", timeZone: "UTC"});
    const format = value => shortDate.format(new Date(value));
    const likely = r => r.unavailable ? "Unavailable" : !r.total ? "No candidates" :
      (r.likely ? r.likely + " likely" : "None marked likely");
    const pending = r => !r.total || r.unavailable ? "" :
      r.unreviewed + " unreviewed · " + r.uncertain + " uncertain";
    const original = row => row.possible ? row.possible + " possible" : "Unknown";
    const approach = r => !r.directionsAvailable ? "Unavailable" : !r.side ? "Not saved" :
      r.stale ? "Evidence changed" : r.clearer + r.limited ? (r.clearer + r.limited) + " toward" : "Unclear";
    const stamp = r => !r.side || r.stale ? "" : r.clearer + r.limited ?
      [r.clearer && r.clearer + " clearer", r.limited && r.limited + " limited",
        r.returns ? r.returns + " with return" : "No clear return"].filter(Boolean).join(" · ") :
      "No approach was clear enough to count.";
    function overlap(parent, r, original) {
      if (!r.likely || r.unavailable) return;
      const parts = [];
      if (original.possible) parts.push(r.alsoOriginal + " of " + r.likely + " in the original estimate");
      if (r.side && !r.stale) parts.push(r.likelyChecked ?
        "Direction supported " + r.alsoToward + " of " + r.likelyChecked + " checked" :
        "None in the saved photo check");
      if (parts.length) parent.append(note("Trips you marked likely · " + parts.join(" · ")));
    }
    const line = (label, value, hint) => {
      const row = node("div");
      row.append(node("dt", label), node("dd", value));
      if (hint) row.lastChild.append(node("small", hint));
      return row;
    };
    const heading = node("strong", "", "trip-progress");
    block.append(selected, status, manage, note("The original covers 10 PM to 7 AM. Photo direction covers midnight to 7 AM. " +
      "Your review can include leads from either window. A trip shown twice counts once."));
    if (current.total) {
      list.append(note("Open a time to compare the evidence. Earlier reports and your review stay separate. " +
        "A direction toward the bathroom cannot confirm a visit."));
      block.append(list);
    }
    block.append(trend);
    const originalLabels = {Possible: "Possible bathroom trip", Excluded: "Excluded", Review: "Worth reviewing",
      Unresolved: "Unresolved", Pair: "Outside the original estimate"};
    for (const entry of current.entries) {
      const item = items.get(entry.id), pattern = activityReview.patterns?.[entry.index];
      const time = pattern ? pattern.motion[0][0] + " – " + pattern.motion[1][1] : entry.start + " – " + entry.end;
      const title = (entry.replay ? "Reconstructed · " : "") + originalLabels[item.original];
      const detail = fold(time, title, "trip-entry");
      const saved = node("p", "", "trip-verdict");
      controls.set(item.id, saved);
      if (pattern) editors.set(entry.index, detail);
      detail.append(saved);
      const notes = item.refs.find(ref => ref.startsWith("trip"));
      const reason = notes && report.story?.trips[Number(notes.slice(4))]?.note;
      if (notes && time !== entry.start + " – " + entry.end) {
        detail.append(note("Paired sightings at " + entry.start + " and " + entry.end + "."));
      }
      if (reason) detail.append(note(reason));
      if (pattern) {
        if (!pattern.sightings?.every(Boolean)) detail.append(note("Only one burst had a person detection."));
        if (pattern.elsewhere || pattern.atOrigin || pattern.inPassage) {
          const other = [[pattern.elsewhere, activityReview.other], [pattern.atOrigin, bathroom.rooms[0].label],
            [pattern.inPassage, activityReview.room]].filter(([t]) => t).map(([t, room]) => room + " at " + t);
          detail.append(note("Also detected during the pause in " + other.join(" and ") + "."));
        }
      }
      const photo = [...item.refs, pattern?.key].find(ref => report.stills?.[ref]?.length);
      if (photo) photoButton(detail, photo, time, item.original === "Excluded" || pattern?.elsewhere);
      outingForm(detail, item.refs[0]);
      list.append(detail);
    }
    function link(key, text) {
      const a = node("a", text);
      a.href = "#morning=" + key + "&trips";
      return a;
    }
    const grid = node("div", "", "trip-days");
    const nav = node("div", "", "trip-nav");
    trend.append(grid, nav, note("Choose a date to open that morning. A missing check or an unreviewed lead does not mean no trips."));
    const dates = report.morningDates || [];
    const older = dates.find(day => day < week.rows.at(-1).date);
    const later = dates.filter(day => day > date);
    const newer = later.find(day => Date.parse(day) <= Date.parse(date) + 7 * 86400000) || later.at(-1);
    if (older) nav.append(link(older, "Earlier · " + format(older)));
    if (newer) nav.append(link(newer, "Later · " + format(newer)));
    const caption = node("small", "", "trip-caption");
    list.querySelector("summary span").append(caption);
    const summary = node("small");
    trend.querySelector("summary span").append(summary);

    function refresh() {
      const marked = current.entries.filter(x => items.get(x.id).assessment === "bathroom");
      current.likely = marked.length;
      current.alsoOriginal = marked.filter(x => !x.replay && items.get(x.id).original === "Possible").length;
      current.likelyChecked = marked.filter(x => x.direction).length;
      current.alsoToward = marked.filter(x => ["both", "toward", "limited", "limited_return"].includes(x.direction)).length;
      current.uncertain = assessments.filter(x => x.assessment === "uncertain").length;
      current.unreviewed = assessments.filter(x => !x.assessment).length;
      const head = week.rows[0];
      const metrics = node("dl", "", "trip-metrics");
      metrics.append(line("Original", original(head)), line("Photo direction", approach(current), stamp(current)),
        line("Your review", likely(current), pending(current)));
      heading.textContent = fullDate.format(new Date(date)) + (head.coverage === "limited" ? " · Coverage gaps" : "");
      selected.replaceChildren(heading, metrics);
      overlap(selected, current, head);
      if (current.incomplete) selected.append(note("Some evidence could not be matched. Counts may be incomplete."));
      if (current.side && !current.stale) {
        selected.append(note("Bathroom on the " + current.side + " · " + current.checked + " of " +
          current.patterns + (current.patterns === 1 ? " sequence checked." : " sequences checked.") +
          (current.limited ? " Counts include limited approaches." : "")));
      } else if (current.stale) selected.append(note("Saved directions no longer match these events and are left out."));
      else if (!current.directionsAvailable) {
        selected.append(note("Saved directions are unavailable. You can still review individual trips."));
      } else if (canSave && report.directionChecks?.length) {
        selected.append(note("To add the photo estimate, check direction above and tap Save to history."));
      }
      caption.textContent = (current.total - current.unreviewed) + " of " + current.total + " reviewed";
      for (const entry of current.entries) {
        controls.get(entry.id).textContent = entry.direction ? "Saved direction · " + labels[entry.direction] :
          entry.index === null ? "Outside the direction check." :
            current.directionsAvailable ? "No matching direction saved." : "Saved directions unavailable.";
      }
      grid.replaceChildren();
      summary.textContent = format(week.rows.at(-1).date) + " – " + format(date) + " · " +
        days.length + (days.length === 1 ? " matched night" : " matched nights");
      for (const row of week.rows) {
        const data = row.date === date ? current : days.find(r => r.date === row.date);
        const card = node("div", "", "trip-day");
        const label = format(row.date);
        if (!row.saved) card.classList.add("trip-missing");
        card.append(row.saved && row.date !== date ? link(row.date, label) :
          node("strong", label + (row.date === date ? " · Open" : "")));
        if (!data) card.append(node("small", row.saved ? "Comparison unavailable" : "No report"));
        else {
          if (row.coverage !== "sampled" || data.incomplete) card.append(node("small",
            data.incomplete ? "Partial evidence" : row.coverage === "limited" ? "Coverage gaps" : "Coverage unknown", "trip-gap"));
          const dl = node("dl", "", "trip-metrics");
          dl.append(line("Original", original(row)), line("Photo direction", approach(data),
            stamp(data) && (data.checked + " of " + data.patterns + " checked · " + data.side)),
            line("Your review", likely(data), pending(data)));
          card.append(dl);
          overlap(card, data, row);
        }
        grid.append(card);
      }
    }
    let busy = false;
    const remove = node("button", "Clear saved directions", "trip-remove");
    const confirm = node("button", "Yes, clear directions", "trip-confirm");
    const cancel = node("button", "Cancel", "trip-cancel");
    for (const button of [remove, confirm, cancel]) button.type = "button";
    function manageState(ask = false) {
      remove.hidden = ask || !current.side || !saveDirections;
      confirm.hidden = cancel.hidden = !ask;
      manage.hidden = !current.side || !saveDirections;
    }
    manage.append(remove, confirm, cancel);
    remove.onclick = () => {
      manageState(true);
      status.textContent = "Clear only the saved directions for " + format(date) + "? Your reviews stay.";
      cancel.focus();
    };
    cancel.onclick = () => { manageState(); status.textContent = ""; remove.focus(); };
    confirm.onclick = () => commit(null, [], confirm, status);
    let offerButton, offerMessage;
    function updateOffer() {
      if (!offerButton?.isConnected) return;
      offerButton.disabled = busy || !!current.side;
      offerButton.hidden = !!current.side;
      offerMessage.textContent = current.side ? "Directions saved. To replace them, clear the saved directions in Bathroom trip history." :
        "Only the side and findings are saved, until this report expires. No photos are copied.";
    }
    async function commit(side, receipts, button, feedback) {
      if (busy || button.disabled || !canSave) return;
      busy = true;
      button.disabled = confirm.disabled = cancel.disabled = remove.disabled = true;
      feedback.textContent = side ? "Saving…" : "Clearing…";
      try {
        const row = await saveDirections({date, side, receipts, version: current.version});
        if (!matches(row) || !row.directionsAvailable || row.side !== side || row.stale || row.version === current.version ||
            row.total !== current.total || (side && row.checked !== receipts.length)) throw new Error();
        current = row;
        refresh();
        manageState();
        status.textContent = side ? "Directions saved. Your reviews are separate." : "Saved directions cleared.";
        updateOffer();
      } catch (error) {
        feedback.textContent = error.status === 409 ?
          "This check expired or the saved history changed. Reopen the report and try again." :
          "Could not verify the change. Reopen the report to check.";
      } finally {
        busy = false;
        button.disabled = confirm.disabled = cancel.disabled = remove.disabled = false;
      }
    }
    refresh();
    manageState();
    return {refresh, canSave,
      discard() { offerButton = offerMessage = null; },
      jump(index) {
        const detail = editors.get(index);
        if (detail) list.open = detail.open = true;
        const target = detail?.querySelector("summary") || block;
        target.focus({preventScroll: true});
        target.scrollIntoView({block: "start"});
      },
      offer(parent, results, side, fresh) {
        if (!canSave || !results.every(r => /^[btlmrcu]\d{10}\.[A-Za-z0-9_-]{43}$/.test(r.receipt) &&
              editors.has(r.index))) return;
        const button = offerButton = node("button", "Save to history", "direction-save primary");
        const message = offerMessage = note("");
        button.type = "button";
        message.setAttribute("role", "status");
        button.onclick = () => { if (fresh()) commit(side, results.map(r => r.receipt), button, message); };
        parent.append(button, message);
        updateOffer();
      }};
  }

  function directionPanel(lead) {
    const offers = report.directionChecks, patterns = activityReview.patterns;
    if (!direction || !showPhotos || !Array.isArray(offers) || !offers.length || offers.length > 12 ||
        !offers.every((o, n) => Number.isInteger(o?.index) && o.index >= 0 && patterns[o.index] &&
          (!n || o.index > offers[n-1].index) && /^[0-9a-f]{32}$/.test(o.token) &&
          Number.isSafeInteger(o.expiresAt))) return;
    const panel = node("div", "", "direction-check");
    const label = node("label", "Bathroom side in " + activityReview.room + " photos");
    const side = node("select");
    for (const name of ["Left", "Right"]) side.add(new Option(name, name.toLowerCase()));
    label.append(side);
    const run = node("button", "Check direction in photos", "direction-run");
    const clear = node("button", "Clear photo results", "direction-clear");
    clear.type = run.type = "button";
    clear.hidden = true;
    const progress = node("p", "", "direction-progress");
    progress.setAttribute("role", "status");
    const output = node("div", "", "direction-output");
    const intro = note("Midnight to 7 AM. Checks existing photos on the hub. " +
      (tripView?.canSave ? "Temporary unless you tap Save to history." : "Results clear when you leave."));
    panel.append(label, intro, run, progress, output, clear);
    lead.append(panel);

    let generation = 0, timer;
    function reset(message = "") {
      ++generation;
      clearTimeout(timer);
      tripView?.discard();
      output.replaceChildren();
      progress.textContent = message;
      run.hidden = side.disabled = false;
      clear.hidden = true;
      intro.hidden = false;
    }
    direction.onClear(reset);
    side.onchange = () => reset();
    clear.onclick = () => { reset(); run.focus(); };
    const expires = Math.min(...offers.map(o => o.expiresAt));
    function fresh() {
      const now = direction.now();
      return Number.isFinite(now) && now < expires;
    }
    function expired() {
      reset("Photos may have expired. Reopen this report to check what remains.");
      run.hidden = true;
    }

    function valid(r, plan, chosen) {
      const legs = ["left", "right", "mixed", "unclear"];
      return r?.status === "ok" && r.token === plan.token && r.side === chosen && r.index === plan.index &&
        ["both", "toward", "return", "limited", "unclear", "conflict"].includes(r.outcome) &&
        legs.includes(r.first) && legs.includes(r.last) && Array.isArray(r.photos) &&
        Number.isInteger(r.split) && r.split >= 2 && r.split <= 8 &&
        r.photos.length-r.split >= 2 && r.photos.length-r.split <= 8 &&
        r.photos.every(p => /^[0-9a-f]{24}$/.test(p?.id) && typeof p.time === "string" &&
          p.room === activityReview.room && typeof p.type === "string" &&
          Number.isSafeInteger(p.expiresAt) && p.expiresAt >= plan.expiresAt);
    }

    function render(results, chosen) {
      const toward = r => ["both", "toward", "limited"].includes(r.outcome);
      const back = r => r.last === (chosen === "left" ? "right" : "left");
      const counted = results.filter(toward);
      const strong = counted.filter(r => r.outcome !== "limited").length;
      const limited = counted.length - strong;
      const returns = counted.filter(back).length;
      const other = counted.filter(r => patterns[r.index].elsewhere || patterns[r.index].atOrigin).length;
      progress.textContent = counted.length ?
        counted.length + " possible bathroom " + (counted.length === 1 ? "approach" : "approaches") :
        "Bathroom direction unclear";
      if (counted.length) {
        output.append(node("p", strong + " clearer · " + limited + " with limited evidence",
          "direction-split"));
        output.append(node("p", returns ?
          "Movement back across the view was visible for " + returns + " of " + counted.length + "." :
          "The photos did not show a clear crossing back."));
      }
      if (other) output.append(node("p", "Check " + other + (other === 1 ? " sequence" : " sequences") +
        " with another room reporting a person during the pause.", "direction-warning"));
      const unknown = results.length-counted.length;
      const missing = patterns.length-results.length;
      if (unknown) output.append(note(unknown + (unknown === 1 ? " other sequence was" : " other sequences were") +
        " inconclusive or conflicting."));
      if (missing) output.append(note(missing + (missing === 1 ? " sequence was" : " sequences were") +
        " outside this check. Only retained photos from up to 12 sequences can be checked."));
      output.append(note("Direction suggests a route. It cannot confirm a bathroom visit, identity or time away. " +
        "The saved bathroom estimate above stays unchanged."));
      tripView?.offer(output, results, chosen, () => fresh() && direction.active());
      for (const r of results) {
        const p = patterns[r.index];
        const period = p.motion[0][0] + " – " + p.motion[1][1];
        const title = {both: "Toward and back", toward: "Toward · return unclear",
          limited: back(r) ? "Limited approach · movement back" : "Limited approach · return unclear",
          return: "Only movement back", conflict: "Conflicting directions", unclear: "Direction unclear"}[r.outcome];
        const check = [p.elsewhere && activityReview.other + " at " + p.elsewhere,
          p.atOrigin && bathroom.rooms[0].label + " at " + p.atOrigin].filter(Boolean);
        const row = fold(period, title + (check.length ? " · Check other room" : ""), "direction-row");
        if (check.length) row.append(node("p", "A person was also detected during the pause in " + check.join(" and ") + "."));
        if (p.inPassage) row.append(note("The passage also registered a person at " + p.inPassage + " during the pause."));
        if (r.outcome === "limited") row.append(note("Several positions suggest movement toward the " +
          chosen + ", but cropping, timing or weaker detections limit the evidence."));
        if (r.outcome === "conflict") row.append(note("The sequence may run the other way or include a turn."));
        if (!p.sightings.every(Boolean)) row.append(note("Only one burst had a person alert during live monitoring."));
        for (const [caption, photos] of [["First", r.photos.slice(0, r.split)], ["Later", r.photos.slice(r.split)]]) {
          const button = node("button", caption + " photos (" + photos.length + ")", "review-photos");
          button.type = "button";
          button.setAttribute("aria-label", button.textContent + " · " + period);
          button.onclick = () => { if (fresh() && direction.active()) showPhotos(photos, 0); };
          row.append(button);
        }
        if (tripView && saveOuting) {
          const edit = node("button", "Review this trip", "trip-jump");
          edit.type = "button";
          edit.onclick = () => tripView.jump(r.index);
          row.append(edit);
        }
        output.append(row);
      }
    }

    run.onclick = async () => {
      if (!direction.active() || run.hidden) return;
      if (!fresh()) { expired(); return; }
      const id = ++generation, chosen = side.value, results = [];
      timer = setTimeout(expired, Math.max(0, expires-direction.now()));
      run.hidden = side.disabled = intro.hidden = true;
      clear.hidden = false;
      clear.textContent = "Stop checking";
      const active = () => id === generation && direction.active() && panel.isConnected;
      try {
        for (const plan of offers) {
          if (!active()) return;
          if (!fresh()) { expired(); return; }
          progress.textContent = "Checking sequence " + (results.length+1) + " of " + offers.length + "…";
          let result = await direction.check(chosen, plan.token);
          // The single-photo viewer shares this slot. Respect its cooldown
          // without retrying a failed analysis or queueing a stale request.
          for (const delay of [550, 1550]) {
            if (result?.status !== "busy") break;
            await new Promise(resolve => setTimeout(resolve, delay));
            if (!active()) return;
            if (!fresh()) { expired(); return; }
            result = await direction.check(chosen, plan.token);
          }
          if (!active()) return;
          if (!fresh()) { expired(); return; }
          if (!valid(result, plan, chosen)) throw new Error("Review incomplete");
          results.push(result);
        }
        clear.textContent = "Clear photo results";
        side.disabled = false;
        render(results, chosen);
      } catch (error) {
        if (!active()) return;
        reset([401, 403, 404].includes(error.status) ?
          "Photos or permissions changed. Reopen the report to try again." :
          "The check could not finish. Try again when the hub is available.");
      }
    };
  }

  function measures(row, possible) {
    const data = outingCounts(row);
    const lead = node("div", "", "passage-lead");
    const list = node("dl", "", "night-measures");
    function measure(label, value, window) {
      const line = node("div");
      const name = node("dt", label);
      name.append(node("small", window));
      line.append(name, node("dd", value));
      list.append(line);
    }
    measure("Movement periods", row.periods === null ? "Unknown" : number(row.periods),
      "All rooms · Midnight to 7 AM");
    measure("Possible outings", data?.starts.length ? number(data.starts.length) : "Unknown",
      activityReview.room + " · Midnight to 7 AM");
    measure("Bathroom trips", possible ? number(possible) + " possible" : "Unknown", "Saved estimate · 10 PM to 7 AM");
    lead.append(list);
    if (row.interruptions) lead.append(note("Interrupted checks. Counts cover only the recorded portions."));
    if (data?.starts.length) {
      const start = data.starts[0], last = data.starts.at(-1);
      lead.append(node("p", data.starts.length === 1 ? "Passage motion began at " + start + "." :
        "The first possible outing began at " + start + " and the last at " + last + "."));
      if (data.shared) lead.append(note("One movement period included more than one possible outing."));
      if (data.continued) lead.append(note("Passage motion fell within a movement period that began before midnight."));
      const split = node("p", "", "passage-split");
      morningSplit(row, split);
      lead.append(split);
    } else {
      lead.append(note(data ? "No clear pair with a person detection near both bursts. Outings may have been missed." :
        "A separate outing count is unavailable for this night."));
    }
    if (data?.partial) lead.append(note(data.partial + (data.partial === 1 ?
      " other pattern had" : " other patterns had") + " person detections at only one end. " +
      (data.partial === 1 ? "It stays" : "They stay") + " outside the count."));
    lead.append(note("Two bursts of passage motion can suggest an outing. They can’t confirm a wake-up or a destination."));
    if (data) directionPanel(lead);
    if (tripView) {
      const history = node("button", "Bathroom trip history", "trip-jump");
      history.type = "button";
      history.onclick = () => tripView.jump();
      lead.append(history);
    }
    if (activityReview.items.length) {
      const jump = node("button", "Review passage & room evidence", "review-jump");
      jump.type = "button";
      jump.onclick = () => {
        const target = jump.closest("#morning-briefing")?.querySelector(".passage-evidence");
        if (!target) return;
        target.tabIndex = -1;
        target.focus();
        target.scrollIntoView({block: "start"});
      };
      lead.append(jump);
    }
    return lead;
  }

  function morningSplit(row, target) {
    // Display a separate before-morning subtotal, keeping the fixed 00–07
    // window and original estimates comparable across corrected mornings.
    function minutes(label) {
      const m = /^(\d{1,2}):(\d\d) AM(?: [+-]\d{4})?$/.exec(label);
      return m ? Number(m[1]) % 12 * 60 + Number(m[2]) : NaN;
    }
    function refresh() {
      const corrected = correctionFor(row)?.start?.time;
      const time = corrected || estimateFor(row)?.start.time;
      const boundary = minutes(time);
      const starts = (outingCounts(row)?.starts || []).map(minutes);
      target.hidden = row.morningPending || !(boundary < 420) || !starts.length || !starts.every(Number.isFinite);
      if (target.hidden) { target.textContent = ""; return; }
      const earlier = starts.filter(t => t < boundary).length;
      target.textContent = earlier + " began before the " + (corrected ? "corrected" : "estimated") +
        " morning start at " + time + ". " + (starts.length - earlier) + " began at or after it.";
    }
    refreshCorrections.push(refresh);
    refresh();
  }

  function motionEvidence(detail, p, data) {
    const span = ([a, b]) => a === b ? a : a + " – " + b;
    detail.append(node("p", "Motion at " + p.motion.map(span).join(" and ") + "."),
      node("p", "Person detected near " + (p.sightings.every(Boolean) ? "both bursts" : "one burst") +
        " at " + p.sightings.filter(Boolean).join(" and ") + "."));
    for (const [label, time] of [[data.room, p.inPassage], [bathroom.rooms[0].label, p.atOrigin],
                               [data.other, p.elsewhere]]) {
      if (time) detail.append(node("p", label + " also registered a person at " + time +
        " during the pause in passage motion.", "brief-decision"));
    }
    if (p.prolonged) detail.append(note("A group of person detections spanned more than two minutes. " +
      "The bathroom estimate requires two shorter groups."));
    if (p.trail) detail.append(note("A lone motion record at " + p.trail + " is outside this pair."));
  }

  function passageReview(data) {
    if (!data.items.length && !data.highlights.length) return;
    const block = section("Passage & room evidence");
    block.classList.add("passage-evidence");
    if (data.items.length) {
      block.append(node("p", data.room + " · Midnight to 7 AM", "passage-caption"),
        note("Look for two short bursts of motion separated by at least 2 but less than 12 minutes. " +
          "Each needs a person detection within 45 seconds of motion. Someone can stay in view during the pause. " +
          "The times don’t measure time away. Photos open only when selected."));
    }
    const patterns = outingCounts(week?.rows[0]) ? data.patterns : [];
    for (const item of data.items) {
      const matches = patterns.filter(p => p.key === item.key);
      const counted = matches.filter(p => p.sightings.every(Boolean)).length;
      const first = matches.length === 1 ? matches[0].motion[0][0] : item.start;
      const last = matches.length === 1 ? matches[0].motion[1][1] : item.end;
      const times = first === last ? first : first + " – " + last;
      const match = report.story?.trips.find(t => t.start === item.edges[0] && t.end === item.edges[1]);
      const verdicts = {Possible: "Possible bathroom trip", Excluded: "Excluded from bathroom estimate",
        Unresolved: "Unresolved route", Review: "Worth reviewing"};
      const label = counted ? (counted === 1 ? "Possible outing" : counted + " possible outings") :
        matches.length ? "Partial evidence" : item.interrupted ? "Interrupted checks" : "Other passage activity";
      const verdict = match ? verdicts[match.status] : item.between ? data.other + " detection between sightings" :
        counted ? "Destination unclear" : "";
      const detail = fold(times, label + (verdict ? " · " + verdict : ""), "passage-evidence-row");
      for (const p of matches) motionEvidence(detail, p, data);
      if (!matches.length) {
        detail.append(node("p", (item.bursts.length === 1 ? "Activity began at " : "Bursts began at ") +
          item.bursts.join(" · ") + "."));
        if (item.paired) detail.append(note("The original review grouped these signals together. " +
          "This pair is outside the new outing count."));
        if (item.trail) detail.append(note("A separate motion signal at " + item.trail + " is outside the pair."));
      } else if (!counted) {
        detail.append(note("Evidence was uneven across the two bursts. This pattern stays outside the outing count."));
      }
      if (item.otherSighting && !matches.some(p => p.elsewhere === item.otherSighting)) {
        detail.append(node("p", data.other + " detected a person at " + item.otherSighting +
          (item.between ? " between passage sightings." : " during this period.")));
      } else if (item.nearby) detail.append(node("p", data.other + " detected a person at " + item.nearby +
        ", close to this period but outside it."));
      else if (item.otherMotion) detail.append(node("p", data.other + " also recorded movement."));
      if (match) detail.append(node("p", match.note));
      if (item.limited) detail.append(note("Camera checks were limited during this period. See coverage above."));
      photoButton(detail, item.key, data.room + " " + times, item.between || matches.some(p => p.elsewhere));
      if ((counted || (matches.length && tripView)) && !item.paired && saveOuting) {
        if (tripView) {
          for (const p of matches) {
            const jump = node("button", "Review trip at " + p.motion[0][0], "trip-jump");
            jump.type = "button";
            jump.onclick = () => tripView.jump(data.patterns.indexOf(p));
            detail.append(jump);
          }
        } else detail.append(note("This pattern is for viewing only. Caregiver reviews attach to the original pairs."));
      }
      outingForm(detail, item.key);
      block.append(detail);
    }
    for (const item of data.highlights) {
      const light = item.key === "lighting";
      const label = data.other + " · " + (light ? "Light changes" : "Repeated sightings");
      const detail = fold(label, item.start + " – " + item.end, "passage-highlight");
      detail.append(node("p", light ? item.count + " times the view darkened and brightened again within " +
        "10 seconds during the longest gap between movement records. Camera exposure can change while lights stay on." :
        item.count + " detections in this stretch. Repeated detections do not establish continuous presence."));
      photoButton(detail, item.key, label);
      block.append(detail);
    }
  }

  function showOriginal() {
    const story = section("What the cameras saw");
    if (!total.total) {
      story.append(node("p", "No records were available for this night. Activity is unknown."));
    } else {
      const people = rooms.filter(row => row.person);
      let account;
      if (passage?.sightings.length) {
        const sightings = passage.sightings.slice(0, 3).map(s => s.room + " at " + short(s.first));
        if (passage.sightings.length > 3) {
          const extra = passage.sightings.length - 3;
          sightings.push(extra + (extra === 1 ? " other room" : " other rooms"));
        }
        const list = new Intl.ListFormat("en", {type: "conjunction"}).format(sightings);
        account = "First person " + (sightings.length === 1 ? "detection" : "detections") + " · " + list + ".";
      } else {
        const start = clock(groups[0].label.split(" - ")[0]);
        const end = clock(groups[groups.length - 1].label.split(" - ").pop());
        account = start === end ? "The saved activity was at " + start + "." :
          "The first record was at " + start + " and the last at " + end + ".";
        account += people.length ? " Cameras recorded person detections in " + names(people) + "." :
          " No person detections were recorded.";
      }
      story.append(node("p", account));
      const moving = rooms.filter(row => row.motion);
      const light = rooms.filter(row => row.up || row.down);
      if (moving.length && moving.length === light.length && moving.every((row, i) => row === light[i])) {
        activity.append(node("p", "Cameras recorded both motion and light changes in " + names(moving) + "."));
      } else if (moving.length || light.length) {
        activity.append(node("p", [moving.length ? "Cameras recorded motion in " + names(moving) + "." : "",
          light.length ? "Light levels changed in " + names(light) + "." : ""].filter(Boolean).join(" ")));
      }
      if (!bathroom?.outcomes.length) story.append(activity);
      // A snapshot without passage pairs still has a chronological hour table.
      // Describe a unique peak in motion events without inferring an occupant.
      const peak = hours.reduce((max, row) => Math.max(max, row.motion), 0);
      const busiest = hours.filter(row => row.motion === peak);
      if (!passage?.entries.length && peak > 1 && hours.length > 1 && busiest.length === 1) {
        story.append(node("p", "The hour starting at " + hourLabel(busiest[0]) +
          " had the most recorded motion events (" + number(peak) + ")."));
      }
    }
    if (bathroom) {
      const {possible, excluded, unresolved, other, limits} = bathroom;
      if (activityReview) story.append(measures(week.rows[0], possible));
      const estimate = node("div", "", "brief-estimate");
      estimate.append(node("span", "Experimental estimate", "brief-kicker"),
        node("strong", possible ? number(possible) + " possible bathroom trip" + (possible === 1 ? "" : "s") :
          "Bathroom trip count unknown"),
        node("p", limits));
      if (excluded || unresolved) {
        const labels = [];
        if (excluded) labels.push(number(excluded) + " excluded for person detections in " + other);
        if (unresolved) labels.push(number(unresolved) + " unresolved");
        estimate.append(node("p", labels.join(" · ")));
      }
      story.append(estimate);
    }
    if (!passage || passage.reason) {
      story.append(note(passage?.reason || "This snapshot has no passage review. Trip count and time away are unknown."));
    } else {
      const estimate = node("div", "", bathroom ? "brief-note" : "brief-estimate");
      if (!bathroom) estimate.append(node("span", "Experimental passage review", "brief-kicker"));
      estimate.append(node("strong", passage.headline));
      if (passage.elapsed) {
        estimate.append(node("p", passage.elapsed + " in total between paired sightings."),
          node("p", "The destination and direction are unknown. " + passage.away));
      } else {
        estimate.append(node("p", passage.explanation));
      }
      story.append(estimate);
      for (const line of passage.limits) {
        if (/^Other rooms also recorded|^[\d,]+ passage groups? (was|were) left unpaired/.test(line)) {
          story.append(note(line));
        }
      }
      for (const [i, pair] of passage.entries.entries()) {
        const outcome = bathroom?.outcomes[i];
        const detail = fold(pair.title.replace(/(\d:\d\d) ([AP]M)/g, "$1\u00a0$2"),
          pair.gap + " between sightings" + (outcome ? " · " + outcome.status : ""), "brief-pair");
        detail.append(node("p", pair.observed));
        if (pair.context) detail.append(node("p", pair.context));
        if (outcome) detail.append(node("p", outcome.note, "brief-decision"));
        story.append(detail);
      }
      if (passage.single.length) {
        const single = fold("Other sequences outside the count");
        for (const line of passage.single) single.append(node("p", line));
        story.append(single);
      }
      const rule = fold("How to read this estimate");
      for (const line of [passage.groups, passage.explanation, passage.meaning, ...passage.limits, passage.rule]) {
        if (line) rule.append(node("p", line));
      }
      story.append(rule);
    }
  }

  function morningPassageReview(data) {
    if (!data || typeof data !== "object") return;
    const block = section("Early-morning passage review");
    block.classList.add("morning-passage");
    block.append(node("span", "7:00 AM to 8:45 AM · Separate from overnight totals", "brief-kicker"));
    const unavailable = data.state === "unavailable" || data.state === "empty";
    if (unavailable) {
      block.append(note(data.note || "Records for this window are unavailable. Activity is unknown."));
      fragment.append(block);
      return;
    }
    if (data.partial) block.append(note("Partial morning through " + (data.observedEnd || "now") + "."));
    block.append(node("p", data.account || "", "brief-note"), note(data.coverage || ""));
    const items = Array.isArray(data.items) ? data.items : [];
    const patterns = Array.isArray(data.patterns) ? data.patterns : [];
    const counts = data.counts || {};
    const statusLabels = {Review: "Worth reviewing · Checks unavailable", Excluded: "Excluded", Unresolved: "Unresolved"};
    block.append(note("Observed in the available records: " + (counts.observedPairs || 0) + " paired " +
      (counts.observedPairs === 1 ? "sequence" : "sequences") + " · " + (counts.excluded || 0) + " excluded · " +
      (counts.unresolved || 0) + " unresolved. No possible trip count is estimated for this window."));
    const boundary = Array.isArray(data.boundary) ? data.boundary : [];
    if (boundary.length) {
      const crossed = fold("Sequences crossing 7:00 AM (" + boundary.length + ")", "Owned by the overnight window", "morning-boundary");
      for (const entry of boundary) {
        const span = entry.start === entry.end ? entry.start : entry.start + " – " + entry.end;
        crossed.append(node("p", span + " · " + entry.note));
      }
      block.append(crossed);
    }
    const reviews = report.morningOutingReviews;
    const answers = {bathroom: "Likely bathroom", elsewhere: "Another destination",
      incorrect: "Incorrect detection", uncertain: "Uncertain"};
    const validTag = value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
    const validItems = Array.isArray(reviews?.items) && reviews.items.every(x =>
      validTag(x?.id) && validTag(x.version) && x.window === "morning" &&
      (x.assessment === null || Object.hasOwn(answers, x.assessment)) &&
      Array.isArray(x.refs) && x.refs.every(key => /^morning-passage\d+$/.test(key))) ? reviews.items : [];
    const byRef = new Map();
    for (const item of validItems) for (const ref of item.refs) byRef.set(ref, item);
    if (report.morningOutingUnavailable || reviews?.unmatched) {
      block.append(note(report.morningOutingUnavailable ?
        "Morning reviews are unavailable. Original evidence is still shown." :
        "Earlier morning reviews no longer match this evidence and are left out."));
    }
    function reviewForm(detail, ref) {
      const item = byRef.get(ref);
      if (!item || (!saveOuting && !item.assessment)) return;
      const box = node("div", "", "outing-review");
      const badge = node("small", "", "outing-label");
      const status = node("div", "", "sub");
      status.setAttribute("role", "status");
      detail.querySelector("summary span")?.append(badge);
      detail.append(box);
      const input = node("select");
      const save = node("button", "Save review", "primary");
      const clear = node("button", "Clear review");
      save.type = clear.type = "button";
      const update = (message = "", busy = false) => {
        badge.hidden = !item.assessment;
        badge.textContent = item.assessment ? "Caregiver · " + answers[item.assessment] : "";
        if (!saveOuting) return;
        input.disabled = busy;
        save.disabled = busy || !input.value || input.value === item.assessment;
        clear.hidden = !item.assessment;
        clear.disabled = busy;
        status.textContent = message;
      };
      update();
      if (!saveOuting) return;
      const legend = node("label", "Your assessment");
      for (const [value, label] of [["", "Choose a review"], ...Object.entries(answers)]) {
        const option = node("option", label);
        option.value = value;
        input.append(option);
      }
      legend.append(input);
      box.append(legend, save, clear, status);
      input.onchange = () => update();
      async function submit(assessment) {
        if (input.disabled) return;
        update("Saving…", true);
        try {
          const changed = await saveOuting({date, outing: item.id, version: item.version,
            assessment, window: "morning"});
          if (changed?.id !== item.id || changed?.window !== "morning" || !validTag(changed.version) ||
              changed.assessment !== assessment) throw new Error();
          Object.assign(item, {version: changed.version, assessment});
          input.value = assessment || "";
          update(assessment ? "Review saved. Original evidence unchanged." : "Review cleared.", false);
        } catch (error) {
          const conflict = error.status === 409, denied = [401, 403, 404].includes(error.status);
          update(conflict ? "This review or its evidence changed. Reopen the report before editing." :
            denied ? "Review access is unavailable. Reopen the report." :
              "Save could not be verified. Reopen the report to check.", conflict || denied);
        }
      }
      save.onclick = () => { if (input.value) submit(input.value); };
      clear.onclick = () => submit(null);
    }
    const roomName = data.room || "Passage";
    for (const item of items) {
      if (!item || typeof item.key !== "string" || typeof item.start !== "string" || typeof item.end !== "string") continue;
      const span = item.start === item.end ? item.start : item.start + " – " + item.end;
      const detail = fold(span, (statusLabels[item.status] || "Observed") +
        (item.contrary ? " · Contrary evidence" : ""), "morning-passage-row");
      detail.dataset.status = item.status || "";
      detail.append(node("p", item.reason || ""));
      if (Array.isArray(item.bursts) && item.bursts.length) {
        detail.append(node("p", "Bursts at " + item.bursts.join(" · ") + "."));
      }
      if (item.otherSighting) detail.append(node("p", (data.other || "Another room") + " also detected a person at " +
        item.otherSighting + (item.between ? " between the closest sightings." : " during this period.")));
      if (item.otherMotion) detail.append(node("p", (data.other || "Another room") + " also recorded movement."));
      if (item.unfinished) detail.append(note("The sequence is unfinished at the 8:45 AM cutoff."));
      if (item.limited) detail.append(note("Camera checks are unavailable in this window. Evidence covers recorded events only."));
      if (item.supported && Array.isArray(item.edges) && item.edges.length === 2) {
        detail.append(note("Qualifying evidence: person detections at both bursts near passage motion (" + item.edges.join(" and ") + ")."));
      }
      photoButton(detail, item.key, roomName + " " + span, item.between || item.status === "Excluded");
      reviewForm(detail, item.key);
      block.append(detail);
    }
    function directionCheck() {
      const offers = report.morningDirectionChecks;
      if (!direction || !showPhotos || !Array.isArray(offers) || !offers.length || offers.length > 12 ||
          !offers.every((o, n) => Number.isInteger(o?.index) && o.index >= 0 && patterns[o.index] &&
            o.window === "morning" && (!n || o.index > offers[n-1].index) &&
            /^[0-9a-f]{32}$/.test(o.token) && Number.isSafeInteger(o.expiresAt))) return;
      const panel = node("div", "", "morning-direction-check");
      const label = node("label", "Morning passage side in " + roomName + " photos");
      const side = node("select");
      for (const name of ["Left", "Right"]) side.add(new Option(name, name.toLowerCase()));
      label.append(side);
      const run = node("button", "Check morning direction in photos", "morning-direction-run");
      const clear = node("button", "Clear photo results", "morning-direction-clear");
      clear.type = run.type = "button";
      clear.hidden = true;
      const progress = node("p", "", "morning-direction-progress");
      progress.setAttribute("role", "status");
      const output = node("div", "", "morning-direction-output");
      panel.append(label, note("7:00 to 8:45 AM. Checks existing photos on the hub. " +
        (saveDirections ? "Temporary unless you save to morning history." : "Results clear when you leave.")),
        run, progress, output, clear);
      block.append(panel);
      let generation = 0, timer;
      function reset(message = "") {
        ++generation;
        clearTimeout(timer);
        output.replaceChildren();
        progress.textContent = message;
        run.hidden = side.disabled = false;
        clear.hidden = true;
      }
      direction.onClear(reset);
      side.onchange = () => reset();
      clear.onclick = () => { reset(); run.focus(); };
      const expires = Math.min(...offers.map(o => o.expiresAt));
      const fresh = () => { const now = direction.now(); return Number.isFinite(now) && now < expires; };
      function expired() { reset("Photos may have expired. Reopen this report to check."); run.hidden = true; }
      function valid(r, plan, chosen) {
        const legs = ["left", "right", "mixed", "unclear"];
        return r?.status === "ok" && r.token === plan.token && r.window === "morning" && r.side === chosen &&
          r.index === plan.index && ["both", "toward", "return", "limited", "unclear", "conflict"].includes(r.outcome) &&
          legs.includes(r.first) && legs.includes(r.last) && Array.isArray(r.photos) &&
          Number.isInteger(r.split) && r.split >= 2 && r.split <= 8 &&
          r.photos.length-r.split >= 2 && r.photos.length-r.split <= 8 &&
          r.photos.every(p => /^[0-9a-f]{24}$/.test(p?.id) && typeof p.time === "string" &&
            p.room === roomName && typeof p.type === "string" &&
            Number.isSafeInteger(p.expiresAt) && p.expiresAt >= plan.expiresAt);
      }
      function render(results, chosen) {
        const toward = r => ["both", "toward", "limited"].includes(r.outcome);
        const counted = results.filter(toward);
        const strong = counted.filter(r => r.outcome !== "limited").length;
        progress.textContent = counted.length ? counted.length + " possible bathroom " +
          (counted.length === 1 ? "approach" : "approaches") : "Bathroom direction unclear";
        if (counted.length) output.append(node("p", strong + " clearer · " +
          (counted.length - strong) + " with limited evidence", "direction-split"));
        output.append(note("Direction suggests a route. It cannot confirm a bathroom visit, identity or time away. " +
          "The overnight estimate and totals stay unchanged."));
        const row = report.morningTripHistory?.find(x => x.date === date);
        if (saveDirections && row?.directionsAvailable && !row.side && results.every(r => r.receipt) &&
            new Set(results.map(r => r.receipt)).size === results.length) {
          const save = node("button", "Save morning directions", "morning-direction-save primary");
          const feedback = note("");
          feedback.setAttribute("role", "status");
          save.type = "button";
          save.onclick = async () => {
            if (save.disabled || !fresh() || !direction.active()) return;
            save.disabled = true;
            feedback.textContent = "Saving…";
            try {
              const updated = await saveDirections({date, side: chosen, window: "morning",
                receipts: results.map(r => r.receipt), version: row.version});
              if (!updated || updated.side !== chosen || updated.stale) throw new Error();
              const stored = report.morningTripHistory.findIndex(x => x.date === date);
              if (stored >= 0) report.morningTripHistory[stored] = updated;
              feedback.textContent = "Morning directions saved. Your reviews are separate.";
            } catch (error) {
              feedback.textContent = error.status === 409 ?
                "This check expired or the morning history changed. Reopen the report and try again." :
                "Could not verify the change. Reopen the report to check.";
              save.disabled = false;
            }
          };
          output.append(save, feedback);
        }
        for (const r of results) {
          const p = patterns[r.index];
          const period = p.motion[0][0] + " – " + p.motion[1][1];
          const title = {both: "Toward and back", toward: "Toward · return unclear",
            limited: "Limited approach", return: "Only movement back", conflict: "Conflicting directions",
            unclear: "Direction unclear"}[r.outcome];
          const detail = fold(period, title, "morning-direction-row");
          if (r.outcome === "limited") detail.append(note("Several positions suggest movement toward the " +
            chosen + ", but cropping, timing or weaker detections limit the evidence."));
          if (r.outcome === "conflict") detail.append(note("The sequence may run the other way or include a turn."));
          for (const [caption, photos] of [["First", r.photos.slice(0, r.split)], ["Later", r.photos.slice(r.split)]]) {
            const button = node("button", caption + " photos (" + photos.length + ")", "review-photos");
            button.type = "button";
            button.onclick = () => { if (fresh() && direction.active()) showPhotos(photos, 0); };
            detail.append(button);
          }
          output.append(detail);
        }
      }
      run.onclick = async () => {
        if (!direction.active() || run.hidden) return;
        if (!fresh()) { expired(); return; }
        const id = ++generation, chosen = side.value, results = [];
        timer = setTimeout(expired, Math.max(0, expires - direction.now()));
        run.hidden = side.disabled = true;
        clear.hidden = false;
        clear.textContent = "Stop checking";
        const active = () => id === generation && direction.active() && panel.isConnected;
        try {
          for (const plan of offers) {
            if (!active()) return;
            if (!fresh()) { expired(); return; }
            progress.textContent = "Checking morning sequence " + (results.length + 1) + " of " + offers.length + "…";
            let result = await direction.check(chosen, plan.token);
            for (const delay of [550, 1550]) {
              if (result?.status !== "busy") break;
              await new Promise(resolve => setTimeout(resolve, delay));
              if (!active()) return;
              if (!fresh()) { expired(); return; }
              result = await direction.check(chosen, plan.token);
            }
            if (!active()) return;
            if (!fresh()) { expired(); return; }
            if (!valid(result, plan, chosen)) throw new Error("Review incomplete");
            results.push(result);
          }
          clear.textContent = "Clear photo results";
          side.disabled = false;
          render(results, chosen);
        } catch (error) {
          if (!active()) return;
          reset([401, 403, 404].includes(error.status) ?
            "Photos or permissions changed. Reopen the report to try again." :
            "The check could not finish. Try again when the hub is available.");
        }
      };
    }
    directionCheck();
    const history = report.morningTripHistory?.find(x => x.date === date);
    if (history?.directionsAvailable && history.side && saveDirections) {
      const manage = node("div", "", "trip-manage");
      const remove = node("button", "Clear saved morning directions", "trip-remove");
      const status = node("p", "", "trip-status");
      status.setAttribute("role", "status");
      remove.type = "button";
      remove.onclick = async () => {
        if (remove.disabled || !direction?.active()) return;
        remove.disabled = true;
        status.textContent = "Clearing…";
        try {
          const updated = await saveDirections({date, side: null, receipts: [], window: "morning",
            version: history.version});
          if (!updated || updated.side !== null || updated.stale) throw new Error();
          const stored = report.morningTripHistory.findIndex(x => x.date === date);
          if (stored >= 0) report.morningTripHistory[stored] = updated;
          status.textContent = "Saved morning directions cleared.";
          remove.hidden = true;
        } catch (error) {
          status.textContent = "Could not verify the change. Reopen the report to check.";
          remove.disabled = false;
        }
      };
      manage.append(remove, status);
      block.append(note("Saved morning directions: bathroom on the " + history.side + " · " +
        (history.checked || 0) + " of " + (history.patterns || 0) + " sequences checked."), manage);
    }
    fragment.append(block);
  }

  function narrative(night) {
    const range = item => item.start === item.end ? item.start : item.start + " – " + item.end;
    const overview = section("Overnight at a glance");
    // Keep the spoken account near the top, immediately after material warnings.
    if (!report.storageProblem && !bathroom.gaps.some(interrupted)) caution.before(overview);
    else caution.after(overview);
    overview.classList.add("brief-story");
    if (night.replay) overview.append(node("p", "Reconstructed from retained events", "brief-replay"));
    // Remove only the exact legacy suffix verified against this same night.
    // Its mixed-signal pairs still drive the original report and corrections.
    const row = week?.rows[0];
    const suffix = activityReview?.account;
    const summary = suffix && outingCounts(row) && night.summary.endsWith(" " + suffix) ?
      night.summary.slice(0, -suffix.length).trimEnd() : night.summary;
    overview.append(node("p", summary));
    const possible = night.trips.filter(t => t.status === "Possible");
    if (activityReview) overview.append(measures(row, possible.length));

    const timing = startSpacing(row);
    if (timing) {
      const detail = fold(row.periods + " periods after midnight", timing.summary, "movement-spacing");
      const list = node("ul", "", "motion-times");
      const {starts, minutes} = row.startSpacing;
      minutes.forEach((duration, i) => {
        const line = node("li");
        line.append(node("span", starts[i] + " → " + starts[i + 1]), node("strong", duration + " min"));
        list.append(line);
      });
      detail.append(node("p", "Movement starts across all rooms, midnight to 7 AM"), list,
        note("A new period begins after 15 minutes without recorded motion. The longest gap is measured " +
          "from the last motion in one period to the first in the next, including the evening. " +
          "Neither measure confirms sleep or waking."));
      if (row.coverage !== "sampled") detail.append(note("Limited camera checks may have missed movement."));
      overview.append(detail);
    }

    const leads = night.trips.filter(row => row.status === "Review");
    const estimate = node("div", "", "brief-estimate brief-trip-summary");
    estimate.append(node("span", "Bathroom trips · 10 PM to 7 AM", "brief-kicker"));
    if (!activityReview || (!leads.length && !possible.length)) {
      estimate.append(node("strong", possible.length ? number(possible.length) + " possible bathroom " +
        (possible.length === 1 ? "trip" : "trips") : "Bathroom trip count unknown"));
    } else if (possible.length) {
      estimate.append(node("strong", possible.map(range).join(" · ")));
    }
    if (leads.length) {
      const label = number(leads.length) + (leads.length === 1 ? " passage" : " passages") + " to review";
      estimate.append(node(activityReview && !possible.length ? "strong" : "p", label),
        node("p", leads.slice(0, 3).map(range).join(" · ") + (leads.length > 3 ? " …" : "")),
        node("p", possible.length ? "These less certain passages are outside the estimate." :
          "The evidence is too limited to estimate a trip count."));
    } else {
      estimate.append(node("p", possible.length ?
        "Other routes and missed crossings remain possible. No visit is confirmed." :
        "No recorded pair had enough supporting evidence. A visit could have been missed."));
    }
    const excluded = night.trips.filter(row => row.status === "Excluded").length;
    const unresolved = night.trips.filter(row => row.status === "Unresolved").length;
    const reasons = [];
    if (outingCounts(row)?.starts.length) {
      const long = activityReview.patterns.filter(p => p.sightings.every(Boolean) && p.prolonged).length;
      if (long) reasons.push("For " + long + (long === 1 ? " outing" : " outings") +
        ", person detections at one or both ends spanned over two minutes. " +
        "The bathroom estimate requires shorter groups at both ends.");
    }
    if (excluded) reasons.push(number(excluded) + " excluded for person detections in " + bathroom.other);
    if (unresolved) reasons.push(number(unresolved) + " unresolved");
    for (const reason of reasons) estimate.append(node("p", reason));
    overview.append(estimate);
    if (assessments.length) { tally(); overview.append(assessmentSummary); }
    if (night.trips.length) {
      overview.append(note("Open a pair of sightings to see how it was assessed."));
      const verdict = {Possible: "Possible bathroom trip", Review: "Worth reviewing · Limited evidence",
        Excluded: "Excluded · Person detected in " + bathroom.other, Unresolved: "Unresolved"};
      for (const [i, item] of night.trips.entries()) {
        const detail = fold(range(item), verdict[item.status], "brief-trip");
        detail.dataset.status = item.status;
        detail.append(node("p", item.note), note("These times show two observations. They cannot measure time away."));
        if (activityReview) photoButton(detail, "trip" + i, range(item), item.status === "Excluded");
        outingForm(detail, "trip" + i);
        overview.append(detail);
      }
    }

    if (night.tracks.length && night.labels.length) activityChart(night);
    if (activityReview) passageReview(activityReview);
    if (report.morning) {
      const morning = section("Morning update");
      morning.classList.add("brief-followup");
      morning.append(node("p", report.morning), note("Separate from the overnight totals."));
    }
    if (report.morningPassage) morningPassageReview(report.morningPassage);
    comparison(week);
    if (night.periods.length) {
      const periods = section("Periods of movement");
      periods.append(note("A gap of 15 minutes between motion records starts a new period."));
      for (const item of night.periods) {
        const detail = fold(range(item), item.title, "brief-period-row");
        detail.append(node("p", item.note), note(number(item.motion) + (item.motion === 1 ? " motion event" : " motion events")));
        periods.append(detail);
      }
      if (night.pauses.length) {
        const pauses = fold("Gaps between motion events", "A gap cannot establish sleep.", "brief-pauses");
        const list = node("ul", "", "motion-times");
        for (const item of night.pauses) {
          const line = node("li");
          line.append(node("span", range(item)), node("strong", item.duration));
          list.append(line);
        }
        pauses.append(list);
        periods.append(pauses);
      }
    }
  }

  function startSpacing(row) {
    const data = row?.startSpacing;
    const valid = n => Number.isInteger(n) && n >= 15 && n <= 480;
    const clock = /^(?:12|[1-6]):[0-5]\d AM(?: [+-](?:0\d|1[0-4])[0-5]\d)?$/;
    if (!data || row.state !== "records" || row.interruptions || !valid(data.medianMinutes) ||
        !Array.isArray(data.minutes) || !data.minutes.length || data.minutes.length > 31 ||
        !Array.isArray(data.starts) || data.starts.length !== row.periods ||
        !data.starts.every(t => typeof t === "string" && clock.test(t)) ||
        data.minutes.length !== row.periods - 1 || !data.minutes.every(valid)) return null;
    const list = data.minutes.length === 1 ? "Time between the two starts" :
      "Time between starts in order";
    return {
      summary: data.minutes.length === 1 ? data.minutes[0] + " min between starts" :
        "Median time between starts · " + data.medianMinutes + " min",
      list: list + " · " + data.minutes.join(", ") + " min"
    };
  }

  function validWeek(week) {
    // Keep the morning passage review visible even when the weekly supplement is absent.
    // Discard an incomplete or misdated supplement without losing the saved briefing.
    const last = Date.parse(date);
    const count = value => value === null || (Number.isSafeInteger(value) && value >= 0);
    const label = value => value === null || typeof value === "string";
    return week && week.end === date && typeof week.summary === "string" &&
        Array.isArray(week.rows) && week.rows.length === 7 && week.rows.every((row, i) =>
          row?.date === new Date(last - i * 86400000).toISOString().slice(0, 10) &&
          ["records", "empty", "unavailable"].includes(row.state) && ["sampled", "limited", "unknown"].includes(row.coverage) &&
          [row.periods, row.possible, row.review].every(count) && [row.gap, row.gapRange, row.morning].every(label) &&
          typeof row.saved === "boolean" && typeof row.morningPending === "boolean" &&
          typeof row.note === "string" && typeof row.bins === "string" &&
          /^[.M]*$/.test(row.bins) && [0, 24, 28, 32].includes(row.bins.length));
  }

  function estimateFor(row) {
    // Older weeks have no routine. An invalid estimate affects only its own row.
    const clock = /^(?:[1-9]|1[0-2]):[0-5]\d [AP]M(?: [+-](?:0\d|1[0-4])[0-5]\d)?$/;
    const valid = item => typeof item?.reason === "string" && item.reason.trim() &&
      (item.time === null || (typeof item.time === "string" && clock.test(item.time)));
    const routine = row.routine;
    if (row.state !== "records" || !valid(routine?.bedtime) || !valid(routine?.start)) return null;
    return valid(routine.arrival) ? routine : {bedtime: routine.bedtime, start: routine.start};
  }

  function correctionFor(row) {
    const entry = row?.correction;
    const valid = item => item === null || (typeof item?.time === "string" &&
      /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(item.value) &&
      (item.delta === null || Number.isSafeInteger(item.delta)));
    const routine = row && estimateFor(row);
    return !report.correctionUnavailable && routine && /^[a-f0-9]{64}$/.test(entry?.version) &&
      (routine.arrival || entry.arrival === undefined) &&
      fieldsFor(routine).every(([key]) => valid(entry[key])) ? entry : null;
  }

  function correctionPanel(parent, row, grid) {
    if (row.morningPending && saveCorrection) {
      parent.append(note("Reopen after 8:45 AM hub time to correct the completed estimates."));
    }
    if (!correctionFor(row)) return;
    const values = node(grid ? "small" : "div", "", "routine-values");
    (grid || parent).append(values);
    const panel = node("div", "", "routine-correction");
    const status = node("p", "", "routine-status");
    status.setAttribute("role", "status");
    const heading = grid?.parentElement;
    const original = heading?.getAttribute("aria-label");
    if (saveCorrection) parent.append(panel);
    function refresh(edited, source) {
      if (edited !== row) return;
      const entry = row.correction;
      values.replaceChildren();
      for (const [key, label] of fieldsFor(estimateFor(row))) {
        const item = entry[key];
        if (!item) continue;
        const diff = item.delta === null ? "No estimate" : (item.delta > 0 ? "+" : item.delta < 0 ? "−" : "") +
          Math.abs(item.delta) + " min";
        values.append(node("span", label + " · " + item.time + " (" + diff + ")", "routine-corrected-" + key));
      }
      const corrected = !!values.childElementCount;
      values.hidden = !corrected;
      if (corrected) values.prepend(node("strong", "Caregiver times"));
      if (heading) heading.setAttribute("aria-label", [original, ...Array.from(values.children, el => el.textContent)].join(". "));
      if (!saveCorrection) return;
      // A draft in the other view of this date still carries its previous version.
      if (source && source !== panel && panel.querySelector("form[data-dirty]")) {
        status.textContent = "This night changed. Reopen the report before editing again.";
        return;
      }
      const editor = fold(corrected ? "Edit correction" : "Correct times", "", "routine-edit");
      status.textContent = source === panel ? (corrected ? "Correction saved." : "Correction removed.") : "";
      editor.append(correctionForm(row, panel, editor, status));
      panel.replaceChildren(editor, status);
      if (source === panel) editor.firstElementChild.focus();
    }
    refreshCorrections.push(refresh);
    refresh(row);
  }

  function correctionForm(row, panel, editor, status) {
    const entry = row.correction;
    const form = node("form");
    form.autocomplete = "off";
    const date = shortDate.format(new Date(row.date));
    const evening = shortDate.format(new Date(Date.parse(row.date) - 86400000));
    const routine = estimateFor(row);
    const editable = fieldsFor(routine);
    const nightTimes = routine.arrival ? "Bedtime and bedroom arrival can be in either order," : "Enter bedtime";
    form.append(note("Use hub time. " + nightTimes + " from 6 PM on " + evening + " to before noon on " + date +
      ". Morning start is on " + date + ". Leave a time blank for no correction. The original estimates stay visible."));
    const inputs = {};
    const save = node("button", "Save", "primary routine-save");
    save.type = "submit";
    function changed() {
      const dirty = editable.some(([key]) => inputs[key].value !== inputs[key].defaultValue);
      form.toggleAttribute("data-dirty", dirty);
      save.disabled = !dirty;
      status.textContent = "";
    }
    for (const [key, name] of editable) {
      const line = node("div", "", "routine-field");
      const label = node("label", name);
      const input = inputs[key] = node("input");
      input.type = "time";
      input.name = key;
      input.defaultValue = entry[key]?.value || "";
      input.addEventListener("input", changed);
      const clear = node("button", "Clear", "routine-clear-" + key);
      clear.type = "button";
      clear.setAttribute("aria-label", "Clear " + name.toLowerCase());
      clear.onclick = () => { input.value = ""; changed(); };
      label.append(input);
      line.append(label, clear);
      form.append(line);
    }
    const cancel = node("button", "Cancel", "routine-cancel");
    cancel.type = "button";
    cancel.onclick = () => {
      form.reset();
      changed();
      editor.open = false;
      editor.firstElementChild.focus();
    };
    save.disabled = true;
    const actions = node("div", "", "routine-actions");
    actions.append(save, cancel);
    form.append(actions);
    form.onsubmit = async event => {
      event.preventDefault();
      if (save.disabled) return;
      const body = {date: row.date, version: entry.version};
      for (const [key] of editable) body[key] = inputs[key].value || null;
      status.textContent = "Saving…";
      for (const control of form.elements) control.disabled = true;
      try {
        const updated = await saveCorrection(body);
        if (!form.isConnected) return;
        const next = validWeek(updated) && correctionFor(updated.rows.find(item => item.date === row.date));
        if (!next || editable.some(([key]) => !(key in next) || (next[key]?.value ?? null) !== body[key])) {
          throw new Error("Unverified correction");
        }
        // Refresh the affected date in both views. Leave other drafts and the saved text alone.
        row.correction = next;
        for (const refresh of refreshCorrections) refresh(row, panel);
      } catch (error) {
        if (!form.isConnected) return;
        for (const control of form.elements) control.disabled = false;
        status.textContent = ({
          400: "Check the dates and times. Morning start must follow " +
            (routine.arrival ? "bedtime and bedroom arrival." : "bedtime.") + " Future or ambiguous times cannot be saved.",
          403: "Editing is unavailable on this device. Reopen the report to check access.",
          404: "This report is no longer available. Reopen the morning list.",
          409: "This night changed. Reopen the report before editing again.",
          503: "Corrections are unavailable. Reopen the report later to check your changes."
        })[error.status] || "Couldn’t confirm the save. Reopen the report to check before trying again.";
      }
    };
    return form;
  }

  function weekComparison(block) {
    const summary = node("div", "", "week-comparison");
    function refresh() {
      summary.replaceChildren();
      for (const [key, label] of fields) {
        const entries = week.rows.map(row => correctionFor(row)?.[key]).filter(Boolean);
        if (!entries.length) continue;
        const diffs = entries.filter(item => item.delta !== null).map(item => Math.abs(item.delta)).sort((a, b) => a - b);
        const n = diffs.length;
        const median = n ? (diffs[Math.floor((n - 1) / 2)] + diffs[Math.floor(n / 2)]) / 2 : null;
        const line = node("p");
        line.append(node("strong", label + " · " + entries.length + (entries.length === 1 ? " correction" : " corrections")),
          node("br"), n > 1 ? "Median absolute difference of " + median + " min across " + n + " estimates." :
            n ? "One estimate differed by " + median + " min." : "No estimate to compare.");
        summary.append(line);
      }
      summary.hidden = !summary.childElementCount;
    }
    refreshCorrections.push(refresh);
    refresh();
    block.append(summary);
  }

  function comparison(week) {
    if (!week) return;
    const checks = {sampled: "Checks sampled", limited: "Limited checks", unknown: "Coverage unknown"};
    const estimates = week.rows.some(estimateFor);
    const arrivals = week.rows.some(row => estimateFor(row)?.arrival);
    const columnsShown = arrivals ? fields : legacyFields;
    const block = section("Last 7 nights");
    block.classList.add("brief-week");
    const columns = node("div", "", "week-columns");
    columns.setAttribute("aria-hidden", "true");
    if (estimates) {
      block.classList.add("week-routines");
      if (arrivals) block.classList.add("week-arrivals");
      columns.append(node("span", "Date"), ...columnsShown.map(([, label]) => node("span", label)));
    } else {
      columns.append(node("span", "Date"), node("span", "Periods"),
        node("span", "Longest gap", "week-gap"), node("span", "First motion"));
    }
    block.append(node("p", week.summary, "week-summary"));
    if (estimates) weekComparison(block);
    block.append(...(estimates ? [note("Dates refer to the morning. The times shown are the original estimates.")] : []),
      note("Periods start between midnight and 7 AM. Green marks show 15-minute intervals with motion. " +
        "First motion covers 7–8:45 AM." + (week.rows.some(r => r.interruptedBins?.length) ?
        " Stripes mark intervals with missing or interrupted checks in at least one room." : "")),
      columns);
    for (const row of week.rows) {
      const dayLabel = shortDate.format(new Date(row.date));
      const current = row.date === date;
      const recorded = row.state === "records";
      const detail = node("details", "", "week-night" + (current ? " current" : ""));
      Object.assign(detail.dataset, {date: row.date, state: row.state, coverage: row.coverage});
      const heading = node("summary");
      const grid = node("span", "", "week-columns");
      const periods = recorded ? row.periods ?? "—" : row.state === "empty" ? "No records" : "No data";
      const morning = row.morning || (row.morningPending ? "Pending" : "—");
      grid.append(node("span", dayLabel, "week-date"));
      const routine = estimateFor(row);
      const count = node("span", String(periods), "week-periods");
      const first = node("span", morning, "week-morning");
      if (estimates) {
        if (recorded) {
          for (const [key] of columnsShown) {
            grid.append(node("span", routine?.[key]?.time || "—", routine?.[key] ? "week-" + key : ""));
          }
          const signals = node("small", "", "week-signals");
          signals.append(count, row.periods === 1 ? " period · First motion " : " periods · First motion ", first);
          grid.append(signals);
        } else {
          grid.append(count);
          if (!arrivals) grid.append(node("span", "—"));
          const signals = node("small", "First motion from 7 AM ", "week-signals");
          signals.append(first);
          signals.hidden = !row.morning && !row.morningPending;
          grid.append(signals);
        }
      } else {
        grid.append(count, node("span", row.gap || "—", "week-gap"), first);
      }
      const warning = typeof row.interruptions === "string" && row.interruptions;
      const timing = startSpacing(row);
      const legend = [warning ? "Interrupted checks" : checks[row.coverage]];
      if (recorded && passageCount(row)) {
        legend.push(passageCount(row));
        if (row.outings.partial) legend.push(number(row.outings.partial) + " partial");
      }
      if (recorded && row.possible) {
        legend.push(number(row.possible) + " possible bathroom " + (row.possible === 1 ? "trip" : "trips"));
      } else if (recorded && row.saved) legend.push("Bathroom estimate unknown");
      if (recorded && row.review) legend.push(number(row.review) + (row.review === 1 ? " passage" : " passages") + " to review");
      if (recorded && row.bins) {
        const strip = node("span", "", "week-strip");
        strip.setAttribute("aria-hidden", "true");
        const missing = new Set(Array.isArray(row.interruptedBins) ? row.interruptedBins : []);
        for (const [i, code] of [...row.bins].entries()) {
          const mark = node("span", "", "week-bin" + (code === "M" ? " active" : ""));
          if (missing.has(i)) mark.classList.add("check-gap");
          strip.append(mark);
        }
        grid.append(strip);
        if (current && row.bins.length === 28) {
          const hours = node("span", "", "week-hours");
          hours.setAttribute("aria-hidden", "true");
          for (const hour of ["12 AM", "2", "4", "6", "7"]) hours.append(node("span", hour));
          grid.append(hours);
        }
        if (row.bins.length !== 28) legend.push("Clock change · " + row.bins.length / 4 + " hours shown");
      }
      const status = node("small", legend[0], "week-status");
      if (timing) status.prepend(node("span", timing.summary + " · ", "week-spacing"));
      if (row.gap) status.prepend(node("span", "Longest gap " + row.gap + " · ", "week-gap-inline"));
      if (legend.length > 1) status.append(node("br"), legend.slice(1).join(" · "));
      grid.append(status);
      heading.setAttribute("aria-label", [dayLabel + (current ? ", selected morning" : ""),
        ...(routine ? fieldsFor(routine).map(([key, label]) =>
          "Estimated " + label.toLowerCase() + " " + (routine[key].time || "unknown")) : []),
        recorded ? (row.periods ?? "Unknown") + " movement periods" : periods,
        ...(timing ? [timing.summary] : []),
        "First motion from 7 AM " + (row.morning || (row.morningPending ? "pending" : "unknown")), ...legend].join(". "));
      heading.append(grid);
      const metrics = node("dl", "", "week-metrics");
      function metric(name, value, css) {
        metrics.append(node("dt", name), node("dd", value, css));
      }
      if (warning) metric("Longest interruption per room", warning, "week-interruptions");
      if (routine) {
        for (const [key, label] of fieldsFor(routine)) {
          metric("Estimated " + label.toLowerCase(), routine[key].reason, "week-" + key + "-reason");
        }
      }
      if (recorded) {
        if (timing) metric("Movement from midnight to 7 AM", timing.list);
        if (passageCount(row)) {
          metric("Passage activity · Midnight to 7 AM", passageCount(row));
          const split = node("p");
          morningSplit(row, split);
          metrics.lastElementChild.append(split);
        }
        metric("Longest gap in motion records", row.gap ? [row.gap, row.gapRange].filter(Boolean).join(" · ") : "Unknown");
        metric("Bathroom trips · 10 PM to 7 AM", row.possible ? number(row.possible) : "Unknown");
        if (row.review) metric("Other passages to review", number(row.review));
      }
      metric("First motion from 7 AM", row.morning || (row.morningPending ? "Pending" : "Unknown"));
      detail.append(heading);
      if (routine) correctionPanel(detail, row, grid);
      detail.append(metrics);
      if (row.note) detail.append(node("p", row.note, "week-note"));
      if (row.saved && !current) {
        const link = node("a", "Open " + dayLabel + " briefing", "week-link");
        link.href = "#morning=" + row.date;
        detail.append(link);
      }
      block.append(detail);
    }
    block.append(note("Gaps can reflect missing observations. A dash means unknown. " +
      "Open a date for gap times and bathroom trip details."));
  }

  function activityChart({tracks, labels}) {
    const chart = section("Activity by room");
    chart.classList.add("brief-chart");
    const symbols = {M: "Motion", P: "Person detection", B: "Motion and person detection", L: "Light change only"};
    const legend = node("div", "", "brief-legend");
    for (const code of ["M", "P", "L"]) {
      const item = node("span", symbols[code]);
      item.dataset.signal = code;
      legend.append(item);
    }
    const losses = bathroom.gaps.filter(interrupted);
    if (losses.length) legend.append(node("span", "Interrupted checks", "brief-gap-key"));
    const begin = Date.parse(report.start.replace(" ", "T"));
    function overlaps(gap, i) {
      const start = begin + i * 900000;
      return gap.from < start + 900000 && gap.until > start;
    }
    chart.append(legend, note("Each mark spans 15 minutes. Tap a row or use the arrows to check a time."));
    const axis = node("div", "", "brief-axis");
    axis.setAttribute("aria-hidden", "true");
    for (let i = 0; i < labels.length; i += 4) {
      // The full hub time and UTC offset for a repeated hour appear in the inspector.
      axis.append(node("span", i % 8 ? "" : labels[i].replace(/:00/, "").replace(/ [+-]\d{4}$/, "")));
    }
    chart.append(axis);

    const inspector = node("div", "", "brief-inspector");
    const stepper = node("div", "", "brief-stepper");
    const interval = node("strong");
    const readings = node("div", "", "brief-readings");
    const prev = node("button", "‹", "brief-prev"), next = node("button", "›", "brief-next");
    prev.type = next.type = "button";
    prev.setAttribute("aria-label", "Previous 15 minutes");
    next.setAttribute("aria-label", "Next 15 minutes");
    stepper.append(prev, interval, next);
    inspector.append(stepper, readings);
    const rows = [];
    const cutoff = "7:00 AM" + (labels.at(-1).match(/ [+-]\d{4}$/)?.[0] || "");
    let current;
    function inspect(i) {
      if (i < 0 || i >= labels.length || i === current) return;
      const lines = [];
      for (const {track, marks} of rows) {
        if (current !== undefined) marks[current].classList.remove("selected");
        marks[i].classList.add("selected");
        if (track.bins[i] !== ".") {
          const line = node("p");
          line.append(node("strong", track.label), " · " + symbols[track.bins[i]]);
          lines.push(line);
        }
      }
      current = i;
      prev.disabled = current === 0;
      next.disabled = current === labels.length - 1;
      interval.textContent = labels[i] + " – " + (labels[i + 1] || cutoff);
      readings.replaceChildren(...(lines.length ? lines : [node("p", "No signals recorded in these rooms.")]));
      const gaps = bathroom.rooms.filter((room, index) => losses.some(gap =>
        gap.index === index + 1 && overlaps(gap, i)));
      if (gaps.length) readings.append(node("p", "Interrupted checks in " + names(gaps) + "."));
      const limited = bathroom.rooms.filter((room, index) => !gaps.includes(room) && bathroom.gaps.some(gap =>
        gap.index === index + 1 && overlaps(gap, i)));
      if (limited.length) readings.append(node("p", "Limited checks in " + names(limited) + "."));
    }
    for (const [index, track] of tracks.entries()) {
      const row = node("button", "", "brief-track");
      row.type = "button";
      const first = track.bins.search(/[^.]/);
      row.setAttribute("aria-label", track.label + (first < 0 ? " · No signals recorded" :
        " · Show first activity at " + labels[first]) + ". Use left and right arrow keys to explore.");
      const strip = node("span", "", "brief-strip");
      const marks = Array.from(track.bins, (code, i) => {
        const mark = node("span", "", "brief-bin");
        mark.dataset.signal = code;
        if (losses.some(gap => gap.index === index + 1 && overlaps(gap, i))) mark.classList.add("check-gap");
        return mark;
      });
      strip.append(...marks);
      row.append(node("span", track.label), strip);
      row.addEventListener("click", event => {
        const bounds = strip.getBoundingClientRect();
        if (!event.detail || !bounds.width) inspect(Math.max(0, first));
        else inspect(Math.min(labels.length - 1, Math.max(0,
          Math.floor((event.clientX - bounds.left) / bounds.width * labels.length))));
      });
      rows.push({track, marks});
      chart.append(row);
    }
    chart.addEventListener("keydown", event => {
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        inspect(current + (event.key === "ArrowRight" ? 1 : -1));
      }
    });
    prev.addEventListener("click", () => inspect(current - 1));
    next.addEventListener("click", () => inspect(current + 1));
    chart.append(inspector, note("A blank mark means no signal was recorded. Activity could have been missed."));
    const first = labels.findIndex((_, i) => tracks.some(row => row.bins[i] !== "."));
    inspect(Math.max(0, first));
    inspector.setAttribute("aria-live", "polite");
    inspector.setAttribute("aria-atomic", "true");
  }

  if (total.total) {
    const totals = section("Recorded signals");
    totals.append(activity, note(records(total) + " across " + number(rooms.length) + (rooms.length === 1 ? " room" : " rooms")),
      counts(total), note("One person can trigger many detections. Motion and light changes can have other causes."));

    const timeline = section("Activity through the night");
    const controls = node("label", "Group by gaps of ");
    const select = node("select");
    select.append(new Option("5 minutes", "5"), new Option("2 minutes", "2"));
    controls.append(select);
    const list = node("div", "", "brief-timeline");
    const more = node("button", "Show more activity");
    more.type = "button";
    const summary = note("");
    const describe = row => {
      const words = [];
      if (row.person) words.push(number(row.person) + (row.person === 1 ? " detection" : " detections"));
      if (row.motion) words.push(number(row.motion) + " motion");
      if (row.up) words.push(number(row.up) + " brighter");
      if (row.down) words.push(number(row.down) + " dimmer");
      return words.join(" · ");
    };
    function displayRows() {
      const rows = select.value === "5" ? groups : fineGroups;
      const begin = list.childElementCount;
      for (const row of rows.slice(begin, begin + 8)) {
        const times = row.label.split(" - ");
        const concise = times.map(t => clock(t));
        const range = concise[0] === concise[1] ? concise[0] : concise.join(" – ");
        const detail = fold(range, describe(row), "brief-group");
        detail.append(node("p", records(row) + " · " + times.map(t => clock(t, true)).join(" – ")), counts(row));
        list.append(detail);
      }
      more.hidden = list.childElementCount >= rows.length;
      summary.textContent = "Showing " + list.childElementCount + " of " + rows.length +
        (rows.length === 1 ? " group." : " groups.") + " Each group can include several rooms and pauses.";
    }
    select.addEventListener("change", () => { list.replaceChildren(); displayRows(); });
    more.addEventListener("click", displayRows);
    displayRows();
    timeline.append(controls, summary, list, more);

    const locations = section("By room");
    for (const row of rooms) {
      const detail = fold(row.label, records(row), "brief-room");
      // Different rooms can share a display name. Don't infer a join by name.
      detail.append(counts(row));
      locations.append(detail);
    }
    if (passage?.sightings.length) {
      const sightings = fold("First and last person detections");
      for (const entry of passage.sightings) {
        const when = entry.first === entry.last ? entry.first : entry.first + " and " + entry.last;
        sightings.append(node("p", entry.room + " · " + when));
      }
      locations.append(sightings);
    }
    const hourly = section("By hour");
    hourly.append(note("Only hours with records are shown."));
    for (const row of hours) {
      const detail = fold(hourLabel(row), records(row) + (row.person === row.total ? " · Person detections only" : ""), "brief-hour");
      detail.append(counts(row));
      hourly.append(detail);
    }
  }
  function hourLabel(row) {
    const time = row.label.slice(6);
    return clock(report.start.slice(-6) === report.end.slice(-6) ? time.split(" ")[0] : time);
  }
  fragment.append(note("Saved on " + report.saved.slice(0, 10) + " at " + clock(report.saved.slice(11, 19)) +
    " hub time. The observations cannot establish identity or sleep."));
  return fragment;
}
