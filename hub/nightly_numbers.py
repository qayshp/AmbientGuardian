"""Comparable movement summaries. No camera access or changes to saved reports."""
from datetime import date, datetime
import hashlib
import json
import re
import secrets
import shutil
from statistics import median

from .history import BUDGET, RESERVE, unique_fields
from .morning import DAY, matches_records, period, render, window
from .night_checks import INTERRUPTIONS, LIMITED_PERSON, SCENE_ONLY, saved_checks
from .passage import MINUTE
from .story import movement_timing

METHOD = 1
REFERENCE = 14
MIN_SAMPLE = 4
MAX_NIGHTS = 32768  # Allow 256 bytes per night within an 8 MiB planning allowance.
META = "nightly_numbers_v1"
METRICS = ("periods", "spacing", "gap")
QUALITY = {"ok", "coverage", "interrupted", "clock", "unmeasured", "unmatched", "layout", "motion"}
THIN = {"Few scene replies and no usable person checks.", "Limited person and scene checks.",
        "Limited scene replies."}


def day_of(key):
    if not isinstance(key, str):
        raise ValueError("Invalid morning")
    day = date.fromisoformat(key)
    if day.isoformat() != key or not 2 <= day.year <= 9998:
        raise ValueError("Invalid morning")
    return day


def signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def placement(route, settings, aliases):
    """Bind the current method and placement once. Names and photo consent do not define motion."""
    if not route or not route.other_room:
        return None
    rooms = [aliases.get(k, k) for k in (route.origin, route.passage, route.other_room)]
    roster = sorted((k, aliases.get(s["room"], s["room"])) for k, s in settings.items() if s["enabled"])
    if len(set(rooms)) != 3 or sorted(k for _, k in roster) != sorted(rooms):
        return None
    return signature([METHOD, rooms, roster, route.since_ms])


def observed(rows, start):
    timing = movement_timing(rows, start)
    if not timing["groups"]:
        return dict.fromkeys(METRICS)
    return dict(periods=len(timing["starts"]), spacing=timing["median"], gap=timing["gap"])


def quality(copy, start, end, zone=None):
    """Capability-specific eligibility for the current 22:00–07:00, two-second schedule."""
    if end-start != 540*MINUTE:
        return "clock"
    try:
        checks = saved_checks(copy, start, end, zone)
    except ValueError:
        return "unmeasured"
    if not checks or len(checks["rooms"]) != 3:
        return "unmeasured"
    if any(g["reason"] in INTERRUPTIONS for g in checks["gaps"]):
        return "interrupted"
    totals = re.findall(r"^Room ([123]) \| (\d+) of (\d+) person checks usable \| (\d+) scene replies \| ",
                        copy, re.M)
    if [i for i, *_ in totals] != list("123"):
        return "unmeasured"
    expected = 540 * 30
    for _, people, total, replies in totals:
        if not (int(people) <= int(total) <= expected and expected*9 <= 10*int(replies) <= 10*int(total)):
            return "coverage"
    weak = [0, 0, 0]
    for g in checks["gaps"]:
        if g["reason"] in THIN:
            weak[g["index"]-1] += (g["end"]-g["start"])//MINUTE
        elif g["reason"] not in (LIMITED_PERSON, SCENE_ONLY):
            return "unmeasured"
    return "ok" if max(weak) <= 27 else "coverage"


def measure(day, report, copy, since, *, zone=None):
    """Use only a verified date and matching retained events. Missing is never zero."""
    start, end = window(day, zone)
    empty = dict.fromkeys(METRICS)
    if start < since:
        return dict(empty, quality="layout")
    health = report["history"]
    if (report["as_of_ms"] < end or health["status"] != "ok" or not health.get("persistent")
            or health.get("unsaved_dropped") or start <= health.get("event_cutoff_ms", 0)):
        raise ValueError("History unavailable")
    if (not copy.startswith("AmbientGuardian | Overnight activity\n" + period(start, end, zone) + "\n")
            or not matches_records(copy, render(report, start, end, zone))):
        return dict(empty, quality="unmatched")
    values = observed(report["events"], start)
    reason = quality(copy, start, end, zone)
    if values["periods"] is None and reason == "ok":
        reason = "motion"
    if reason == "interrupted":
        values["spacing"] = None
    return dict(values, quality=reason)


def distribution(rows, *, frozen):
    out = {}
    for metric in METRICS:
        numbers = sorted(r[metric] for r in rows if r[metric] is not None)
        series = out[metric] = dict(n=len(numbers))
        if len(numbers) >= MIN_SAMPLE and (not frozen or len(rows) == REFERENCE):
            series["median"] = median(numbers)
            if frozen:
                half = len(numbers)//2
                series.update(low=median(numbers[:half]), high=median(numbers[-half:]))
    return out


def compare(day, data, reference):
    """Calendar dates keep their place. Each eligible night contributes at most one value."""
    current = data.get(day.isoformat())
    # Looking at an older morning must not reveal a future baseline.
    ref = [r for r in reference if r["date"] <= str(day)]
    dates = {r["date"] for r in ref}
    week = [data.get(str(day-i*DAY)) for i in range(7)]
    valid = [r for r in week if r and r["quality"] == "ok" and r["date"] not in dates]
    excluded = [dict(date=r["date"], quality=r["quality"]) for r in week
                if r and r["quality"] != "ok" and r["date"] not in dates]
    return dict(selected=current, date=str(day), recent=distribution(valid, frozen=False), recentN=len(valid),
                overlap=sum(bool(r and r["date"] in dates) for r in week), excluded=excluded,
                reference=distribution(ref, frozen=True), referenceDates=sorted(dates),
                required=REFERENCE, minimum=MIN_SAMPLE)


class Changed(ValueError):
    """A preview, comparison era or report changed before commit."""


def _metadata(db):
    raw = db.execute("SELECT value FROM settings WHERE key=?", (META,)).fetchone()
    if not raw:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='nightly_numbers'").fetchone():
            raise ValueError("Missing history control record")
        return None
    state = json.loads(raw[0], object_pairs_hook=unique_fields)
    if (not isinstance(state, dict) or set(state) != {
            "method", "epoch", "start", "placement", "last", "status", "pinned", "shortened", "revision"}
            or state["status"] not in ("active", "paused", "cleared")
            or type(state["epoch"]) is not int or state["epoch"] < 1
            or type(state["method"]) is not int or state["method"] < 1
            or type(state["shortened"]) is not bool
            or not re.fullmatch("[0-9a-f]{32}", state["revision"])
            or (state["placement"] is not None and not re.fullmatch("[0-9a-f]{64}", state["placement"]))
            or not isinstance(state["pinned"], dict) or len(state["pinned"]) > REFERENCE):
        raise ValueError("Invalid history control record")
    start = day_of(state["start"])
    if state["last"] is not None and day_of(state["last"]) < start:
        raise ValueError("Invalid last morning")
    if (state["status"] == "active" and not state["placement"]
            or state["status"] == "cleared" and (state["placement"] or state["last"])
            or any(not state["last"] or not start <= day_of(k) <= day_of(state["last"]) for k in state["pinned"])):
        raise ValueError("Inconsistent history control record")
    return state


def _store(db, state):
    state["revision"] = secrets.token_hex(16)
    db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)",
               (META, json.dumps(state, separators=(",", ":"))))


def _era(first, view, epoch):
    return dict(start=str(first), method=METHOD, epoch=epoch, placement=view, pinned={},
                last=None, status="active" if view else "paused", shortened=False)


def open_numbers(history, first, view):
    """Only an explicit host opt-in can create this layer. Never reset on a restart."""
    db = history.db
    if history.annual_since is None:
        raise ValueError("Annual history required")
    day_of(str(first))
    state = _metadata(db)
    if state is None:
        if not view or not re.fullmatch("[0-9a-f]{64}", view):
            raise ValueError("Missing layout")
        _space(history)
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE nightly_numbers(
                day TEXT PRIMARY KEY, epoch INTEGER NOT NULL, method INTEGER NOT NULL,
                quality TEXT NOT NULL, periods INTEGER, spacing INTEGER, gap INTEGER) WITHOUT ROWID""")
            db.execute("CREATE INDEX eligible ON nightly_numbers(epoch,day) WHERE quality='ok'")
            state = _era(first, view, 1)
            _store(db, state)
        return state["revision"]
    else:
        read(history)
        return observe_placement(history, view)


def observe_placement(history, view):
    """A move away and back must still break continuity. Never silently rebase."""
    state = _metadata(history.db)
    if state and state["status"] == "active" and (not view or state["placement"] != view or state["method"] != METHOD):
        state["status"] = "paused"
        with history.db:
            _store(history.db, state)
    return state["revision"] if state else None


def _record(row):
    day, epoch, method, quality, count, spacing, gap = row
    day_of(day)
    if (quality not in QUALITY or type(epoch) is not int or epoch < 1 or type(method) is not int or method < 1
            or any(n is not None and (type(n) is not int or not 0 <= n <= limit)
                   for n, limit in ((count, 32), (spacing, 480), (gap, 600)))
            or quality == "ok" and (count is None or (count >= 2) != (spacing is not None))):
        raise ValueError("Invalid nightly values")
    return dict(date=day, epoch=epoch, method=method, quality=quality, periods=count, spacing=spacing, gap=gap)


def _reference(db, state):
    pinned = state["pinned"]
    eligible = db.execute("SELECT day FROM nightly_numbers WHERE epoch=? AND quality='ok' ORDER BY day LIMIT ?",
                          (state["epoch"], REFERENCE))
    if sorted(pinned) != [k for k, in eligible]:
        raise ValueError("Incomplete fixed reference")
    ref = []
    for day in sorted(pinned):
        raw = db.execute("SELECT * FROM nightly_numbers WHERE day=?", (day,)).fetchone()
        if not raw or signature(raw) != pinned[day] or raw[1:4] != (state["epoch"], state["method"], "ok"):
            raise ValueError("Missing or changed fixed reference")
        ref.append(_record(raw))
    return ref


def pending(history, days):
    state = _metadata(history.db)
    if not state or state["status"] != "active" or state["method"] != METHOD:
        return None
    if state["last"] and days and state["last"] > max(days):
        raise ValueError("Check the archive clock or restore")
    remaining = sorted(d for d in days if d >= state["start"] and (not state["last"] or d > state["last"]))
    if remaining:
        return remaining[0], state["revision"], len(remaining)


def _space(history):
    # Account for both the host reserve and the SQLite file budget without
    # ever invoking the archive's event/photo eviction for a new rollup.
    if (shutil.disk_usage(history.path.parent).free < RESERVE + 65536
            or history.scalar("PRAGMA page_count") * history.page_bytes + 65536 > BUDGET):
        raise OSError("No space for a nightly summary")


def append(history, key, values, revision):
    """Append in chronological order under the existing SQLite writer lock."""
    db = history.db
    state = _metadata(db)
    if (not state or state["status"] != "active" or state["revision"] != revision or state["method"] != METHOD
            or day_of(key) < day_of(state["start"]) or (state["last"] and key <= state["last"])):
        raise Changed
    _reference(db, state)
    raw = (key, state["epoch"], METHOD, values["quality"], *(values[k] for k in METRICS))
    _record(raw)
    _space(history)
    with db:
        db.execute("INSERT INTO nightly_numbers VALUES (?,?,?,?,?,?,?)", raw)
        state["last"] = key
        if values["quality"] == "ok" and len(state["pinned"]) < REFERENCE:
            state["pinned"][key] = signature(raw)
        if db.execute("SELECT count(*) FROM nightly_numbers").fetchone()[0] > MAX_NIGHTS:
            oldest = db.execute("SELECT day FROM nightly_numbers ORDER BY day LIMIT ?", (REFERENCE+1,)).fetchall()
            remove = next((d for d, in oldest if d not in state["pinned"]), None)
            if not remove:
                raise ValueError("Reference protected")
            db.execute("DELETE FROM nightly_numbers WHERE day=?", (remove,))
            state["shortened"] = True
        _store(db, state)
    return state["revision"]


def read(history, day=None):
    """One bounded page. Older epochs can be inspected but never enter a new reference."""
    db = history.db
    state = _metadata(db)
    if state is None:
        raise ValueError("No compact history")
    ref = _reference(db, state)
    count, first, last = db.execute("SELECT count(*),min(day),max(day) FROM nightly_numbers").fetchone()
    if (state["status"] == "cleared" and count or state["last"] and state["last"] != last
            or count > MAX_NIGHTS):
        raise ValueError("Incomplete nightly history")
    result = dict(status=state["status"], revision=state["revision"], first=first, last=last, count=count,
                  started=state["start"], shortened=state["shortened"], epoch=state["epoch"], method=state["method"])
    if not last:
        return result
    day = day or day_of(last)
    rows = [_record(row) for row in db.execute(
        "SELECT * FROM nightly_numbers WHERE day BETWEEN ? AND ? ORDER BY day DESC",
        (str(day-30*DAY), str(day)))]
    result["rows"] = rows
    result["through"] = str(day)
    if state["status"] == "active" and state["method"] == METHOD and day >= day_of(state["start"]):
        same = {r["date"]: r for r in rows if r["epoch"] == state["epoch"] and r["method"] == METHOD}
        result["comparison"] = compare(day, same, ref)
    return result


def manage(history, action, revision, view, now, zone=None):
    """Clear and stop, or begin a new era with the next complete 22:00–07:00 window."""
    db = history.db
    old = _metadata(db)
    if not old or old["revision"] != revision or action not in ("clear", "restart"):
        raise Changed
    today = datetime.fromtimestamp(now/1000, zone).date()
    first = today + DAY
    if window(first, zone)[0] <= now:
        first += DAY
    updated = _era(first, view, old["epoch"]+1)
    with db:
        if action == "clear":
            db.execute("DELETE FROM nightly_numbers")
            updated.update(status="cleared", placement=None)
        else:
            _, _, last = db.execute("SELECT count(*),min(day),max(day) FROM nightly_numbers").fetchone()
            if not view or not re.fullmatch("[0-9a-f]{64}", view) or (last and str(first) <= last):
                raise Changed
            _space(history)
            updated["shortened"] = old["shortened"]
        _store(db, updated)
    return read(history)
