"""Group recorded passage activity, independently of the whole-house timeline.

This layer never estimates a destination. Only the route review has access to
the original per-check positives and can award a possible bathroom trip.
"""
from dataclasses import dataclass

from .history import millis
from .night_checks import INTERRUPTIONS
from .passage import MINUTE, MOTION, PERSON

SEPARATE = 12 * MINUTE
BURST = 2 * MINUTE
COMPACT = 5 * MINUTE


@dataclass
class Period:
    bursts: list
    pair: tuple | None
    interrupted: bool

    @property
    def start(self):
        return self.bursts[0][0][0]

    @property
    def end(self):
        return self.bursts[-1][-1][0]

    def sightings(self):
        """Inner person timestamps, only for independently supported endpoints."""
        if not self.pair:
            return None
        sides = []
        for burst in self.pair:
            people = [t for t, e in burst if e["type"] == PERSON]
            if not people or not any(e["type"] in MOTION for _, e in burst):
                return None
            sides.append(people)
        return sides[0][-1], sides[1][0]


def _pair(bursts):
    # A lone motion after a return stays visible, but cannot turn two
    # corroborated crossings into a third. Never skip an intervening signal.
    core = bursts
    if len(core) == 3 and len(core[-1]) == 1 and core[-1][0][1]["type"] in MOTION:
        core = core[:2]
    if len(core) != 2 or any(b[-1][0] - b[0][0] > COMPACT for b in core):
        return None
    events = [e for b in core for _, e in b]
    if len({e["source_id"] for e in events}) != 1:
        return None
    if not any(e["type"] == PERSON for e in events) or not any(e["type"] in MOTION for e in events):
        return None
    return tuple(core)


def periods(rows, passage, midnight, end, checks):
    """Rows are individual chronological observations, including the evening.

    Group before applying the midnight cutoff. A period already in progress
    at midnight cannot create a second start. No joining across an outage.
    """
    breaks = [(g["start"], g["end"]) for g in checks["gaps"]
              if g["index"] == 2 and g["reason"] in INTERRUPTIONS]
    groups = []
    last = None
    for e in rows:
        if e["room_id"] != passage or e["type"] not in (*MOTION, PERSON):
            continue
        t = millis(e["at"])
        if t >= end:
            continue
        if last is None or t-last >= SEPARATE:
            groups.append([[]])
        elif t-last >= BURST:
            groups[-1].append([])
        groups[-1][-1].append((t, e))
        last = t
    result = []
    for bursts in groups:
        a, b = bursts[0][0][0], bursts[-1][-1][0]
        if a < midnight:
            continue
        interrupted = any(start <= b and stop > a for start, stop in breaks)
        result.append(Period(bursts, None if interrupted else _pair(bursts), interrupted))
    return result


def account(groups, room):
    if not groups:
        return ""
    n = len(groups)
    pairs = sum(g.pair is not None for g in groups)
    label = "period" if n == 1 else "periods"
    detail = (f"{pairs} showed two short bursts consistent with a possible outing." if pairs else
              "There was no clear pair of short bursts.")
    return (f"{room} recorded {n} activity {label} starting between midnight and 7 AM. "
            f"{detail} These patterns cannot confirm waking or a destination.")
