"use strict";

// Read only the saved format from morning.render and passage.text_lines. Never
// supplement it from current history. A different format needs the text view.
function parseMorningSnapshot(text, date) {
  if (typeof text !== "string" || text.length > 2 * 1024 * 1024 || !text.endsWith("\n")) return null;
  const lines = text.slice(0, -1).split(/\r?\n/);
  let index = 0;
  const peek = () => lines[index];
  function check(condition) {
    if (!condition) throw new Error("Unrecognized morning report");
  }
  function take() {
    const line = lines[index++];
    check(line && line.length <= 4096);
    return line;
  }
  function expect(line) {
    check(lines[index++] === line);
  }
  function read(pattern) {
    const match = pattern.exec(take());
    check(match);
    return match;
  }
  function count(value) {
    check(/^(?:0|[1-9]\d{0,2}(?:,\d{3})*)$/.test(value));
    const n = Number(value.replaceAll(",", ""));
    check(n <= 50000);
    return n;
  }
  function counts(values) {
    const [total, person, motion, up, down] = values.map(count);
    check(total === person + motion + up + down);
    return {total, person, motion, up, down};
  }
  function table(total, validLabel) {
    expect("  Total   Person   Motion   Lighter   Darker   Group");
    const rows = [];
    while (peek()) {
      const match = read(/^ *([\d,]+) +([\d,]+) +([\d,]+) +([\d,]+) +([\d,]+)   (.+)$/);
      const row = counts(match.slice(1, 6));
      row.label = match[6];
      check(row.total && validLabel(row.label));
      rows.push(row);
    }
    for (const key of Object.keys(total)) {
      check(rows.reduce((sum, row) => sum + row[key], 0) === total[key]);
    }
    return rows;
  }
  function timeGroups(total, minutes) {
    expect("");
    const [, size, limit] = read(/^([\d,]+) groups? with a ([25])-minute limit$/);
    const clock = /^(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?: [+-]\d{4})?$/;
    const rows = table(total, label => {
      const ends = label.split(" - ");
      return ends.length <= 2 && ends.every(time => clock.test(time));
    });
    check(Number(limit) === minutes && count(size) === rows.length);
    return rows;
  }
  function decimal(value) {
    check(/^(0|[1-9]\d{0,4})$/.test(value));
    return Number(value);
  }
  function storyReview(result, rooms, gaps, gapTime) {
    const begin = Date.parse(result.start.replace(" ", "T"));
    const finish = Date.parse(result.end.replace(" ", "T"));
    const hours = (finish - begin) / 3600000;
    check([8, 9, 10].includes(hours));
    // Use written offsets on repeated or skipped hours, never the phone's zone.
    function instant(value) {
      const [, hour, minute, half, offset] = /^([1-9]|1[0-2]):([0-5]\d) ([AP])M( [+-]\d{4})?$/.exec(value);
      const h = Number(hour) % 12 + (half === "P" ? 12 : 0);
      const time = gapTime(String(h).padStart(2, "0") + ":" + minute + (offset || ""));
      check(time >= begin && time < finish);
      return time;
    }
    function range(start, end, previous) {
      const first = instant(start), last = instant(end);
      check(first >= previous && last >= first);
      return last;
    }
    expect("Night in review | v2");
    const coverage = read(/^Coverage \| (.+)$/)[1];
    const summary = read(/^Summary \| (.+)$/)[1];
    const verdicts = take();
    const counts = {Possible: 0, Review: 0, Excluded: 0, Unresolved: 0};
    const trips = [], periods = [], pauses = [], labels = [], tracks = [];
    let previous = begin;
    while (peek()?.startsWith("Trip | ")) {
      const [, start, end, status, note] = read(/^Trip \| ([^|]+) to ([^|]+) \| (Possible|Review|Excluded|Unresolved) \| (.+)$/);
      previous = range(start, end, previous);
      trips.push({start, end, status, note});
      counts[status]++;
    }
    const possible = counts.Possible || null, excluded = counts.Excluded, unresolved = counts.Unresolved;
    const parts = ["Bathroom trips", possible ? possible + " possible" : "Estimate unavailable"];
    if (counts.Review) parts.push(counts.Review + " to review");
    if (excluded) parts.push(excluded + " excluded");
    if (unresolved) parts.push(unresolved + " unresolved");
    check(verdicts === parts.join(" | "));
    previous = begin;
    while (peek()?.startsWith("Movement | ")) {
      const [, start, end, size, noun, title] = read(/^Movement \| ([^|]+) to ([^|]+) \| ([1-9]\d*) motion (events?) \| (.+)$/);
      check(noun === (size === "1" ? "event" : "events"));
      previous = range(start, end, previous);
      const note = read(/^Observed \| (.+)$/)[1];
      periods.push({start, end, title, note, motion: decimal(size)});
    }
    check(periods.reduce((sum, row) => sum + row.motion, 0) === result.total.motion);
    while (peek()?.startsWith("Pause | ")) {
      const [, start, end, duration] = read(/^Pause \| ([^|]+) to ([^|]+) \| (.+)$/);
      check(start === periods[pauses.length]?.end && end === periods[pauses.length + 1]?.start);
      pauses.push({start, end, duration});
    }
    check(pauses.length === Math.max(0, periods.length - 1));
    const ticks = read(/^Timeline \| (.+)$/)[1].split(" | ");
    check(ticks.length === hours);
    for (const tick of ticks) {
      check(tick.includes(":00 "));
      for (const minute of ["00", "15", "30", "45"]) {
        const label = tick.replace(":00 ", ":" + minute + " ");
        check(instant(label) === begin + labels.length * 900000);
        labels.push(label);
      }
    }
    expect("Key | M motion, P person, B both, L light only, . no record");
    for (const room of rooms) {
      const [, values, label] = read(/^Track \| ([.MPBL]{4}(?: [.MPBL]{4})*) \| (.{1,100})$/u);
      const bins = values.replaceAll(" ", "");
      check(bins.length === labels.length && label === room.label);
      // Older reports have no per-quarter-hour check coverage: unknown measurement.
      let coverage = "?".repeat(labels.length);
      if (peek()?.startsWith("Checks | ")) {
        const [, codes] = read(/^Checks \| ([psm?]{4}(?: [psm?]{4})*)$/);
        coverage = codes.replaceAll(" ", "");
        check(coverage.length === labels.length);
      }
      tracks.push({label, bins, coverage});
    }
    expect("End of review");
    result.story = {summary, coverage, periods, pauses, trips, tracks, labels, replay: false};
    return {rooms, gaps, other: rooms[2].label, outcomes: [], possible, excluded, unresolved, limits: ""};
  }
  function bathroomReview(result) {
    const {start, end} = result;
    function gapTime(time) {
      const [, clock, offset] = /^((?:[01]\d|2[0-3]):[0-5]\d)(?: ([+-]\d{4}))?$/.exec(time);
      const zone = offset ? offset.slice(0, 3) + ":" + offset.slice(3) : start.slice(-6);
      check([start, end].some(stamp => stamp.endsWith(zone)));
      check(offset || start.slice(-6) === end.slice(-6));
      const day = clock >= "22:00" ? start : end;
      return Date.parse(day.slice(0, 10) + "T" + clock + ":00" + zone);
    }
    expect("");
    expect("Camera checks | Hub local time");
    const rooms = [], gaps = [], outcomes = [];
    for (let i = 0; i < 3; i++) {
      const [, id, p, n, s, label] = read(/^Room ([123]) \| (\d+) of (\d+) person checks usable \| (\d+) scene replies \| (.{1,100})$/u);
      check(Number(id) === i + 1);
      const [person, total, scene] = [p, n, s].map(decimal);
      check(person <= total && scene <= total);
      rooms.push({person, total, scene, label});
    }
    while (peek()?.startsWith("Gap | ")) {
      const [, id, first, last, reason] = read(/^Gap \| ([123]) \| ([^|]+) to ([^|]+) \| (.+)$/);
      const a = gapTime(first), b = gapTime(last);
      check(a >= Date.parse(start.replace(" ", "T")) && a < b && b <= Date.parse(end.replace(" ", "T")));
      gaps.push({index: Number(id), first, last, reason, from: a, until: b});
    }
    if (peek() === "Night in review | v2") return storyReview(result, rooms, gaps, gapTime);
    expect("Bathroom estimate | Experimental");
    const other = read(/^Other route \| (.{1,100})$/u)[1];
    check(rooms.some(room => room.label === other));
    const possibleText = read(/^Possible \| (unknown|[1-9]\d*)$/)[1];
    const possible = possibleText === "unknown" ? null : decimal(possibleText);
    const excluded = decimal(read(/^Excluded \| (\d+)$/)[1]);
    const unresolved = decimal(read(/^Unresolved \| (\d+)$/)[1]);
    const limits = read(/^Limits \| (.+)$/)[1];
    const counts = {Possible: 0, Excluded: 0, Unresolved: 0};
    while (peek()?.startsWith("Pair ")) {
      const [, id, status, note] = read(/^Pair (\d+) \| (Possible|Excluded|Unresolved) \| (.+)$/);
      check(decimal(id) === outcomes.length + 1);
      outcomes.push({status, note});
      counts[status]++;
    }
    check(counts.Possible === (possible ?? 0) && counts.Excluded === excluded && counts.Unresolved === unresolved);
    return {rooms, gaps, other, possible, excluded, unresolved, limits, outcomes};
  }
  function review(total, bathroom) {
    const result = {reason: "", sightings: [], groups: "", headline: "", away: "", explanation: "",
      meaning: "", limits: [], entries: [], single: [], rule: "", elapsed: ""};
    if (peek()?.endsWith("Trip count and time away are unknown.")) {
      result.reason = take();
      return result;
    }
    const groupLine = /^.+ had [\d,]+ groups? of person detections\.$/;
    const clock = /^(?:[1-9]|1[0-2]):[0-5]\d:[0-5]\d [AP]M(?: [+-]\d{4})?$/;
    while (!groupLine.test(peek())) {
      const [, room, n, first, last] = read(/^(.+) recorded ([\d,]+) person detections?, (?:first )?at (.+?)(?:, last at (.+))?\.$/);
      check(clock.test(first) && (!last || clock.test(last)));
      result.sightings.push({room, count: count(n), first, last: last || first});
    }
    check(result.sightings.length && result.sightings.reduce((sum, s) => sum + s.count, 0) === total.person);
    result.groups = take();
    expect("");
    const [headline, number] = read(bathroom
      ? /^(?:([1-9][\d,]*) passage pairs?|No matching pairs)$/
      : /^(?:([1-9][\d,]*) possible trips?|No matching pairs)$/);
    result.headline = headline;
    result.away = read(/^Total time out of .+ is unknown\.$/)[0];
    result.explanation = take();
    if (number) {
      const gap = /^The gaps between the closest sightings in each pair total (\d+ min [0-5]\d sec)\./.exec(result.explanation);
      check(gap);
      result.elapsed = gap[1];
      result.meaning = read(/^The pairs could reflect .+$/)[0];
    }
    while (peek()) result.limits.push(take());
    check(result.limits.length >= 2);
    for (let i = 1, n = count(number || "0"); i <= n; i++) {
      expect("");
      const [, entry, title, gap] = read(/^(\d+)\. (.+) \| (\d+ min [0-5]\d sec) between groups$/);
      check(Number(entry) === i);
      const observed = take();
      result.entries.push({title, gap, observed, context: peek() ? take() : ""});
    }
    expect("");
    if (peek() === "Other sequences outside the count (up to three)") {
      index++;
      while (peek()) result.single.push(take());
      check(result.single.length && result.single.length <= 3);
      expect("");
    }
    expect("How the count works | passage-pairs-v1");
    result.rule = take();
    return result;
  }
  try {
    expect("AmbientGuardian | Overnight activity");
    const [, start, end] = read(/^(.+) to (.+) \(end excluded\)$/);
    const [, saved] = read(/^Snapshot saved from records available at (.+)\.$/);
    for (const stamp of [start, end, saved]) {
      check(/^\d{4}-\d\d-\d\d (?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d[+-]\d\d:\d\d$/.test(stamp));
      check(Number.isFinite(Date.parse(stamp.replace(" ", "T"))));
      const day = stamp.slice(0, 10);
      check(new Date(day).toISOString().slice(0, 10) === day);
    }
    // Check calendar days, not elapsed duration. Clock-change nights vary.
    check(end.slice(0, 10) === date && Date.parse(date) - Date.parse(start.slice(0, 10)) === 86400000);
    check(start.slice(11, 19) === "22:00:00" && end.slice(11, 19) === "07:00:00");
    expect("");
    const first = read(/^([\d,]+) records? \| ([\d,]+) person detections? \| ([\d,]+) motion events?$/);
    const second = read(/^([\d,]+) brightenings? \| ([\d,]+) dimmings?$/);
    const total = counts([...first.slice(1), ...second.slice(1)]);
    expect("");
    const sampled = peek() === "Camera checks are samples. Activity between checks may be missed.";
    if (sampled) index++;
    else expect("Coverage unknown. Missing records can mean missing observations.");
    expect("One person can trigger many detections. Motion and light can have other causes.");
    expect("These records cannot establish who was there, sleep, trips or time in a room.");
    const storageProblem = peek() === "Storage reported a problem. Some records may be missing.";
    if (storageProblem) index++;
    const result = {date, start, end, saved, storageProblem, total, rooms: [], hours: [],
      groups: [], fineGroups: [], passage: null, bathroom: null};
    if (sampled) result.bathroom = bathroomReview(result);
    if (!result.story && peek() === "" && lines[index + 1] === "Passage review | Experimental | Hub local time") {
      index += 2;
      result.passage = review(total, result.bathroom);
    }
    if (sampled && !result.story) check(result.passage?.entries.length === result.bathroom.outcomes.length);
    if (!total.total) {
      expect("No records were available for this window. Activity is unknown.");
    } else {
      expect("");
      expect("Rooms with records");
      result.rooms = table(total, label => /^.{1,100}$/u.test(label));
      expect("");
      expect("Clock hours with records");
      result.hours = table(total, label => /^\d\d-\d\d (?:[01]\d|2[0-3]):00 [+-]\d{4}$/.test(label)
        && [start, end].some(stamp => stamp.slice(5, 10) === label.slice(0, 5)));
      const only = result.hours.filter(row => row.total === row.person);
      if (only.length) {
        expect("");
        expect("Only person detections were recorded in these hours:");
        expect("  " + only.map(row => row.label).join(", "));
      }
      expect("");
      expect("Groups combine signals across rooms. A gap longer than the limit starts a new");
      expect("group. Times show the first and last records, even when there are gaps inside.");
      result.groups = timeGroups(total, 5);
      result.fineGroups = timeGroups(total, 2);
    }
    check(index === lines.length);
    return result;
  } catch {
    return null;
  }
}
