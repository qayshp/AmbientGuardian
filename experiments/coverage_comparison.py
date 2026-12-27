"""Invented passage review for #75. Run python -m experiments.coverage_comparison.

No inputs or persistence. Both formats reveal activity by room and minute.
Exact slots also expose the timing of missed checks and repeated detections.
"""
from itertools import groupby, pairwise

from hub.history import iso, millis
from hub.night_checks import Point, camera_checks
from hub.passage import BRIGHT, DIM, MINUTE, PERSON, Route
from hub.route_review import assess

START = millis("2030-01-01T22:00:00Z")
SECONDS = 240
STEP = 2
ROOMS = {"a": "Study", "b": "Hall", "c": "Library"}
ROUTE = Route("a", "b", START, "c")
DISPERSED = (70, 90, 110, 130, 150, 170)
ACROSS_MINUTES = (114, 116, 118, 120, 122, 124)


def at(second):
    return START + second * 1000


# The same passage events in every replay. A light cycle with movement
# at both ends corroborates the pair, subject to the third room's checks.
EVENTS = tuple(dict(at=iso(at(t)), type=kind, room_id="b", source_id="sensor-b")
               for t, kind in [(20, BRIGHT), (30, PERSON), (32, "motion_in_view"),
                               (208, "motion_in_view"), (210, PERSON), (220, DIM)])


def samples(missed=(), dark=()):
    """Script all results independently of the event log, one source per room."""
    def reading(room, t):
        if room == "c":
            if t in missed:
                return Point(at(t))
            if t in dark:
                return Point(at(t), scene=True)
        positive = at(t) if room == "b" and t in (30, 210) else None
        return Point(at(t), person=True, scene=True, positive=positive)

    return {room: tuple(reading(room, t) for t in range(0, SECONDS, STEP)) for room in ROOMS}


def minute_counts(series):
    """Scheduled, person usable, scene received and positive, by room and UTC minute."""
    counts = {}
    for room, points in series.items():
        for minute, group in groupby(points, lambda p: p.slot // MINUTE * MINUTE):
            block = tuple(group)
            counts[room, minute] = (len(block), sum(p.person for p in block),
                                    sum(p.scene for p in block),
                                    sum(p.positive is not None for p in block))
    return counts


def review(series):
    """Only exact samples enter the existing review. Never expand counts into points."""
    keys, checks = camera_checks(ROUTE, ROOMS, {}, series, START, at(SECONDS))
    decision, = assess(EVENTS, keys, tuple(ROOMS[k] for k in keys), checks, series, iso)
    return decision, checks["gaps"]


def widest_spacing(series):
    """Seconds between usable Library person checks, not a duration of absence."""
    times = (p.slot for p in series.get("c", ()) if p.person)
    return max(((b - a) / 1000 for a, b in pairwise(times)), default=None)


if __name__ == "__main__":
    spread = samples(missed=DISPERSED)
    seam = samples(missed=ACROSS_MINUTES)
    counts = minute_counts(spread)
    print("Identical counts across all rooms and minutes:", counts == minute_counts(seam))
    print("Library at minutes 1 and 2 (scheduled, person, scene, positive):",
          counts["c", at(60)], counts["c", at(120)])
    for name, series in [("Dispersed", spread), ("Across minutes", seam),
                         ("Dark, scene only", samples(dark=range(60, 120)))]:
        result, gaps = review(series)
        print(name, f"({widest_spacing(series):g}s widest spacing)", result["status"],
              [gap["reason"] for gap in gaps])
    print("Counts alone must abstain here. They cannot distinguish the two loss patterns.")
    print(f"{len(counts)} room-minute summaries or {sum(map(len, spread.values()))} timed checks.")
    print("Both expose activity. Exact slots also locate interruptions and repeat sightings.")
