"""Testable, anonymous direction evidence for two already separated bursts."""

from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite

from .retention import PHOTO_MS

SAMPLES = 8
LEFT, RIGHT = .35, .65
MAX_TRAVERSE_MS = 90_000


@dataclass(frozen=True)
class Point:
    at: int
    x: float
    score: float
    sliver: bool = False


def point(at, score, box):
    """Use only a substantial winning person box. Tiny edge fragments abstain."""
    if (not box or not .35 < score <= 1 or len(box) != 4
            or not all(isfinite(v) for v in box)):
        return None
    l, t, r, b = box
    if not (0 <= l < r <= 1 and 0 <= t < b <= 1 and r-l >= .10 and b-t >= .24):
        return None
    # A close-up filling the height can leave a thin box around a
    # shoulder. It cannot establish a crossing by itself.
    sliver = b-t >= .90 and r-l <= .35 and (l <= .05 or r >= .95)
    return Point(at, (l+r)/2, score, sliver)


def sample(items):
    """Preserve the two earliest and latest frames, then spread out the rest."""
    if len(items) <= SAMPLES:
        return list(items)
    n = len(items)
    middle = [1 + round((n-3)*j/(SAMPLES-3)) for j in range(1, SAMPLES-3)]
    return [items[i] for i in (0, 1, *middle, n-2, n-1)]


def crossing(points):
    """Find ordered edge-to-edge support. Reject turns and long jumps."""
    votes = [p for p in points if p is not None and not p.sliver]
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


def supported_approach(points, side):
    """A weaker lead needs an ordered sequence, not two uncertain endpoints.

    Allow a cropped entry, never a cropped destination alone. The initial
    side, middle band and far side must stay in order. Multiple votes at
    the far side can substitute for a middle frame in a fast crossing.
    """
    votes = [p for p in points if p is not None]
    if len(votes) < 3:
        return False
    def x(p):
        return p.x if side == "left" else 1-p.x
    def zone(p):
        return 0 if x(p) >= RIGHT else 2 if x(p) <= LEFT else 1
    if zone(votes[0]) != 0 or any(a.at >= b.at for a, b in zip(votes, votes[1:])):
        return False
    # An edge sliver surrounded by close-ups is not a destination.
    path = [votes[0]]
    for p in votes[1:]:
        if p.at-path[-1].at > MAX_TRAVERSE_MS:
            break
        if p.at-path[-1].at < 1000 or p.sliver:
            continue
        if zone(p) < zone(path[-1]):
            break
        path.append(p)
    return (len(path) >= 3 and zone(path[-1]) == 2 and
            (any(zone(p) == 1 for p in path) or
             (zone(path[-2]) == 2 and max(p.score for p in path) >= .5)))


MAX_PAIRS = 12


def _select(burst, people):
    # Prefer the exact person photo over a motion record at the same time.
    by_time = dict((*burst, *people))
    return sample(sorted(by_time.items()))


@dataclass(frozen=True)
class Plan:
    token: str
    index: int
    photos: tuple
    split: int
    window: str = "night"

    def offer(self):
        offer = dict(token=self.token, index=self.index,
                     expiresAt=min(p["expiresAt"] for p in self.photos))
        if self.window != "night":
            offer["window"] = self.window
        return offer


def plans(pairs, original, label, clock, available, *, window="night"):
    """Bind a bounded request to one report and the exact retained example set.

    Recomputed on each request. Only the validated room and source from the
    saved layout may supply frames. Never interpret a caller's list of IDs.
    """
    selected = []
    for index, (key, pair) in enumerate(pairs[:MAX_PAIRS]):
        bursts = [_select(b, n) for b, n in zip(pair.bursts, pair.sightings, strict=True)]
        selected.append((index, key, bursts))
    keys = {e["id"] for _, _, bursts in selected for burst in bursts for _, e in burst}
    retained = available(keys) if keys else set()
    digest = sha256(original.encode()).hexdigest()
    for index, key, bursts in selected:
        frames = []
        for burst in bursts:
            side = []
            for t, event in burst:
                if event["id"] not in retained:
                    continue
                hm, suffix = clock(t).split(" ", 1)
                side.append(dict(id=event["id"], time=f"{hm}:{t//1000%60:02} {suffix}",
                                 expiresAt=t+PHOTO_MS, type=event["type"], room=label,
                                 otherPerson=False))
            frames.append(side)
        if len(frames) != 2 or min(map(len, frames)) < 2:
            continue
        raw = json.dumps([window, digest, index, key, frames], sort_keys=True, separators=(",", ":"))
        token = sha256(raw.encode()).hexdigest()[:32]
        yield Plan(token, index, tuple(frames[0]+frames[1]), len(frames[0]), window)

def result(plan, scores, side):
    """Summarize both bursts. Never expose coordinates or retain a track."""
    if len(scores) != len(plan.photos):
        raise ValueError("Incomplete review")
    def leg(lo, hi):
        votes = []
        for frame, vote in zip(plan.photos[lo:hi], scores[lo:hi], strict=True):
            if vote:
                candidate = point(frame["expiresAt"]-PHOTO_MS, vote["score"], vote["box"])
                if candidate:
                    votes.append(candidate)
        return votes

    approach, returning = leg(0, plan.split), leg(plan.split, len(scores))
    first, last = crossing(approach), crossing(returning)
    outcome = verdict(first, last, side)
    other = "right" if side == "left" else "left"
    if supported_approach(approach, other) or supported_approach(returning, side):
        outcome = "conflict"
    elif first == "unclear" and outcome != "conflict" and supported_approach(approach, side):
        outcome = "limited"
    result = dict(status="ok", token=plan.token, side=side, index=plan.index,
                  first=first, last=last, outcome=outcome,
                  photos=plan.photos, split=plan.split)
    if plan.window != "night":
        result["window"] = plan.window
    return result
