"""Review paired passage sightings from one event window, without asserting travel.

Inputs are individual, canonicalized records from night.legacy_report. Timing
limits describe this version of a review rule. They have no calibration claim.
"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import unicodedata

from .history import millis, unique_fields

MINUTE = 60_000
JOIN = 90_000
BRIEF = 2 * MINUTE
LIGHT = 90_000
NEARBY = 2 * MINUTE
MIN_GAP, MAX_GAP = 2 * MINUTE, 20 * MINUTE
EDGE_MOTION = 45_000
PERSON = "person_detected"
MOTION = ("motion_in_view", "doorway_motion")
BRIGHT, DIM = "view_brighter", "view_darker"
METHOD = "passage-pairs-v1"


@dataclass(frozen=True)
class Route:
    origin: str
    passage: str
    since_ms: int
    other_room: str | None = None

    def __post_init__(self):
        ids = (self.origin, self.passage) + (() if self.other_room is None else (self.other_room,))
        for name in ids:
            if (not isinstance(name, str) or not 1 <= len(name) <= 64 or name != name.strip()
                    or any(unicodedata.category(c).startswith("C") for c in name)):
                raise ValueError("Use stable room IDs.")
        if len(set(ids)) != len(ids) or type(self.since_ms) is not int:
            raise ValueError("Choose different rooms and a verified start time.")

    @classmethod
    def load(cls, path):
        data = json.loads(path.read_text("utf-8-sig"), object_pairs_hook=unique_fields)
        if (not isinstance(data, dict) or data.keys() - {"other_room"} != {"origin", "passage", "since"}
                or "other_room" in data and not isinstance(data["other_room"], str)
                or not isinstance(data["since"], str)):
            raise ValueError("Invalid passage configuration.")
        return cls(data["origin"], data["passage"], millis(data["since"]), data.get("other_room"))


def _label(value):
    return " ".join("".join(" " if unicodedata.category(c).startswith("C") else c
                            for c in value).split())[:100]


@dataclass(frozen=True)
class Notice:
    when: int
    room: str
    kind: str
    source: str
    direction: str | None


class Index:
    """Bound lookups to the candidate interval even on a busy night."""
    def __init__(self, events):
        self.events = events
        self.times = [e.when for e in events]

    def between(self, a, b):
        return self.events[bisect_left(self.times, a):bisect_right(self.times, b)]

    def previous(self, at, limit):
        i = bisect_right(self.times, at) - 1
        if i >= 0 and self.times[i] >= at - limit:
            return self.events[i]

    def following(self, at, limit):
        i = bisect_left(self.times, at)
        if i < len(self.times) and self.times[i] <= at + limit:
            return self.events[i]


def _groups(events):
    groups = []
    for hit in events:
        if not groups or hit.when - groups[-1][-1].when > JOIN:
            groups.append([])
        groups[-1].append(hit)
    return groups


def _candidate(left, right, passage, origin, bright, dim):
    a, b, c, d = left[0].when, left[-1].when, right[0].when, right[-1].when
    if max(b-a, d-c) > BRIEF or not MIN_GAP <= c-b <= MAX_GAP:
        return
    up, down = bright.previous(a, LIGHT), dim.following(d, LIGHT)
    if not up or not down or dim.between(up.when, d) or bright.between(d, down.when):
        return
    if origin.between(b, c):
        return
    # Do not stitch a pair across different cameras watching the same room.
    if len({up.source, down.source, *(hit.source for hit in left + right)}) != 1:
        return
    motion = [e for e in passage.between(up.when, down.when) if e.kind in MOTION]
    if any(b + EDGE_MOTION < e.when < c - EDGE_MOTION for e in motion):
        return
    # Pixel directions are not mapped to physical travel. Repeated same-way
    # cues or conflicting directions at a single end weaken a return reading.
    early = [e for e in motion if e.when <= b + EDGE_MOTION]
    late = [e for e in motion if e.when >= c - EDGE_MOTION]
    directions = [{e.direction for e in side if e.source == up.source and e.direction} for side in (early, late)]
    if any(len(side) > 1 for side in directions) or directions[0] & directions[1]:
        return
    before, after = origin.previous(a-1, NEARBY-1), origin.following(d+1, NEARBY-1)
    return dict(first=[a, b], second=[c, d], brighter=up.when, dimmer=down.when,
                early_motion=early[0].when if early else None, late_motion=late[0].when if late else None,
                before=before.when if before else None, after=after.when if after else None,
                between_ms=c-b, span_ms=d-a)


def analyze(report, start_ms, end_ms, route, rooms, aliases):
    """Summarize one complete window. Never fill gaps from another room."""
    origin, passage = (aliases.get(name, name) for name in (route.origin, route.passage))
    def unavailable(message):
        return dict(method=METHOD, reason=message, count=None, between_ms=None, span_ms=None)

    if origin not in rooms or passage not in rooms or origin == passage:
        return unavailable("Check the two rooms in the passage settings.")
    if start_ms < route.since_ms:
        return unavailable("This window starts before the room layout was verified.")
    if start_ms >= end_ms or report["as_of_ms"] < end_ms:
        return unavailable("Choose a completed window to review possible trips.")
    if not report["history"].get("persistent") or report["history"].get("status") != "ok":
        return unavailable("The history is temporary or storage reported a problem.")
    days = report["history"].get("retention_days")
    if days and start_ms <= report["history"].get("event_cutoff_ms", report["as_of_ms"] - days * 86_400_000):
        return unavailable("Part of the selected window is outside the retained history.")
    rows = report["events"]
    if len({e["id"] for e in rows}) != len(rows) or any("count" in e or "first_at" in e for e in rows):
        return unavailable("Passage review needs distinct, individual records.")
    events = [Notice(millis(e["at"]), e["room_id"], e["type"], e["source_id"], e.get("direction")) for e in rows]
    if any(not start_ms <= e.when < end_ms for e in events):
        return unavailable("Records fall outside the selected window.")
    events.sort(key=lambda e: e.when)
    if not events:
        return unavailable("No records were available for this window.")
    hallway = [e for e in events if e.room == passage]
    groups = _groups(e for e in hallway if e.kind == PERSON)
    if not groups:
        return unavailable(f"No person detections were recorded in {_label(rooms[passage])}.")
    main = Index([e for e in events if e.room == origin and e.kind == PERSON])
    lights = [Index([e for e in hallway if e.kind == signal]) for signal in (BRIGHT, DIM)]
    path, all_rooms = Index(hallway), Index(events)
    matches = {}
    for i, (left, right) in enumerate(zip(groups, groups[1:])):
        candidate = _candidate(left, right, path, main, *lights)
        if candidate:
            matches[i] = candidate

    # Reject both alternatives if they would reuse a pass. No choice of a
    # convenient pairing order can increase the total.
    used, pairs = set(), []
    for i, pair in matches.items():
        if i-1 in matches or i+1 in matches:
            continue
        used.update((i, i+1))
        other = defaultdict(Counter)
        for e in all_rooms.between(pair["first"][0], pair["second"][1]):
            if e.room != passage and (e.kind == PERSON or e.kind in MOTION):
                other[e.room]["person" if e.kind == PERSON else "motion"] += 1
        pair["other_person"] = any(counts["person"] for room, counts in other.items() if room != origin)
        pair["other"] = [dict(room=_label(rooms.get(room, room)), person=counts["person"], motion=counts["motion"])
                         for room, counts in other.items()]
        pairs.append(pair)
    unpaired = [g for i, g in enumerate(groups) if i not in used]
    sightings = defaultdict(list)
    for e in events:
        if e.kind == PERSON:
            sightings[e.room].append(e.when)
    nearby = []
    for g in unpaired:
        before = main.previous(g[0].when, NEARBY)
        after = main.following(g[-1].when, NEARBY)
        if before and after and before.when < g[0].when <= g[-1].when < after.when:
            nearby.append([before.when, g[0].when, g[-1].when, after.when])

    return dict(method=METHOD, reason=None, origin=_label(rooms[origin]), passage=_label(rooms[passage]),
                groups=len(groups), unpaired=len(unpaired), single_groups=nearby, pairs=pairs,
                other_person=sum(p["other_person"] for p in pairs),
                sightings=[dict(room=_label(rooms.get(room, room)), first=times[0], last=times[-1],
                                count=len(times)) for room, times in sightings.items()],
                count=len(pairs), between_ms=sum(p["between_ms"] for p in pairs) if pairs else None,
                span_ms=sum(p["span_ms"] for p in pairs) if pairs else None,
                near_both=sum(p["before"] is not None and p["after"] is not None for p in pairs))


def _number(n, word):
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def _elapsed(ms):
    minutes, seconds = divmod((ms + 500) // 1000, 60)
    return f"{minutes} min {seconds:02d} sec"


def describe(review, start_ms, end_ms, zone=None, *, sampled=False):
    """One host-local account for both the paired browser and saved text."""
    def local(ms):
        if zone is None:
            return datetime.fromtimestamp(ms / 1000, timezone.utc).astimezone()
        return datetime.fromtimestamp(ms / 1000, zone)

    offsets = local(start_ms).utcoffset() != local(end_ms).utcoffset()

    def at(ms):
        return local(ms).strftime("%I:%M:%S %p" + (" %z" if offsets else "")).lstrip("0")

    def sighting(times):
        a, b = times
        return "at " + at(a) if at(a) == at(b) else f"at {at(a)} and {at(b)}"

    if review["reason"]:
        return dict(method=METHOD, reason=review["reason"] + " Trip count and time away are unknown.")

    home, hall = review["origin"], review["passage"]
    n, groups, others = review["count"], review["groups"], review["unpaired"]
    def short(ms):
        return local(ms).strftime("%I:%M %p" + (" %z" if offsets else "")).lstrip("0")

    times = [dict(room=room["room"], count=room["count"], first=at(room["first"]), last=at(room["last"]),
                  first_minute=short(room["first"]), last_minute=short(room["last"]))
             for room in review["sightings"]]

    entries = []
    for pair in review["pairs"]:
        a, b = pair["first"]
        c, d = pair["second"]
        observed = [f"{hall} brightened at {at(pair['brighter'])}."]
        for x, y, motion, again in ((a, b, pair["early_motion"], ""), (c, d, pair["late_motion"], " again")):
            if motion is not None and motion < x:
                observed.append(f"There was motion at {at(motion)}.")
            observed.append(f"A person was detected{again} {sighting((x, y))}.")
            if motion is not None and motion >= x:
                observed.append(f"There was motion at {at(motion)}.")
        observed.append(f"The view dimmed at {at(pair['dimmer'])}.")
        context = []
        if pair["before"] is not None:
            context.append(f"{home} recorded a person at {at(pair['before'])} before the pair.")
        if pair["after"] is not None:
            context.append(f"{home} recorded a person at {at(pair['after'])} after the pair.")
        for item in pair["other"]:
            signals = []
            if item["person"]:
                signals.append(_number(item["person"], "person detection"))
            if item["motion"]:
                signals.append(_number(item["motion"], "motion event"))
            period = ("from the first sighting through the last, including both groups"
                      if sampled else "during this period")
            context.append(f"{item['room']} also recorded {' and '.join(signals)} {period}.")
        entries.append(dict(title=f"{hall} at {at(b)} and {at(c)}", clocks=f"{short(b)} and {short(c)}",
                            gap=_elapsed(pair["between_ms"]), observed=" ".join(observed), context=" ".join(context)))

    single = [f"{home} recorded a person at {at(a)}, {hall} {sighting((b, c))}, then {home} at {at(d)}. "
              "Only one passage group was recorded." for a, b, c, d in review["single_groups"][:3]]
    limits = ["Motion lights, switches and light spilling from nearby rooms can change the view. "
              "Multiple rooms can report activity at once. The cameras cannot link sightings to one person.",
              ("The checks above cannot establish continuous coverage. A return may be missed." if sampled else
               "Coverage is unknown. A missed crossing or a trip beyond the window can change the total.")]
    if others:
        limits.insert(0, f"{_number(others, 'passage group')} " + ("was" if others == 1 else "were") +
                      " left unpaired. A single group can reflect a missed return, "
                      "a short movement or a longer stay elsewhere.")
    if n:
        headline = _number(n, "possible trip")
        elapsed = _elapsed(review["between_ms"])
        near = review["near_both"]
        explanation = (f"The gaps between the closest sightings in each pair total {elapsed}. "
                       f"Using the first and last detections instead gives {_elapsed(review['span_ms'])}. "
                       "Both describe the recorded times. Actual time away could be shorter or longer.")
        meaning = (f"The pairs could reflect leaving and returning through {hall}. "
                   "Direction and destination are uncertain. Waiting, turning back or different people can look similar.")
        support = (f"{home} recorded a person within two minutes before and after {near} of the {n} pairs."
                   if near else f"No pair had {home} person detections within two minutes of both ends.")
        if review["other_person"]:
            limits.insert(0, f"Other rooms also recorded person detections during {review['other_person']} "
                          f"of the {n} pairs.")
        limits.insert(0, support)
    else:
        headline, elapsed = "No matching pairs", None
        explanation = "These records do not support a trip count or duration. Trips may have been missed."
        meaning = ""
    return dict(method=METHOD, reason=None, times=times, headline=headline, elapsed=elapsed,
                passage=hall, unpaired=others, count=n, between_ms=review["between_ms"], span_ms=review["span_ms"],
                groups=f"{hall} had {_number(groups, 'group')} of person detections.",
                away=f"Total time out of {home} is unknown.", explanation=explanation, meaning=meaning,
                entries=entries, single=single, limits=limits, rule=(
                    "Group detections up to 90 seconds apart. Look for two neighboring groups, each up to two "
                    "minutes long, separated by 2 to 20 minutes. Require brightening just before and dimming "
                    "just after, within 90 seconds. Exclude conflicting activity and count each group at most once. "
                    "These timing choices are experimental."))


def text_lines(story):
    """Keep the short account above the existing detailed record tables."""
    lines = ["Passage review | Experimental | Hub local time"]
    if story["reason"]:
        return lines + [story["reason"]]
    for item in story["times"]:
        when = "at " + item["first"]
        if item["first"] != item["last"]:
            when = f"first at {item['first']}, last at {item['last']}"
        lines.append(f"{item['room']} recorded {_number(item['count'], 'person detection')}, {when}.")
    lines.extend([story["groups"], "", story["headline"], story["away"], story["explanation"]])
    if story["meaning"]:
        lines.append(story["meaning"])
    lines.extend(story["limits"])
    for n, entry in enumerate(story["entries"], 1):
        lines.extend(["", f"{n}. {entry['title']} | {entry['gap']} between groups", entry["observed"]])
        if entry["context"]:
            lines.append(entry["context"])
    if story["single"]:
        lines.extend(["", "Other sequences outside the count (up to three)"] + story["single"])
    return lines + ["", "How the count works | " + story["method"], story["rule"]]
