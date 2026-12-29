"""Compare two short, adjacent passage sightings for a caregiver to review.

Inputs are individual events in an already verified window and optional
contemporaneous check evidence. A replay cannot recover missed negatives.
"""
from itertools import pairwise

from .history import millis
from .night_checks import LIMITED_PERSON, MIN_RESULTS, SCENE_ONLY, _long_break
from .passage import (BRIGHT, BRIEF, DIM, EDGE_MOTION, LIGHT, MAX_GAP, MIN_GAP,
                      MINUTE, MOTION, NEARBY, PERSON, Index, Notice, _groups)


def _lighting(events, a, b, c, d):
    """Accept one light cycle, or a timeout followed by a fresh cycle."""
    changes = [e for e in events if e.kind in (BRIGHT, DIM)]
    # Trim earlier or later changes outside the two relevant cycles.
    before = [i for i, e in enumerate(changes) if e.when <= a]
    after = [i for i, e in enumerate(changes) if e.when >= d]
    if not before or not after:
        return None
    cycle = changes[before[-1]:after[0]+1]
    kinds = [e.kind for e in cycle]
    if kinds == [BRIGHT, DIM]:
        return "single"
    if kinds == [BRIGHT, DIM, BRIGHT, DIM]:
        off, on = cycle[1].when, cycle[2].when
        if b <= off < on <= c and off-b <= LIGHT and c-on <= LIGHT:
            return "double"


def _motion(events, b, c):
    early, late = [], []
    for e in events:
        if e.kind not in MOTION:
            continue
        if e.when <= b + EDGE_MOTION:
            early.append(e)
        elif e.when >= c - EDGE_MOTION:
            late.append(e)
        else:
            return "Movement continued in the passage between sightings.", False, False
    first, last = [{e.direction for e in side if e.direction} for side in (early, late)]
    if len(first) > 1 or len(last) > 1:
        return "Motion changed direction during one of the sightings.", False, False
    if first and last and (first | last) not in ({"left_to_right", "right_to_left"},
                                                {"top_to_bottom", "bottom_to_top"}):
        return "The movement directions do not support a return.", False, False
    return None, bool(early and late), bool(first and last)


def _coverage(keys, labels, checks, series, b, c):
    """Use the same minute flags as the saved camera review plus exact slot checks."""
    if not checks or not all(series.get(k) for k in keys):
        return False, "Check history is incomplete."
    weak = []
    for gap in checks["gaps"]:
        if gap["start"] >= c or gap["end"] <= b:
            continue
        i = gap["index"] - 1
        if i == 2 or gap["reason"] not in (LIMITED_PERSON, SCENE_ONLY):
            return False, f'{labels[i]} · {gap["reason"]}'
        if labels[i] not in weak:
            weak.append(labels[i])
    if (b + MINUTE - 1) // MINUTE * MINUTE + MINUTE > c:
        return False, "No complete minute falls between the sightings."
    for i, key in enumerate(keys):
        slots = [p for p in series[key] if b < p.slot < c]
        if (_long_break([p.slot for p in slots if p.scene], b, c) or
                (i == 2 and _long_break([p.slot for p in slots if p.person], b, c))):
            return False, f"Checks in {labels[i]} were too far apart."
    return True, ("Limited person checks in " + " and ".join(weak) + "." if weak else "")


def _sampled_pause(points, b, c):
    """Require a complete minute of usable passage negatives inside the gap.

    A lack of recorded onsets is insufficient. Use the live samples only.
    """
    first = (b + EDGE_MOTION + MINUTE - 1) // MINUTE * MINUTE
    last = c - EDGE_MOTION
    buckets = {}
    for p in points:
        if first <= p.slot < last:
            if p.positive is not None:
                return False
            if p.person and p.scene:
                buckets.setdefault(p.slot // MINUTE * MINUTE, []).append(p.slot)
    return any(at + MINUTE <= last and len(slots) >= MIN_RESULTS
               and not _long_break(slots, at, at + MINUTE) for at, slots in buckets.items())


def assess(rows, keys, labels, checks, series, clock, *, paired_edges=()):
    """Return at most one interpretation per pair. Only Possible enters the estimate."""
    if len(keys) != 3 or len(set(keys)) != 3 or len(labels) != 3:
        return []
    if any("count" in e or "first_at" in e for e in rows):
        return []
    ids = [e["id"] for e in rows if "id" in e]
    if len(ids) != len(set(ids)):
        return []
    home, hall, other = keys
    events = [Notice(millis(e["at"]), e["room_id"], e["type"], e["source_id"], e.get("direction"))
              for e in rows]
    events.sort(key=lambda x: x.when)
    hallway = Index([e for e in events if e.room == hall])
    groups = _groups(e for e in hallway.events if e.kind == PERSON)
    # Do not let a continuous detection with only one logged onset look like
    # absence on the alternative route. Repeats can veto but never create pairs.
    evidence = [e for e in events if e.kind == PERSON or e.kind in MOTION]
    for key in keys:
        evidence.extend(Notice(p.positive, key, PERSON, "", None)
                        for p in series.get(key) or () if p.positive is not None)
    all_signals = Index(sorted(evidence, key=lambda x: x.when))
    origin = Index([e for e in events if e.room == home and e.kind == PERSON])
    options = {}

    for i, (left, right) in enumerate(pairwise(groups)):
        a, b, c, d = left[0].when, left[-1].when, right[0].when, right[-1].when
        if max(b-a, d-c) > BRIEF or not MIN_GAP <= c-b <= MAX_GAP:
            continue
        surrounding = hallway.between(a-LIGHT, d+LIGHT)
        if len({e.source for e in surrounding}) != 1:
            continue
        cycle = _lighting(surrounding, a, b, c, d)
        conflict, motion, opposite = _motion(surrounding, b, c)
        bracket = origin.previous(a-1, NEARBY-1) and origin.following(d+1, NEARBY-1)
        # Without a light cycle, a compact pair can qualify only with an
        # independently sampled pause as well as all ordinary route checks.
        extra = not cycle and not (opposite or bracket) and motion and (b, c) in paired_edges
        if not cycle and not (motion and (opposite or bracket)) and not extra:
            continue
        corroborated = cycle != "single" or motion or bracket
        if cycle == "double":
            cue = f"{labels[1]} brightened and dimmed around each sighting."
        elif cycle:
            cue = f"{labels[1]} brightened before the first sighting and dimmed after the second."
            if motion:
                cue += " The passage recorded motion at both ends."
            elif bracket:
                cue += f" {labels[0]} detected a person before and after."
            else:
                cue += " Someone could have stayed in the passage."
        elif extra:
            cue = (f"{labels[1]} recorded movement and a person both times. "
                   "The lights and direction do not establish a return.")
        elif opposite:
            cue = f"{labels[1]} recorded movement in opposite directions."
        else:
            cue = f"{labels[1]} recorded motion both times. {labels[0]} detected a person before and after."
        inside = all_signals.between(b, c)
        alternative = next((x for x in inside if x.room == other and x.kind == PERSON), None)
        if alternative:
            status = "Excluded"
            detail = f"{labels[2]} recorded a person at {clock(alternative.when)} between sightings."
        elif conflict:
            status, detail = "Unresolved", conflict
        elif any(x.room == home and x.kind == PERSON or
                 x.room == hall and x.kind == PERSON and b+EDGE_MOTION < x.when < c-EDGE_MOTION
                 for x in inside):
            status, detail = "Unresolved", "Additional person detections conflict with a return."
        elif any(x.room not in keys for x in inside):
            status, detail = "Unresolved", "Another room recorded activity between sightings."
        elif any(x.room == other and x.kind in MOTION and b+EDGE_MOTION < x.when < c-EDGE_MOTION
                 for x in inside):
            status, detail = "Unresolved", f"Motion in {labels[2]} during the gap has an unknown cause."
        elif any(p.changed and b <= p.slot <= c for key in keys for p in series.get(key) or ()):
            status, detail = "Unresolved", "A camera session changed between sightings."
        else:
            covered, reason = _coverage(keys, labels, checks, series, b, c)
            edge = any(x.room == other and x.kind in MOTION
                       for x in all_signals.between(a-EDGE_MOTION, d+EDGE_MOTION))
            if extra:
                corroborated = covered and _sampled_pause(series[hall], b, c)
                cue += (" A full minute of sampled passage checks found no person between sightings."
                        if corroborated else " A clear pause in passage sightings could not be verified.")
            if covered and not edge and corroborated:
                status = "Possible"
            elif extra or cycle == "double" or covered or (opposite and bracket):
                status = "Review"
            else:
                status = "Unresolved"
            detail = (f"No person detection in {labels[2]} between sightings." if covered else
                      f"The available checks cannot rule out a crossing through {labels[2]}.")
            if edge:
                detail += f" {labels[2]} registered motion near a crossing."
            if reason:
                detail += " " + reason
            if status != "Possible":
                detail += " The route remains uncertain."
        options[i] = dict(first=b, last=c, status=status, note=cue + " " + detail)

    # A shared middle sighting does not tell us which way someone went.
    # Neither interpretation can contribute to a count or a review lead.
    for i, item in options.items():
        if item["status"] in ("Possible", "Review") and (i-1 in options or i+1 in options):
            item.update(status="Unresolved", note="Another pairing would reuse one of these sightings.")
    return list(options.values())
