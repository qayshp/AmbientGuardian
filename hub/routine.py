"""Experimental changes in recorded activity, never sleep or identity estimates."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass

from .history import millis
from .night_checks import INTERRUPTIONS, LIMITED_PERSON, SCENE_ONLY, saved_checks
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


def _losses(checks):
    """A missing prefix might be a restart. Never use it to infer quiet."""
    losses, sparse = [], set()
    for gap in checks["gaps"] if checks else ():
        a, b, why = gap["start"], gap["end"], gap["reason"]
        if why in INTERRUPTIONS:
            losses.append((a, b))
        elif why not in (SCENE_ONLY, LIMITED_PERSON):
            # Sparse readings are still evidence. Count each affected minute once across rooms.
            sparse.update(range(a, b, MINUTE))
    return losses, sparse


def _unknown(reason):
    return dict(time=None, reason=reason)


def _estimate(at, reason, clock, checks, first, last, context=""):
    losses, sparse = checks
    detail = f" {context}" if context else ""
    if any(a < last and b > first for a, b in losses):
        return _unknown("Missing camera readings or a session change overlap the activity pattern."
                        + detail)
    count = sum(t < last and t + MINUTE > first for t in sparse)
    if count >= 5:
        return _unknown("Five or more minutes of sparse scene readings make this change unclear."
                        + detail)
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


def _support_note(first, support, final, clock):
    if len(support) == 1:
        return f"Movement continued from {clock(first.start)} to {clock(final)}."
    if first.sustained(30, 8):
        return (f"Movement continued from {clock(first.start)} to {clock(first.end)}, "
                f"followed by another stretch from {clock(support[1].start)} to {clock(final)}.")
    return (f"Movement from {clock(first.start)} to {clock(first.end)} was followed by "
            f"another stretch from {clock(support[1].start)} to {clock(final)}.")


def _observations(groups, support, opening, clock, first):
    """Keep first motion and separate periods visible beside the estimate."""
    notes = []
    if first is not None:
        notes.append(f"The first motion after 7 AM was at {clock(first)}.")
    separate = [g for g in groups if g.start >= opening and all(g is not s for s in support)]
    for group in separate[:3]:
        span = (f"at {clock(group.start)}" if group.start == group.end else
                f"from {clock(group.start)} to {clock(group.end)}")
        # Duration does not depend on person corroboration. State that separately.
        sustained = group.end - group.start >= 30*MINUTE and group.active >= 8
        note = (f"A {'sustained' if sustained else 'brief'} separate period "
                f"was recorded {span}.")
        if not group.person:
            note += " No nearby person detection corroborated it."
        notes.append(note)
    if len(separate) > 3:
        notes.append(f"{len(separate) - 3} more separate morning periods were recorded.")
    return notes


def _support(first, groups, cutoff):
    """Find the least directly related evidence that can support one candidate."""
    extended = first.sustained(30, 8)
    if extended and first.end >= cutoff:
        return [first], first.end
    related = [g for g in groups if g.start > first.end and g.sustained()
               and g.start - first.end <= REPEAT_LIMIT
               and g.end - first.start >= 30*MINUTE]
    qualifying = [g for g in related if g.end >= cutoff]
    if qualifying:
        later = min(qualifying, key=lambda g: g.end)
        return [first, later], later.end
    if extended:
        later = max(related, key=lambda g: g.end, default=None)
        return ([first, later], later.end) if later else ([first], first.end)
    if related:
        later = max(related, key=lambda g: g.end)
        return [first, later], later.end
    return None


def _morning(groups, end, clock, losses, first_motion=None):
    opening, cutoff = end - 3*HOUR, end + MORNING - 2*HOUR
    prior = None
    candidates = []
    for group in groups:
        if not group.sustained():
            continue
        # Ignore short excursions, but require earlier motion to establish a transition.
        if group.start >= opening and prior and group.start-prior.end >= LULL:
            candidates.append(group)
        prior = group
    quiet = None
    for first in reversed(candidates):
        chosen = _support(first, groups, cutoff)
        if not chosen:
            continue
        support, final = chosen
        note = _support_note(first, support, final, clock)
        observations = _observations(groups, support, opening, clock, first_motion)
        # Assess quiet against this candidate's own or genuinely related activity.
        if final < cutoff:
            if quiet is None:
                quiet = (first, support, final)
            continue
        reason = (note + " The cameras also detected a person nearby. "
                  "There was at least an hour without sustained movement beforehand.")
        if observations:
            reason += " " + " ".join(observations)
        # Keep the first motion visible if coverage blocks this estimate.
        return _estimate(first.start, reason, clock, losses, first.start-LULL, final,
                         " ".join(observations))
    if quiet:
        first, support, final = quiet
        reason = [_support_note(first, support, final, clock),
                  "That early movement ended more than two hours before 8:45 AM, "
                  "so it is too early to establish the morning start.",
                  *_observations(groups, support, opening, clock, first_motion)]
        return _unknown(" ".join(reason))
    reason = ["No clear shift from a quieter stretch to extended or repeated movement by 8:45 AM.",
              *_observations(groups, [], opening, clock, first_motion)]
    return _unknown(" ".join(reason))


def _arrival(rows, approach, end, clock, checks):
    """Find an observed approach to the bedroom independently of evening quiet."""
    if not approach:
        return _unknown("The three-room layout was not verified for this night.")
    since, (bedroom, passage, other) = approach
    # Accept new approaches only before the same 04:00 boundary as morning
    # activity. An approach already underway is still validated through the
    # full three-minute follow-up, including evidence after 04:00. Never infer
    # a route backwards from a bedroom sighting or repeated person hits.
    cutoff = end - 3*HOUR
    follow = cutoff + ENTRY + MARGIN
    people, motion, labels = defaultdict(list), defaultdict(list), {}
    for row in rows:
        at, key = millis(row["at"]), row["room_id"]
        if not since <= at <= follow or key not in (bedroom, passage, other):
            continue
        if at < cutoff:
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
    bedroom_hits = [at for at in people[bedroom] if at < cutoff]
    candidates = []
    for i, at in enumerate(bedroom_hits):
        if i and at - bedroom_hits[i-1] <= ENTRY:
            continue
        j = bisect_right(crossings, at - STEP) - 1
        if j < 0 or at - crossings[j] > ENTRY:
            continue
        through = crossings[j]
        k = bisect_right(departures, through - STEP) - 1
        if k < 0 or at - departures[k] > APPROACH or (i and bedroom_hits[i-1] >= departures[k]):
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
    # Cover the whole follow-up interval, not just the entry instant.
    return _estimate(at, note, clock, checks, departure, at + ENTRY)


def estimate(rows, start, end, now, copy=None, *, evening=True, zone=None, approach=None, checks=None):
    """Caller supplies the selected night's ordered records including any edge context."""
    groups = _periods(rows)
    clock = _clock(start, end, zone)
    checks = _losses(checks if checks is not None else saved_checks(copy, start, end, zone))
    bed = (_bedtime(groups, start, end, clock, checks) if evening else
           _unknown("Earlier evening records are outside the available history."))
    first_motion = next((t for row in rows if row["type"] in MOTION
                         and end <= (t := millis(row["at"])) < end + MORNING), None)
    morning = (_morning(groups, end, clock, checks, first_motion) if now >= end + MORNING else
               _unknown("Morning activity is still being collected through 8:45 AM."))
    arrival = _arrival(rows, approach, end, clock, checks)
    return dict(bedtime=bed, arrival=arrival, start=morning)
