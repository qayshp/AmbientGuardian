"""On-demand comparison for a verified morning. No extra persistence or images."""
from bisect import bisect_right
from collections import Counter
import hashlib
import re
import sqlite3
from statistics import median

from . import direction, outing_reviews, outings, trip_history
from .history import millis
from .morning import DAY, matches_records, period, render, window
from .night_checks import INTERRUPTIONS, saved_checks
from .passage import MINUTE, MOTION
from .routine import EVENING, MORNING, estimate
from .story import QUARTER, _clock, _duration, followup, interruptions, movement_timing, replay

UNAVAILABLE = (OSError, ValueError, OverflowError, sqlite3.Error)  # includes WindowTooLarge


def _blank(day):
    return dict(date=str(day), state="unavailable", coverage="unknown", periods=None, gap=None,
                gapRange=None, morning=None, morningPending=False, possible=None, review=None,
                saved=False, bins="", note="The archive could not supply a complete window.")


def _decisions(row, text, story):
    """Use only the saved decision fields. A replay can only add review leads."""
    if "\nCamera checks | Hub local time\n" not in text:
        return
    if "\nNight in review | v2\n" in text:
        header, block = text.split("\nNight in review | v2\n", 1)
        block, marker, _ = block.partition("\nEnd of review\n")
        if not marker:
            return
        counts = Counter(m[1] for m in re.finditer(
            r"^Trip \| [^|\n]+ \| (Possible|Review|Excluded|Unresolved) \| ", block, re.M))
    else:
        header, marker, block = text.partition("\nBathroom estimate | Experimental\n")
        if not marker:
            return
        counts = Counter(m[1] for m in re.finditer(
            r"^Pair \d+ \| (Possible|Excluded|Unresolved) \| ", block, re.M))
        if story and not counts:
            counts["Review"] = sum(t["status"] == "Review" for t in story["trips"])
    row["coverage"] = "limited" if "\nGap | " in header else "sampled"
    row["possible"] = counts["Possible"] or None
    row["review"] = counts["Review"] or None
    if counts["Review"] and story:
        row["note"] = "Reconstructed passages have limited evidence and stay outside the estimate."
    elif not counts["Possible"]:
        row["note"] = "The saved report does not establish a bathroom trip count."


def _night(row, report, start, end, zone):
    rows = report["events"]
    if not rows:
        row.update(state="empty", note="No overnight records were available. Activity is unknown.")
        return
    row.update(state="records", note="")
    timing = movement_timing(rows, start)
    groups = timing["groups"]
    if not groups:
        row["note"] = "Only other signals were recorded. Movement is unknown."
        return []
    midnight = start + 120 * MINUTE
    starts = timing["starts"]
    row["periods"] = len(starts)
    clock = _clock(start, end, zone)
    if len(starts) > 1:
        row["startSpacing"] = dict(medianMinutes=timing["median"],
                                   starts=[clock(t) for t in starts],
                                   minutes=timing["minutes"])
    marks = ["."] * len(range(midnight, end, QUARTER))
    for group in groups:
        for t in group:
            if t >= midnight:
                marks[(t - midnight) // QUARTER] = "M"
    row["bins"] = "".join(marks)
    if len(groups) >= 2:
        gap, a, b = timing["longest"]
        row.update(gap=_duration(gap), gapRange=f"{clock(a)} – {clock(b)}")
    return starts


def _describe(rows):
    """Describe what was recorded. Do not pool partial nights into a trip rate."""
    total = sum(row["state"] == "records" for row in rows)
    message = f"{total} of 7 nights had records."
    current = None if rows[0].get("interruptions") else rows[0]["periods"]
    prior = [r["periods"] for r in rows[1:] if r["periods"] is not None and not r.get("interruptions")]
    if any(r.get("interruptions") for r in rows):
        message += " Nights with missing or interrupted checks are left out of the movement comparison."
    if current is not None and len(prior) >= 3:
        noun = "period" if current == 1 else "periods"
        message += (f" The cameras recorded {current} movement {noun} starting after midnight, "
                    f"compared with a median of {median(prior):g} on the {len(prior)} earlier nights with motion.")
    elif current is not None:
        message += " A comparison needs at least three earlier nights with motion."
    if total and any(r["coverage"] != "sampled" for r in rows if r["state"] == "records"):
        message += " Cameras may have missed activity."
    return message


def comparison(day, read, saved, layout, *, zone=None, available=None, plans=None, selected_only=False,
               catalogs=None, morning_plans=None, morning_catalogs=None):
    """One bounded metadata read at a time. Preserve the selected morning's supplements."""
    rows, result = [], {}

    def unavailable_morning():
        result["morningPassage"] = dict(
            state="unavailable", room=None, other=None, items=[], boundary=[], patterns=[],
            highlights=[], counts=dict(observedPairs=0, review=0, excluded=0, unresolved=0),
            coverage="Records for this window are unavailable.",
            note="Records for this window are unavailable. Activity is unknown.",
            partial=False, observedEnd="", window="7:00 AM to 8:45 AM")

    for offset in range(1 if selected_only else 7):
        date = day - offset * DAY
        row = _blank(date)
        rows.append(row)
        try:
            start, end = window(date, zone)
            until = end + MORNING
            copy = saved(str(date))
            if copy:
                if not copy.startswith("AmbientGuardian | Overnight activity\n" + period(start, end, zone) + "\n"):
                    continue
                row["saved"] = True
            lookback = start - EVENING
            try:
                data = read(lookback, until)
            except UNAVAILABLE:
                # An oversized evening must not hide the regular overnight report.
                lookback = start
                data = read(start, until)
            health, now = data["history"], data["as_of_ms"]
            if not health.get("persistent") or health["status"] != "ok" or health.get("unsaved_dropped"):
                if not offset:
                    unavailable_morning()
                continue
            cutoff = health.get("event_cutoff_ms", now - health["retention_days"] * 86_400_000)
            if now < end or start <= cutoff:
                if not offset:
                    unavailable_morning()
                continue
            early, night, morning = [], [], []
            for event in data["events"]:
                at = millis(event["at"])
                if lookback <= at < start:
                    early.append(event)
                elif start <= at < end:
                    night.append(event)
                elif end <= at < until and at <= now:
                    morning.append(event)
            row["morningPending"] = now < until
            first = next((e for e in morning if e["type"] in MOTION), None)
            if first:
                row["morning"] = _clock(end, until, zone)(millis(first["at"]))
            if not offset and now > end:
                result["morning"] = followup(dict(data, events=morning), end, until, zone)
            if not offset:
                base_route = None
                try:
                    base_route = layout(start, end)
                except UNAVAILABLE:
                    base_route = None
                if base_route:
                    m_keys = base_route[0]
                    m_labels = [r["label"] for r in base_route[1]["rooms"]]
                    m_clock = _clock(end, until, zone)
                    observed = min(now, until)
                    m_rows = sorted(night + morning, key=lambda e: millis(e["at"]))
                    detail, m_stills, m_pairs = outings.morning_review(
                        m_rows, m_keys, m_labels, end, until, m_clock,
                        observed_end=observed, available=available, has_events=bool(morning))
                    result["morningPassage"] = detail
                    if m_stills:
                        result.setdefault("stills", {}).update(m_stills)
                    if copy:
                        m_targets, m_entry = None, None
                        if not all(e.get("id") for e in morning):
                            pass
                        elif detail["items"] or m_pairs:
                            m_entry = trip_history.catalog(
                                morning, m_keys, detail, [], m_pairs, window="morning")
                            m_entry.update(date=str(date), digest=hashlib.sha256(copy.encode()).hexdigest())
                            m_targets = m_entry["outingTargets"]
                        if m_targets is not None:
                            if morning_catalogs is not None:
                                morning_catalogs[str(date)] = m_entry
                            result["morningOutingTargets"] = m_targets
                        if morning_plans is not None and available and m_pairs:
                            morning_plans.extend(direction.plans(
                                m_pairs, copy, detail["room"], m_clock, available, window="morning"))
                else:
                    unavailable_morning()
                    result["morningPassage"]["note"] = (
                        "A verified three-room layout is required for the morning passage review.")
            report = dict(data, events=night)
            original = render(report, start, end, zone) if copy else None
            if copy and not matches_records(copy, original):
                row["note"] = "Retained records differ from the saved night. Open its original briefing."
                continue
            starts = _night(row, report, start, end, zone)
            checks = saved_checks(copy, start, end, zone)
            if checks:
                detail = interruptions(checks, _clock(start, end, zone))
                if detail:
                    row["interruptions"] = detail
                    # The visible starts are still useful. A missing start can
                    # turn two short intervals into an apparent long interval.
                    row.pop("startSpacing", None)
                    midnight = start + 120 * MINUTE
                    missing = set()
                    for g in checks["gaps"]:
                        if g["reason"] in INTERRUPTIONS:
                            missing.update(range(max(0, (g["start"]-midnight)//QUARTER),
                                                 (g["end"]-midnight+QUARTER-1)//QUARTER))
                    row["interruptedBins"] = sorted(missing)
            if night:
                evening = lookback < start and lookback > cutoff
                # Check the route for the hours actually used. On the first
                # verified night the evening may predate the approved layout.
                since = lookback if evening else start
                route = layout(since, end)
                if not route and since < start:
                    since, route = start, layout(start, end)
                approach = (since, route[0]) if route else None
                row["routine"] = estimate(early + night + morning, start, end, now, checks=checks,
                                          evening=evening, zone=zone, approach=approach)
            if not copy or not night:
                continue
            story = None
            if "\nBathroom estimate | Experimental\n" in copy and "\nNo matching pairs\n" in copy:
                extra = layout(start, end)
                if extra:
                    story = replay(report, start, end, *extra, original, copy)
                    if story and not offset:
                        result["story"] = story
            _decisions(row, copy, story)
            # Preserve the saved room attribution. Matching hourly totals
            # alone cannot justify attaching new route details or photos.
            table = "\nRooms with records\n"
            if (checks and route and table in copy and
                    original.partition(table)[2] == copy.partition(table)[2] and
                    checks["rooms"] == [dict(label=r["label"]) for r in route[1]["rooms"]]):
                keys = route[0]
                clock = _clock(start, end, zone)
                midnight = start + 120*MINUTE
                groups = outings.periods(night, keys[1], midnight, end, checks)
                pairs = outings.matched_pairs(night, keys[1], midnight, end, checks, groups)
                outings_at = [p.start for _, p in pairs if all(p.sightings)]
                # The two motion bursts are <12 min apart, hence in one
                # 15-minute movement period. Multiple outings can share it.
                periods = [bisect_right(starts, t) for t in outings_at]
                row["outings"] = dict(starts=[clock(t) for t in outings_at],
                                      partial=len(pairs)-len(outings_at),
                                      shared=len(periods) != len(set(periods)),
                                      continued=0 in periods)
                row["passage"] = dict(count=len(groups), pairs=[clock(g.start) for g in groups if g.pair])
                if not offset or catalogs is not None:
                    decisions = ([(x["start"], x["end"], x["status"]) for x in story["trips"]] if story else
                                 re.findall(r"^Trip \| ([^|\n]+) to ([^|\n]+) \| ([^|\n]+) \| ", copy, re.M))
                    trips = [(a, b) for a, b, _ in decisions]
                    detail, stills = outings.review(night, groups, keys, checks, clock,
                                                     available=None if offset else available, trips=trips, pairs=pairs)
                    if catalogs is not None:
                        entry = trip_history.catalog(night, keys, detail, decisions, pairs, replay=bool(story))
                        entry.update(date=str(date), digest=hashlib.sha256(copy.encode()).hexdigest())
                        catalogs[str(date)] = entry
                    if offset:
                        continue
                    result["passageActivity"] = detail
                    result["outingTargets"] = (entry["outingTargets"] if catalogs is not None else
                                               outing_reviews.targets(night, keys, detail, decisions))
                    if stills:
                        result.setdefault("stills", {}).update(stills)
                    if plans is not None and available and pairs:
                        plans.extend(direction.plans(pairs, copy, detail["room"], clock, available))
        except UNAVAILABLE:
            # A single expired or oversized day must not hide the other six.
            rows[-1] = dict(_blank(date), saved=row["saved"])
            if not offset:
                unavailable_morning()
    result["week"] = dict(end=str(day), summary=_describe(rows), rows=rows)
    return result
