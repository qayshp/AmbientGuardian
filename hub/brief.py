"""Private morning review from already-selected dashboard records.

The caller supplies the layout and any counter deltas. This module has no
access to the archive, camera, pairing key, delivery channels or scheduler.
"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from itertools import pairwise

from .history import millis
from .morning import _label, group_records, window
from .passage import BRIGHT, DIM, MOTION, PERSON, Route, analyze, describe


@dataclass(frozen=True)
class Checks:
    """One room, one unchanged source, two consecutive counter readings."""
    room: str
    start: int
    end: int
    total: int
    person: int
    scene: int
    interrupted: bool = False


@dataclass(frozen=True)
class Reading:
    """Session counters from one verified source. The caller supplies generation markers."""
    at: int
    run: str
    configuration: str
    total: int
    person: int
    scene: int


def _valid(total, person, scene):
    return (all(type(v) is int for v in (total, person, scene))
            and 0 <= person <= total and 0 <= scene <= total)


def counter_windows(room, readings):
    """Compare readings in collection order. Never bridge a reset or guess its time."""
    rows = tuple(readings)
    for row in rows:
        if (not row.run or not row.configuration or type(row.at) is not int
                or not _valid(row.total, row.person, row.scene)):
            raise ValueError("Missing generation or invalid cumulative counters")
    intervals = []
    for a, b in pairwise(rows):
        if a.at >= b.at:
            raise ValueError("Counter readings must advance in time")
        delta = b.total - a.total, b.person - a.person, b.scene - a.scene
        if a.run != b.run or a.configuration != b.configuration or not _valid(*delta):
            intervals.append(Checks(room, a.at, b.at, 0, 0, 0, interrupted=True))
        else:
            intervals.append(Checks(room, a.at, b.at, *delta))
    return tuple(intervals)


@dataclass(frozen=True)
class Night:
    morning: date
    report: dict
    checks: tuple[Checks, ...] = ()


@dataclass(frozen=True)
class Alternative:
    """Optional operator-confirmed alternative room and possible destination."""
    room: str
    destination: str
    since_ms: int


@dataclass(frozen=True)
class Moment:
    times: str
    gap: str
    scene: str
    observation: str
    context: str
    outcome: str
    note: str
    checks: str


@dataclass(frozen=True)
class Review:
    """Presentation data only. No event, device, room or session identifiers."""
    morning: date
    window: str
    warnings: tuple[str, ...]
    headline: str
    explanation: str
    counts: tuple[int, int, int | None] | None  # Groups, pairs, optional route matches
    moments: tuple[Moment, ...]
    extra: tuple[str, ...]
    rooms: tuple[tuple, ...]
    measurements: tuple[tuple, ...]
    limits: tuple[str, ...]
    scenes: tuple[str, ...] = ()
    quality: tuple[tuple, ...] = ()
    detail_notes: tuple[str, ...] = ()
    changes: tuple[str, ...] = ()
    history: tuple[tuple, ...] = ()
    synthetic: bool = False


def _local(ms, zone):
    if zone is None:
        return datetime.fromtimestamp(ms / 1000, timezone.utc).astimezone()
    return datetime.fromtimestamp(ms / 1000, zone)


def _interval(a, b, zone):
    # Use seconds here. Rounding a counter reading down to the minute can
    # suggest a whole extra minute was measured.
    fmt = "%I:%M:%S %p" + (" %z" if _local(a, zone).utcoffset() != _local(b, zone).utcoffset() else "")
    return " – ".join(_local(t, zone).strftime(fmt).lstrip("0") for t in (a, b))


def _fraction(n, total):
    # Do not round a rare result to zero or a rare miss to 100%.
    if 0 < n < total:
        if n * 100 < total:
            return "under 1%"
        if n * 100 > 99 * total:
            return "over 99%"
    return f"{100*n/total:.0f}%"


def _missing_blocks(series):
    """Join adjacent measurement blocks with the same missing capability."""
    blocks = []
    for s in series:
        if s.interrupted:
            continue  # Already labelled as a reset, never bridge it.
        if not s.total:
            reason = "No settled checks were reported."
        elif not s.person and not s.scene:
            reason = "No usable person checks or scene replies."
        elif not s.person:
            reason = "No usable person checks. Motion or light readings still arrived."
        elif not s.scene:
            reason = "Person checks returned but no scene replies arrived."
        else:
            continue
        if blocks and blocks[-1][1:] == (s.start, reason):
            blocks[-1] = blocks[-1][0], s.end, reason
        else:
            blocks.append((s.start, s.end, reason))
    return blocks


def _observations(checks, rooms, a, b, zone):
    """Keep overlapping capabilities separate. Never turn counts into minutes."""
    by_room = defaultdict(list)
    measurements, warnings, quality, notes = [], [], [], []
    for sample in checks:
        if (sample.room not in rooms or type(sample.start) is not int or type(sample.end) is not int
                or not a <= sample.start < sample.end <= b or (sample.interrupted and sample.total)
                or not _valid(sample.total, sample.person, sample.scene)):
            raise ValueError("Invalid check interval or counter delta")
    for sample in sorted(checks, key=lambda s: (s.room, s.start)):
        series = by_room[sample.room]
        if series and series[-1].end > sample.start:
            raise ValueError("Do not count overlapping checks twice")
        series.append(sample)
        label, interval = _label(rooms[sample.room]), _interval(sample.start, sample.end, zone)
        if sample.interrupted:
            measurements.append((label, interval, "—", "—", "—"))
            warnings.append(f"{label} · {interval}. The session, settings or counters changed. "
                            "Checks in this interval are unknown and excluded.")
        else:
            measurements.append((label, interval, sample.total, sample.person, sample.scene))
    for key, series in by_room.items():
        total = sum(s.total for s in series)
        person = sum(s.person for s in series)
        scene = sum(s.scene for s in series)
        bounds = _interval(series[0].start, series[-1].end, zone)
        label = _label(rooms[key])
        if all(s.interrupted for s in series):
            continue
        blocks = _missing_blocks(series)
        # Bound the opening section. Keep every interval in the details.
        for first, last, reason in blocks[:2]:
            warnings.append(f"{label} · {_interval(first, last, zone)}. {reason}")
        if len(blocks) > 2:
            count = len(blocks) - 2
            unit = "block" if count == 1 else "blocks"
            warnings.append(f"{label} · See the check details for {count} more "
                            f"measurement {unit} with missing results.")
            notes.extend(f"{label} · {_interval(first, last, zone)}. {reason}"
                         for first, last, reason in blocks[2:])
        if total:
            quality.append((label, bounds, _fraction(person, total), _fraction(scene, total)))
            if len(series) > 1 and 0 < person < total and all(s.person for s in series):
                weak = min((s for s in series if s.total), key=lambda s: s.person / s.total)
                if weak.person < weak.total:
                    notes.append(f"{label} · Lowest share of usable person results · "
                                 f"{_interval(weak.start, weak.end, zone)} "
                                 f"({weak.person:,} of {weak.total:,}).")
        for x, y in pairwise(series):
            if x.end != y.start:
                warnings.append(f"{label} · {_interval(x.end, y.start, zone)}. Totals omit breaks "
                                "between measurements.")
    return by_room, tuple(measurements), tuple(quality), warnings, tuple(notes)


def _route_check(pair, hits, series, name):
    start, end = pair["first"][1], pair["second"][0]
    count = bisect_right(hits, end) - bisect_left(hits, start)
    if count:
        return "overlap", f"{name} also recorded a person between these sightings. Route unresolved."
    if not series:
        return "unknown", (f"No person was recorded in {name} between these sightings. "
                           "There are no check totals for that interval. The route is unresolved.")
    if any(s.interrupted and s.start < end and start < s.end for s in series):
        return "unknown", f"The counter readings for {name} cannot be compared across this pair."
    # A whole counter interval with zero usable person results matters even
    # when scene checks arrived. A positive delta cannot locate a sample.
    if any(s.person == 0 and s.start < end and start < s.end for s in series):
        return "unknown", f"This pair overlaps a period with no usable person checks in {name}."
    covered = sum(max(0, min(end, s.end) - max(start, s.start)) for s in series)
    if covered != end - start:
        return "unknown", f"Measurements in {name} do not span this pair."
    if not any(start <= s.start and s.end <= end and s.person for s in series):
        return "unknown", (f"The {name} checks were grouped too broadly. All usable results "
                           "could have fallen outside these sightings. The route is unresolved.")
    return "match", (f"No person detection in {name} between the two closest sightings. "
                     "A missed check or a different route could look the same.")


def _nearby_checks(pair, series, name, zone):
    start, end = pair["first"][1], pair["second"][0]
    touching = [s for s in series if s.start < end and start < s.end]
    if not touching or any(s.interrupted for s in touching):
        return ""
    if any(x.end != y.start for x, y in pairwise(touching)):
        return ""
    total = sum(s.total for s in touching)
    if not total:
        return ""
    usable = sum(s.person for s in touching)
    span = _interval(touching[0].start, touching[-1].end, zone)
    summary = f"{name} · {span}. Usable person results on {usable:,} of {total:,} checks. "
    inner = [s for s in touching if start <= s.start and s.end <= end]
    inside = sum(s.person for s in inner)
    if inside:
        unit = "result" if inside == 1 else "results"
        return (summary + f"Readings wholly between the sightings account for {inside:,} usable {unit}. "
                "These are check times. The camera could still miss a crossing.")
    return summary + "The readings cannot pinpoint which checks fell between the sightings."


def _room_totals(events, rooms):
    totals = defaultdict(Counter)
    for event in events:
        totals[event["room_id"]][event["type"]] += 1
    return tuple((_label(rooms.get(key, "Unnamed room")), row[PERSON], sum(row[k] for k in MOTION),
                  row[BRIGHT], row[DIM]) for key, row in totals.items())


def _at(ms, zone, offsets):
    fmt = "%I:%M %p" + (" %z" if offsets else "")
    return _local(ms, zone).strftime(fmt).lstrip("0")


def _scene_groups(events, rooms, zone, offsets):
    """Keep motion and light evidence even on nights without person sightings."""
    signals, lines = defaultdict(list), []
    for row in events:
        if row["type"] in (*MOTION, BRIGHT, DIM):
            signals[row["room_id"]].append(row)
    for key, rows in signals.items():
        label = _label(rooms.get(key, "Unnamed room"))
        for group in group_records(sorted(rows, key=lambda r: millis(r["at"])), 5):
            kinds = defaultdict(list)
            for row in group:
                kind = {BRIGHT: "Brightened", DIM: "Dimmed"}.get(row["type"], "Motion")
                kinds[kind].append(_at(millis(row["at"]), zone, offsets))
            words = []
            for name, times in kinds.items():
                if len(times) == 1:
                    words.append(f"{name} at {times[0]}.")
                else:
                    words.append(f"{name} · {len(times)} records, first at {times[0]}, last at {times[-1]}.")
            lines.append((millis(group[0]["at"]), f"{label} · " + " ".join(words)))
    return tuple(words for _, words in sorted(lines))


def _scene(pair, label, zone, show_offsets):
    def at(ms):
        return _at(ms, zone, show_offsets)
    words = [f"{label} brightened around {at(pair['brighter'])}."]
    movement = [at(t) for t in (pair["early_motion"], pair["late_motion"]) if t is not None]
    if movement:
        words.append("Motion was recorded around " + " and ".join(movement) + ".")
    words.append(f"The view dimmed around {at(pair['dimmer'])}.")
    return " ".join(words)


def _review(night, route, rooms, aliases, other, zone):
    a, b = window(night.morning, zone)
    source = night.report
    by_room, measured, quality, warnings, notes = _observations(night.checks, rooms, a, b, zone)
    if measured:
        if quality:
            warnings.append("Percentages show how often checks returned a result. "
                            "They cannot establish time in a room or exact outages.")
        keys = [route.origin, route.passage] + ([other.room] if other else [])
        for room in dict.fromkeys(aliases.get(k, k) for k in keys):
            if room in rooms and room not in by_room:
                warnings.append(f"{_label(rooms[room])} · No check totals available.")
    else:
        warnings.append("No check totals for this night. Missing records can mean missed observations.")
    when = " to ".join(_local(t, zone).strftime("%b %d · %I:%M %p %z").replace(" 0", " ")
                       for t in (a, b))
    result = analyze(source, a, b, route, rooms, aliases)
    story = describe(result, a, b, zone)
    offsets = _local(a, zone).utcoffset() != _local(b, zone).utcoffset()
    rows = source["events"] if "groups" in result else ()
    totals = _room_totals(rows, rooms)
    scenes = _scene_groups(rows, rooms, zone, offsets)
    limits = ["The cameras cannot confirm identity, direction, destination or time spent away.",
              "Motion lights, switches and light from another room can affect the result."]
    shared = dict(morning=night.morning, window=when, rooms=totals, measurements=measured,
                  scenes=scenes, quality=quality, detail_notes=notes)
    if result["reason"]:
        return Review(**shared, headline="Trip estimate unavailable", explanation=story["reason"],
                      warnings=tuple(warnings), counts=None, moments=(), extra=(), limits=tuple(limits))

    key = None
    if other is not None:
        key = aliases.get(other.room, other.room)
        if (key not in rooms or key in {aliases.get(r, r) for r in (route.origin, route.passage)}
                or type(other.since_ms) is not int or not _label(other.destination)):
            raise ValueError("Verify the alternative room and destination")
        if a < other.since_ms:
            key = None
            warnings.append("The alternative route was not verified for this whole night.")
    hits = sorted(millis(e["at"]) for e in source["events"]
                  if e["room_id"] == key and e["type"] == PERSON)
    moments = []
    for pair, entry in zip(result["pairs"], story["entries"], strict=True):
        outcome, note, checks = "pair", "", ""
        if key is not None:
            outcome, note = _route_check(pair, hits, by_room[key], _label(rooms[key]))
            checks = _nearby_checks(pair, by_room[key], _label(rooms[key]), zone)
        scene = _scene(pair, result["passage"], zone, offsets)
        moments.append(Moment(entry["clocks"], entry["gap"], scene, entry["observed"],
                              entry["context"], outcome, note, checks))

    groups, n = result["groups"], result["count"]
    headline = story["headline"] if n else "No matching passage pairs"
    explanation = (f"{result['passage']} recorded {groups} group{'s' if groups != 1 else ''} "
                   "of person sightings. ")
    matches = None
    if key is not None:
        other_name = _label(rooms[key])
        destination = _label(other.destination)
        overlap = sum(m.outcome == "overlap" for m in moments)
        unknown = sum(m.outcome == "unknown" for m in moments)
        matches = n - overlap - unknown
        if not any(s.person for s in by_room[key]) or (unknown and not matches):
            matches = None
        if matches:
            headline = f"{matches} possible {destination} trip" + ("s" if matches != 1 else "")
        elif n:
            headline = "No clear route match" if matches == 0 else "Route estimate unavailable"
        if n:
            explanation += f"The timing and light rules matched {n} pair{'s' if n != 1 else ''}. "
        if n > overlap:
            explanation += (f"For {n - overlap} of {n}, {other_name} recorded no person between "
                            "the closest sightings. A missed detection could look the same. ")
        if overlap:
            portion = "the same interval" if n == 1 else f"{overlap} of the {n} intervals"
            explanation += f"{other_name} also recorded a person during {portion}. "
        if unknown:
            explanation += f"Pairs without enough checks to compare · {unknown}. "
        limits.append(f"The {destination} estimate needs usable {other_name} checks spanning the "
                      "pair, at least one measured block entirely between sightings and no person "
                      "detection there during the gap. Even a match can miss a crossing.")
    if n:
        if n == 1:
            explanation += f"The closest sightings were {story['elapsed']} apart. "
        else:
            explanation += f"The gaps between closest sightings across all {n} pairs total {story['elapsed']}. "
        explanation += "Actual time away is unknown."
    else:
        explanation += "Trip count and time away are unknown."
    if result["unpaired"]:
        limits.append(f"Unpaired groups in {result['passage']} · {result['unpaired']}. "
                      "A missed return can change the count.")
    return Review(**shared, headline=headline, explanation=explanation.strip(),
                  warnings=tuple(warnings), counts=(groups, n, matches), moments=tuple(moments),
                  extra=tuple(story["single"]), limits=tuple(limits))


def _middle(night, route, rooms, aliases, zone):
    """Recompute on a fixed local window. Never treat the last event as an outage."""
    def boundary(hour):
        when = datetime.combine(night.morning, datetime.min.time()).replace(hour=hour, tzinfo=zone)
        return int(when.timestamp()) * 1000
    a, b = boundary(0), boundary(5)
    if b - a != 5 * 3_600_000:
        return None
    rows = [r for r in night.report["events"] if a <= millis(r["at"]) < b]
    result = analyze(dict(night.report, events=rows), a, b, route, rooms, aliases)
    return result.get("groups")


def build(night: Night, route: Route, rooms, aliases, *, other: Alternative | None = None,
          previous=(), zone=None) -> Review:
    """Compare a bounded consecutive series, newest first, with explicit missing nights.

    Supply complete individual event windows for one settings snapshot and
    one verified layout. Use the host's local timezone or an explicit zone.
    """
    current = _review(night, route, rooms, aliases, other, zone)
    previous = tuple(previous)
    earlier, history = [], []
    version = night.report.get("settings_version")
    if previous and not version:
        raise ValueError("A comparison requires a single verified settings revision")
    for i, prior in enumerate(previous, 1):
        if i >= 15 or prior.morning != night.morning - timedelta(days=i):
            raise ValueError("Use consecutive earlier mornings within the archive limit")
        if version != prior.report.get("settings_version"):
            raise ValueError("Room settings changed during the comparison")
        row = _review(prior, route, rooms, aliases, other, zone)
        earlier.append(row)
        label = row.morning.strftime("%b %d, %Y")
        history.append((label, row.counts, row.explanation if row.counts is None else ""))
    changes = []
    comparable = [r for r in earlier if r.counts is not None]
    if current.counts is not None and comparable:
        counts = [r.counts[0] for r in comparable]
        group = current.counts[0]
        spread = str(min(counts)) if min(counts) == max(counts) else f"{min(counts)}–{max(counts)}"
        previous_text = ("One earlier night" if len(counts) == 1 else f"{len(counts)} earlier nights")
        changes.append(f"Passage sighting groups · {group} this night. {previous_text} "
                       f"with passage records had {spread}.")
        if earlier[0].counts is not None:
            now = _middle(night, route, rooms, aliases, zone)
            then = _middle(previous[0], route, rooms, aliases, zone)
            if now and then:
                changes.append(f"From midnight to 5 AM, there were {now} groups compared with "
                               f"{then} the previous night.")
        changes.append("Matching clock hours cannot correct for missed checks. "
                       "Changes in recorded activity may reflect changes in visibility.")
    skipped = len(earlier) - len(comparable)
    if skipped:
        changes.append(f"Earlier nights omitted from the comparison · {skipped}. See the reasons below.")
    if any(bool(row.measurements) != bool(current.measurements) for row in comparable):
        changes.append("Check totals exist for only some nights. The same route may have been missed "
                       "or harder to rule out on a night without measurements.")
    return replace(current, changes=tuple(changes), history=tuple(history))
