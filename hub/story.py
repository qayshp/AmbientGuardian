"""Caregiver account of a single completed night. No network access or images."""
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime
from itertools import pairwise
import re
from statistics import median

from .history import millis
from .night_checks import (INTERRUPTIONS, LIMITED_PERSON, NEW_SESSION, NO_REPLY, NO_SCENE,
                           OFF_SCHEDULE, SCENE_ONLY, UNMEASURED)
from . import outings
from .passage import BRIGHT, DIM, MINUTE, MOTION, PERSON, _label
from .route_review import assess

QUARTER = 15 * MINUTE
MARGIN = 90_000  # Show nearby observations without extending a movement period.
# Per-quarter-hour check coverage shown with the room chart. Signals and
# coverage stay separate: a recorded signal remains visible during a gap.
MISSING_REPLIES = {UNMEASURED, NO_REPLY, OFF_SCHEDULE, NEW_SESSION}
SCENE_FALLBACK = {SCENE_ONLY, LIMITED_PERSON, "Few scene replies and no usable person checks.",
                  "Limited person and scene checks."}
PERSON_ONLY = {NO_SCENE, "Limited scene replies."}
COVERAGE_RANK = {"p": 0, "?": 1, "s": 2, "m": 3}


def _clock(start, end, zone):
    def local(ms):
        if zone is None:
            return datetime.fromtimestamp(ms / 1000).astimezone()
        return datetime.fromtimestamp(ms / 1000, zone)
    fmt = "%I:%M %p" + (" %z" if local(start).utcoffset() != local(end).utcoffset() else "")
    return lambda ms: local(ms).strftime(fmt).lstrip("0")


def _names(names):
    items = list(dict.fromkeys(names))
    if len(items) > 3:
        return f"{len(items)} rooms"
    return " and ".join(items) if len(items) < 3 else f"{items[0]}, {items[1]} and {items[2]}"


def _duration(delta):
    hours, minutes = divmod((delta + MINUTE // 2) // MINUTE, 60)
    return (f"{hours} hr " if hours else "") + f"{minutes} min"


def _room_list(rows, kinds):
    return _names(_label(row["room_label"]) for row in rows if row["type"] in kinds)


def movement_groups(rows, times):
    """Motion onsets in time order, shared by the nightly and weekly views."""
    periods = []
    for row, t in zip(rows, times):
        if row["type"] not in MOTION:
            continue
        if not periods or t - periods[-1][-1] >= QUARTER:
            periods.append([])
        periods[-1].append(t)
    return periods


def movement_timing(rows, start):
    """One rule for the seven-night view and longer-lived movement numbers."""
    # Group the whole night before the midnight cut. A continuing burst
    # cannot count as another start. Compare instants before rounding.
    groups = movement_groups(rows, [millis(e["at"]) for e in rows])
    starts = [group[0] for group in groups if group[0] >= start + 120 * MINUTE]
    intervals = [b - a for a, b in pairwise(starts)]
    gap = max(((b[0] - a[-1], a[-1], b[0]) for a, b in pairwise(groups)), default=None)

    def minutes(delta):
        return int((delta + MINUTE // 2) // MINUTE)

    return dict(groups=groups, starts=starts, minutes=[minutes(delta) for delta in intervals],
                median=minutes(median(intervals)) if intervals else None, longest=gap,
                gap=minutes(gap[0]) if gap else None)


def _movement(rows, times, clock):
    periods = movement_groups(rows, times)
    out = []
    for group in periods:
        a, b = group[0], group[-1]
        nearby = rows[bisect_left(times, a - MARGIN):bisect_right(times, b + MARGIN)]
        rooms = _room_list(nearby, MOTION)
        seen = _room_list(nearby, (PERSON,))
        light = _room_list(nearby, (BRIGHT, DIM))
        note = [f"A person was detected in {seen}." if seen else "No nearby person detection was recorded."]
        if light:
            note.append(f"Light levels changed in {light}.")
        out.append(dict(start=clock(a), end=clock(b), title=rooms, note=" ".join(note), motion=len(group)))
    pauses = [dict(start=clock(left[-1]), end=clock(right[0]), duration=_duration(right[0]-left[-1]))
              for left, right in pairwise(periods)]
    return periods, out, pauses


def _account(groups, rows, times, midnight, clock, other, other_label):
    if not rows:
        return "No records were available. Activity is unknown."
    if not groups:
        return ("The cameras recorded signals but no motion events. Person detections or changes in light "
                "alone cannot establish movement or rest.")
    first, last = groups[0][0], groups[-1][-1]
    after = [g for g in groups if g[0] >= midnight]
    if first < midnight and after:
        evening = max(t for group in groups for t in group if t < midnight)
        text = [f"The last motion before midnight was at {clock(evening)}."]
        if len(after) == 1:
            text.append(f"One period of movement began after midnight, at {clock(after[0][0])}.")
        else:
            text.append(f"After midnight there were {len(after)} periods of movement, "
                        f"starting at {clock(after[0][0])}.")
        nearby = sum(any(row["room_id"] == other and row["type"] == PERSON for row in
                         rows[bisect_left(times, g[0]-MARGIN):bisect_right(times, g[-1]+MARGIN)])
                     for g in after)
        if nearby:
            text.append(f"{other_label} recorded a person in or near {nearby} "
                        f"of those periods." if len(after) > 1 else
                        f"{other_label} also recorded a person around that time.")
    elif first == last:
        text = [f"Motion was recorded at {clock(first)}."]
    else:
        text = [f"Motion was recorded from {clock(first)} to {clock(last)} "
                f"in {len(groups)} period{'s' if len(groups) != 1 else ''}."]
    breaks = [(right[0] - left[-1], left[-1], right[0]) for left, right in pairwise(groups)]
    if breaks:
        delta, a, b = max(breaks)
        text.append(f"The longest gap between motion records was {_duration(delta)}, "
                    f"from {clock(a)} to {clock(b)}.")
    if times[-1] - last >= QUARTER:
        text.append(f"The final record was in {_label(rows[-1]['room_label'])} at {clock(times[-1])}.")
    text.append("Gaps cannot establish sleep.")
    return " ".join(text)


def interruptions(checks, clock):
    """Bound the preview to the longest missed or interrupted interval per room."""
    grouped = {}
    for i, room in enumerate(checks["rooms"], 1):
        candidates = (g for g in checks["gaps"] if g["index"] == i and g["reason"] in INTERRUPTIONS)
        gap = max(candidates, key=lambda g: g["end"] - g["start"], default=None)
        if gap:
            key = gap["start"], gap["end"], gap["reason"]
            grouped.setdefault(key, []).append(room["label"])
    return " ".join(f"{_names(group)} · {clock(a)} to {clock(b)}. {why}"
                    for (a, b, why), group in sorted(grouped.items()))


def _coverage(checks):
    if not checks:
        return "Earlier camera checks are unavailable. Some activity may be missing."
    rooms = checks["rooms"]
    attempts = sum(r["total"] for r in rooms)
    if not attempts:
        return "No camera checks are available for these rooms. Recorded events may be incomplete."
    notes = []
    if any(g["reason"] in INTERRUPTIONS for g in checks["gaps"]):
        notes.append("Some checks are missing or interrupted. Activity may have gone unobserved.")
    silent = [r["label"] for r in rooms if not r["scene"] and not r["person"]]
    if silent:
        notes.append("No usable checks in " + _names(silent) + ".")
    weak = [r["label"] for r in rooms if r["total"] and r["scene"] and r["person"] * 2 < r["total"]]
    if weak:
        notes.append("Scene readings came through, but fewer than half the person checks were usable in "
                     + _names(weak) + ".")
    if not notes:
        notes.append("Some minutes had limited checks. Expand for rooms and times." if checks["gaps"] else
                     "Cameras sampled the night and could still have missed a crossing.")
    return " ".join(notes)


def _track_coverage(checks, index, room, start, ticks, replay):
    """Classify each quarter-hour for one room: p person, s scene-only, m missing, ? unknown."""
    length = len(ticks)
    if replay or not room or not (room.get("total", 0) or room.get("person", 0) or room.get("scene", 0)):
        return "?" * length
    codes = ["p"] * length
    for gap in checks.get("gaps", []):
        if gap["index"] != index:
            continue
        reason = gap["reason"]
        if reason in MISSING_REPLIES:
            code = "m"
        elif reason in SCENE_FALLBACK:
            code = "s"
        elif reason in PERSON_ONLY:
            # Person checks remain usable; only the scene reply is limited.
            continue
        else:
            code = "?"
        a, b = max(gap["start"], start), min(gap["end"], start + length * QUARTER)
        if b <= a:
            continue
        for i in range((a - start) // QUARTER, (b - start - 1) // QUARTER + 1):
            if COVERAGE_RANK[code] > COVERAGE_RANK[codes[i]]:
                codes[i] = code
    return "".join(codes)


def build(report, start, end, keys, checks, series, *, replay=False, zone=None):
    """Summarize individual observations. Never infer device identity from a display label."""
    rows = report["events"]
    clock = _clock(start, end, zone)
    labels = tuple(r["label"] for r in checks["rooms"])
    times = [millis(e["at"]) for e in rows]
    groups, periods, pauses = _movement(rows, times, clock)
    ticks = [clock(t) for t in range(start, end, QUARTER)]
    bins = {key: [0] * len(ticks) for key in keys}
    for row, t in zip(rows, times):
        if row["room_id"] in bins:
            k = row["type"]
            bins[row["room_id"]][(t-start)//QUARTER] |= 1 if k in MOTION else 2 if k == PERSON else 4
    # If there are several signals, person and motion take precedence over light.
    rooms = checks.get("rooms") or []
    tracks = [dict(label=label, bins="".join(".MPBLMPB"[value] for value in bins[key]),
                   coverage=_track_coverage(checks, i, rooms[i-1] if i-1 < len(rooms) else None,
                                            start, ticks, replay))
              for i, (key, label) in enumerate(zip(keys, labels), 1)]
    healthy = report["history"].get("status") == "ok" and not report["history"].get("unsaved_dropped")
    trips = []
    midnight = start + 120*MINUTE
    summary = _account(groups, rows, times, midnight, clock, keys[2], labels[2])
    if healthy:
        # A reconstruction lacks per-check evidence. Do not recompute or change
        # the saved estimate. The dated context supplies observational detail.
        visits = [] if replay else outings.periods(rows, keys[1], midnight, end, checks)
        if visits:
            summary += " " + outings.account(visits, labels[1], clock)
        edges = {pair for visit in visits if (pair := visit.sightings())}
        for item in assess(rows, keys, labels, None if replay else checks, series, clock, paired_edges=edges):
            trips.append(dict(start=clock(item["first"]), end=clock(item["last"]),
                              status=item["status"], note=item["note"]))
    return dict(summary=summary,
                coverage=_coverage(checks), periods=periods, pauses=pauses, trips=trips,
                tracks=tracks, labels=ticks, replay=replay)


def lines(story):
    counts = Counter(t["status"] for t in story["trips"])
    verdicts = [f'{counts["Possible"]} possible' if counts["Possible"] else "Estimate unavailable"]
    for key, wording in (("Review", "to review"), ("Excluded", "excluded"), ("Unresolved", "unresolved")):
        if counts[key]:
            verdicts.append(f"{counts[key]} {wording}")
    out = ["Night in review | v2", "Coverage | " + story["coverage"], "Summary | " + story["summary"],
           "Bathroom trips | " + " | ".join(verdicts)]
    for item in story["trips"]:
        out.append(f'Trip | {item["start"]} to {item["end"]} | {item["status"]} | {item["note"]}')
    for item in story["periods"]:
        n = item["motion"]
        out.extend([f'Movement | {item["start"]} to {item["end"]} | {n} motion event'
                    + ("s" if n != 1 else "") + " | " + item["title"], "Observed | " + item["note"]])
    for item in story["pauses"]:
        out.append(f'Pause | {item["start"]} to {item["end"]} | {item["duration"]}')
    out.append("Timeline | " + " | ".join(story["labels"][::4]))
    out.append("Key | M motion, P person, B both, L light only, . no record")
    for row in story["tracks"]:
        bins = row["bins"]
        out.append("Track | " + " ".join(bins[i:i+4] for i in range(0, len(bins), 4)) + " | " + row["label"])
        coverage = row.get("coverage") or "?" * len(bins)
        out.append("Checks | " + " ".join(coverage[i:i+4] for i in range(0, len(coverage), 4)))
    return out + ["End of review"]


def replay(report, start, end, keys, current, original, copy):
    """Reconstruct an older measured night only while its detailed tables match.

    The original was saved without the point buffer. Preserve its warnings and
    never issue a supported count from a reconstruction.
    """
    tables = "\nRooms with records\n"
    # A previous verdict may depend on an in-memory positive that was never
    # a new onset in the timeline. Do not override any existing decisions.
    if (not report["events"] or report["history"]["status"] != "ok"
            or "\nNo matching pairs\n" not in copy or "\nPair 1 | " in copy
            or tables not in copy or original.partition(tables)[2] != copy.partition(tables)[2]
            or "\nStorage reported a problem." in copy):
        return None
    saved = copy.partition("\nCamera checks | Hub local time\n")[2].splitlines()
    rooms = []
    for i, (row, room) in enumerate(zip(saved, current["rooms"]), 1):
        match = re.fullmatch(rf"Room {i} \| (\d+) of (\d+) person checks usable \| (\d+) scene replies \| (.+)", row)
        if not match or match[4] != room["label"]:
            return None
        rooms.append(dict(label=room["label"], person=int(match[1]), total=int(match[2]), scene=int(match[3])))
    if len(rooms) != 3:
        return None
    result = build(report, start, end, keys, dict(rooms=rooms, gaps=[]), {}, replay=True)
    if all(room["person"] * 2 >= room["total"] for room in rooms):
        result["coverage"] = "Detailed camera checks cannot be reconstructed. Some activity may be missing."
    return result


def followup(report, start, end, zone=None):
    """Separate post-cutoff context. Never merge these observations into the night."""
    if report["history"].get("status") != "ok":
        return "The archive reported a problem. Morning activity is unknown."
    clock = _clock(start, end, zone)
    rows = report["events"]
    until = min(report["as_of_ms"], end)
    if until <= start:
        return ""
    span = f"{clock(start)} to {clock(until)}"
    if not rows:
        return f"{span} · No records were available. Activity is unknown."
    motion = [row for row in rows if row["type"] in MOTION]
    first = (motion or rows)[0]
    label = "First motion" if motion else "First record"
    note = f'{span} · {label} in {_label(first["room_label"])} at {clock(millis(first["at"]))}.'
    if len(motion) > 1:
        note += f' The latest motion in this window was in {_label(motion[-1]["room_label"])} at {clock(millis(motion[-1]["at"]))}.'
    elif motion:
        note += " No further motion was recorded in this window."
    else:
        note += " No movement was recorded."
    seen = _room_list(rows, (PERSON,))
    if seen:
        note += f" Person detections in {seen}."
    return note
