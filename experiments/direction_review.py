"""Testable, anonymous direction evidence for two already separated bursts."""

from dataclasses import dataclass
from math import isfinite

SAMPLES = 8
LEFT, RIGHT = .35, .65
MAX_TRAVERSE_MS = 90_000


@dataclass(frozen=True)
class Point:
    at: int
    x: float
    score: float


def point(at, score, box):
    """Use only a substantial winning person box. Tiny edge fragments abstain."""
    if (not box or not .35 < score <= 1 or len(box) != 4
            or not all(isfinite(v) for v in box)):
        return None
    l, t, r, b = box
    if not (0 <= l < r <= 1 and 0 <= t < b <= 1 and r-l >= .10 and b-t >= .24):
        return None
    # A close-up filling the height can leave a thin box around a
    # shoulder at one edge. Its centre is not a useful passage coordinate.
    if b-t >= .90 and r-l <= .35 and (l <= .05 or r >= .95):
        return None
    return Point(at, (l+r)/2, score)


def sample(items):
    """Preserve the two earliest and latest frames, then spread out the rest."""
    if len(items) <= SAMPLES:
        return list(items)
    n = len(items)
    middle = [1 + round((n-3)*j/(SAMPLES-3)) for j in range(1, SAMPLES-3)]
    return [items[i] for i in (0, 1, *middle, n-2, n-1)]


def crossing(points):
    """Find ordered edge-to-edge support. Reject turns and long jumps."""
    votes = [p for p in points if p is not None]
    if any(a.at >= b.at for a, b in zip(votes, votes[1:])):
        return "unclear"
    zones = [p for p in votes if p.x <= LEFT or p.x >= RIGHT]
    turns = [(a, b) for a, b in zip(zones, zones[1:]) if (a.x <= LEFT) != (b.x <= LEFT)]
    if len(turns) > 1:
        return "mixed"
    if not turns:
        return "unclear"
    a, b = turns[0]
    if any(1000 <= t.at-s.at <= MAX_TRAVERSE_MS and max(s.score, t.score) >= .50
           for s in zones if s.at <= a.at for t in zones if t.at >= b.at):
        return "left" if a.x >= RIGHT else "right"
    return "unclear"


def verdict(first, last, side="left"):
    if side not in ("left", "right"):
        raise ValueError("Unknown destination side")
    back = "right" if side == "left" else "left"
    if first not in (side, "unclear") or last not in (back, "unclear"):
        return "conflict"
    if first == side and last == back:
        return "both"
    if first == side:
        return "toward"
    if last == back:
        return "return"
    return "unclear"
