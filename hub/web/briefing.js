"use strict";

// This view depends only on the verified, dated text. Room names and every
// other part of the report are plain text, never markup or links.
function morningBriefing(report) {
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
  if (report.storageProblem) caution.append(node("strong", "Storage problem"), node("p", "Some records may be missing."));
  if (bathroom) {
    const {gaps, rooms} = bathroom;
    const gapLine = gap => clock(gap.first) + " – " + clock(gap.last) + ". " + gap.reason;
    caution.append(node("strong", gaps.length ? "Camera coverage gaps" : "No gaps flagged in camera checks"));
    // Preview one interval for each affected room. Never combine intervals
    // with different reasons or use a name as a room identifier.
    const preview = new Map();
    for (const [i, room] of rooms.entries()) {
      const first = gaps.find(gap => gap.index === i + 1);
      if (!first) continue;
      const line = gapLine(first);
      if (!preview.has(line)) preview.set(line, []);
      preview.get(line).push(room);
    }
    for (const [line, group] of preview) caution.append(node("p", names(group) + " · " + line));
    if (!gaps.length) caution.append(node("p", "Cameras can miss activity between checks."));
    const details = fold(gaps.length ? "All gaps (" + number(gaps.length) + ") and camera checks" : "Camera checks by room");
    for (const [i, room] of rooms.entries()) {
      details.append(node("strong", room.label),
        node("p", number(room.person) + " of " + number(room.total) + " person checks usable · " +
          number(room.scene) + (room.scene === 1 ? " scene reply" : " scene replies")));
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

  const story = section("What the cameras saw");
  const activity = document.createDocumentFragment();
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
    const estimate = node("div", "", "brief-estimate");
    estimate.append(node("span", "Experimental estimate", "brief-kicker"),
      node("strong", possible ? number(possible) + " possible bathroom trip" + (possible === 1 ? "" : "s") :
        "Bathroom trip count unknown"),
      node("p", number(excluded) + " excluded for person detections in " + other + " · " + number(unresolved) + " unresolved"),
      node("p", limits));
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
