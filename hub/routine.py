"""Experimental changes in recorded activity, never sleep or identity estimates."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
import re

from .history import millis
from .passage import MINUTE, MOTION, PERSON, _label
from .story import MARGIN, _clock, _duration, movement_groups

HOUR = 60 * MINUTE
EVENING = 4 * HOUR     # 18:00, four hours before the normal report
MORNING = 105 * MINUTE  # 08:45
LULL = HOUR
REPEAT_LIMIT = 75 * MINUTE
APPROACH = 20 * MINUTE  # A stop along the way is possible.
ENTRY = 3 * MINUTE
STEP = 2_000  # Do not infer direction from detections in the same polling interval.


@dataclass(frozen=True)
class Period:
    start: int
    end: int
    active: int
    person: bool

    def sustained(self, span=8, active=4):
        return self.person and self.end - self.start >= span * MINUTE and self.active >= active


def _periods(rows):
    """Use the same 15-minute split as the story, across both report boundaries."""
    times = [millis(row["at"]) for row in rows]
    people = defaultdict(list)
    for row, t in zip(rows, times):
        if row["type"] == PERSON:
            people[row["room_id"]].append(t)
    corroborated = set()
    for row, t in zip(rows, times):
        if row["type"] in MOTION:
            hits = people[row["room_id"]]
            i = bisect_left(hits, t - MARGIN)
            if i < len(hits) and hits[i] <= t + MARGIN:
                corroborated.add(t)
    return [Period(group[0], group[-1], len({t // MINUTE for t in group}),
                   not corroborated.isdisjoint(group)) for group in movement_groups(rows, times)]


def _losses(copy, start, end, zone):
    """Separate explicit losses from sparse minutes and unmeasured historical intervals."""
    if not copy or "\nCamera checks | Hub local time\n" not in copy:
        return [], set()
    # Key by displayed hub minute, including the offset on a clock-change night.
    stamps = {}
    for ms in range(start, end + 1, MINUTE):
        dt = datetime.fromtimestamp(ms / 1000, zone)
        if zone is None:
            dt = dt.astimezone()
        stamps[dt.strftime("%H:%M %z")] = ms
        stamps[dt.strftime("%H:%M")] = ms
    losses, sparse = [], set()
    for first, last, why in re.findall(r"^Gap \| \d+ \| ([^|\n]+) to ([^|\n]+) \| (.+)$", copy, re.M):
        # The prefix may predate the measurement feature. It does not establish a failure.
        if why == "No checks measured." and stamps.get(first) == start:
            continue
        if first not in stamps or last not in stamps or stamps[first] >= stamps[last]:
            return [(start, end)], set()
        a, b = stamps[first], stamps[last]
        if why in ("No usable person checks or scene replies.", "No checks measured.",
                   "Person checks available. No scene replies.", "Camera session or timing changed."):
            losses.append((a, b))
        elif why not in ("Scene replies only. Person detection unavailable.", "Limited person checks."):
            # Sparse readings are still evidence. Count each affected minute once across rooms.
            sparse.update(range(a, b, MINUTE))
    return losses, sparse


def _unknown(reason):
    return dict(time=None, reason=reason)


def _estimate(at, reason, clock, checks, first, last):
    losses, sparse = checks
    if any(a < last and b > first for a, b in losses):
        return _unknown("Missing camera readings or a session change overlap the activity pattern.")
    count = sum(t < last and t + MINUTE > first for t in sparse)
    if count >= 5:
        return _unknown("Five or more minutes of sparse scene readings make this change unclear.")
    warning = (" Some camera readings were sparse." if count else
               " Camera coverage may be incomplete.")
    return dict(time=clock(at), reason=reason + warning)


def _bedtime(groups, start, end, clock, losses):
    # Review the final substantial run only. Do not backtrack to an earlier
    # pause when activity continued after a plausible settling time.
    options = [i for i, g in enumerate(groups)
               if g.end >= start - 2*HOUR and g.start < start + 3*HOUR and g.sustained(15, 6)]
    if not options:
        return _unknown("No sustained evening movement with a nearby person detection was recorded.")
    i = options[-1]
    last = groups[i]
    if last.end >= start + 3*HOUR:
        return _unknown("Sustained movement continued into the night.")
    if i+1 == len(groups) or groups[i+1].start >= end:
        return _unknown("There was no later motion record before 7 AM to show when the gap ended.")
    following = groups[i+1].start
    if following - last.end < LULL:
        return _unknown(f"Motion records paused at {clock(last.end)} and resumed at {clock(following)}. "
                        "That gap was shorter than an hour.")
    reason = (f"Movement with a nearby person detection ran from {clock(last.start)} to {clock(last.end)}. "
              f"The next motion was at {clock(following)}, {_duration(following-last.end)} later.")
    return _estimate(last.end, reason, clock, losses, last.start, following)


def _morning(groups, end, clock, losses):
    prior = None
    candidates = []
    for group in groups:
        if not group.sustained():
            continue
        # Ignore short excursions, but require earlier motion to establish a transition.
        if group.start >= end - 3*HOUR and prior and group.start-prior.end >= LULL:
            candidates.append(group)
        prior = group
    if candidates and prior.end < end + MORNING - 2*HOUR:
        return _unknown("The early movement was followed by over two hours without sustained activity.")
    for first in reversed(candidates):
        later = next((g for g in groups if g.start > first.end and g.sustained()), None)
        if first.sustained(30, 8):
            final = first.end
            note = f"Movement continued from {clock(first.start)} to {clock(final)}."
        elif later and later.start - first.end <= REPEAT_LIMIT and later.end - first.start >= 30*MINUTE:
            final = later.end
            note = (f"Movement from {clock(first.start)} to {clock(first.end)} was followed by "
                    f"another stretch from {clock(later.start)} to {clock(final)}.")
        else:
            continue
        reason = (note + " The cameras also detected a person nearby. "
                  "There was at least an hour without sustained movement beforehand.")
        return _estimate(first.start, reason, clock, losses, first.start-LULL, final)
    return _unknown("No clear shift from a quieter stretch to extended or repeated movement by 8:45 AM.")


def _arrival(rows, approach, end, clock, checks):
    """Find an observed approach to the bedroom independently of evening quiet."""
    if not approach:
        return _unknown("The three-room layout was not verified for this night.")
    since, (bedroom, passage, other) = approach
    # Use the same 04:00 boundary as morning activity. Never infer a route
    # backwards from a bedroom sighting or from a still person's repeated hits.
    people, motion, labels = defaultdict(list), defaultdict(list), {}
    for row in rows:
        at, key = millis(row["at"]), row["room_id"]
        if not since <= at < end - 3*HOUR or key not in (bedroom, passage, other):
            continue
        labels[key] = row.get("room_label")
        if row["type"] == PERSON:
            people[key].append(at)
        elif row["type"] in MOTION:
            motion[key].append(at)

    def nearby(times, at):
        i = bisect_left(times, at - MARGIN)
        return i < len(times) and times[i] <= at + MARGIN

    # Look for motion-supported sightings in the other room and passage.
    # Choose the closest ordered approach to the start of a new bedroom burst.
    departures = [at for at in people[other] if nearby(motion[other], at)]
    crossings = [at for at in people[passage] if nearby(motion[passage], at)]
    candidates = []
    for i, at in enumerate(people[bedroom]):
        if i and at - people[bedroom][i-1] <= ENTRY:
            continue
        j = bisect_right(crossings, at - STEP) - 1
        if j < 0 or at - crossings[j] > ENTRY:
            continue
        through = crossings[j]
        k = bisect_right(departures, through - STEP) - 1
        if k < 0 or at - departures[k] > APPROACH or (i and people[bedroom][i-1] >= departures[k]):
            continue
        candidates.append((departures[k], through, at))
    if not candidates:
        return _unknown("No clear sequence of person sightings and motion led through the passage "
                        "to the bedroom. A bedroom sighting alone cannot establish arrival.")
    if len(candidates) > 1:
        return _unknown(f"More than one approach to the bedroom was recorded, including "
                        f"{clock(candidates[0][2])} and {clock(candidates[1][2])}. "
                        "It is unclear which marked arrival for the night.")
    departure, through, at = candidates[0]
    if bisect_right(departures, at + ENTRY) > bisect_left(departures, at):
        return _unknown(f"The bedroom recorded a person at {clock(at)}, but movement and a person "
                        "were also recorded in the other room. The direction is unclear.")
    origin = _label(labels[other] or "the other room")
    hall = _label(labels[passage] or "the passage")
    destination = _label(labels[bedroom] or "the bedroom")
    first, last = clock(departure), clock(at)
    when = f"At {first}" if first == last else f"From {first} to {last}"
    note = (f"{when}, the cameras detected a person in {origin}, then {hall}, then {destination}. "
            "Motion supported the first two sightings.")
    if bisect_right(people[passage], at + ENTRY) > bisect_left(people[passage], at):
        note += " Passage sightings overlapped or continued after the bedroom sighting."
    note += " The cameras cannot confirm who moved or whether they stayed."
    return _estimate(at, note, clock, checks, departure, at + 1)


def estimate(rows, start, end, now, copy=None, *, evening=True, zone=None, approach=None):
    """Caller supplies the selected night's ordered records including any edge context."""
    groups = _periods(rows)
    clock = _clock(start, end, zone)
    checks = _losses(copy, start, end, zone)
    bed = (_bedtime(groups, start, end, clock, checks) if evening else
           _unknown("Earlier evening records are outside the available history."))
    morning = (_morning(groups, end, clock, checks) if now >= end + MORNING else
               _unknown("Morning activity is still being collected through 8:45 AM."))
    arrival = _arrival(rows, approach, end, clock, checks)
    return dict(bedtime=bed, arrival=arrival, start=morning)
