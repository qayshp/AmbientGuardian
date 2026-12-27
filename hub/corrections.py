"""Caregiver annotations for a verified comparison. Never change the estimate or report."""
from datetime import datetime
import hashlib
import json
import re

from .morning import DAY

EVENING_FIELDS = ("bedtime", "arrival")
FIELDS = (*EVENING_FIELDS, "start")
CLOCK = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")


class CorrectionError(ValueError):
    def __init__(self, status):
        self.status = status
        super().__init__("Correction unavailable")


def validate(change):
    if (not isinstance(change, dict) or set(change) - {"arrival"} != {"date", "version", "bedtime", "start"}
            or not isinstance(change["date"], str)
            or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", change["date"])
            or not isinstance(change["version"], str)
            or not re.fullmatch("[a-f0-9]{64}", change["version"])
            or any(v is not None and (not isinstance(v, str) or not CLOCK.fullmatch(v))
                   for v in (change.get(field) for field in FIELDS))):
        raise CorrectionError(400)
    try:
        day = datetime.fromisoformat(change["date"]).date()
        if day.year <= 1:
            raise ValueError
    except ValueError as exc:
        raise CorrectionError(400) from exc


def _instant(day, field, clock, zone):
    if field in EVENING_FIELDS:
        if 12 <= clock.hour < 18:
            raise ValueError("Outside overnight window")
        if clock.hour >= 18:
            day -= DAY
    wall = datetime.combine(day, clock)
    if wall.tzinfo is not None:  # The original includes an explicit clock-change offset.
        return int(wall.timestamp())
    candidates = {int(wall.replace(tzinfo=zone, fold=f).timestamp()) for f in (0, 1)}
    valid = [s for s in candidates if datetime.fromtimestamp(s, zone).replace(tzinfo=None) == wall]
    if len(valid) != 1:
        raise ValueError("Skipped or repeated minute")
    return valid[0]


def _values(day, values, original, zone, now=None):
    stamps, result = {}, dict.fromkeys(FIELDS)
    for field in FIELDS:
        value = values.get(field)
        if value is None:
            continue
        clock = datetime.strptime(value, "%H:%M").time()
        stamp = stamps[field] = _instant(day, field, clock, zone)
        if now is not None and stamp * 1000 > now:
            raise ValueError("Future time")
        label = original[field]["time"]
        delta = None
        if label:
            fmt = "%I:%M %p" + (" %z" if re.search(r" [+-][0-9]{4}$", label) else "")
            estimate = datetime.strptime(label, fmt).timetz()
            delta = (stamp - _instant(day, field, estimate, zone)) // 60
        result[field] = dict(value=value, time=clock.strftime("%I:%M %p").lstrip("0"), delta=delta)
    # Someone can settle before or after reaching the bedroom.
    if "start" in stamps and any(stamps[k] >= stamps["start"] for k in EVENING_FIELDS if k in stamps):
        raise ValueError("Morning start must follow the corrected overnight times")
    return result


def check_record(day, record, zone):
    # Original format-1 records lack arrival. Reading them never changes the file.
    if (not isinstance(record, dict) or set(record) - {"arrival"} != {"revision", "original", "bedtime", "start"}
            or type(record["revision"]) is not int or record["revision"] < 1
            or not isinstance(record["original"], dict)
            or not record["original"].keys() <= (set(FIELDS) & record.keys())):
        raise ValueError("Invalid annotation")
    for field, item in record["original"].items():
        if (not isinstance(item, dict) or set(item) != {"time", "reason"}
                or not isinstance(item["reason"], str)
                or (item["time"] is not None and not isinstance(item["time"], str))):
            raise ValueError("Invalid estimate")
    for field in FIELDS:
        v = record.get(field)
        if v is not None and (not isinstance(v, str) or not CLOCK.fullmatch(v) or field not in record["original"]):
            raise ValueError("Invalid correction")
    _values(day, record, record["original"], zone)


def annotate(context, days, zone, now, change=None):
    """Return row updates without mutating the context before a successful save."""
    updates = []
    for row in context["week"]["rows"]:
        # A pending morning has no final estimate to pin for later comparison.
        if row["state"] != "records" or not row.get("routine") or row.get("morningPending"):
            continue
        key = row["date"]
        day = datetime.fromisoformat(key).date()
        record = days.get(key, dict(revision=0, original={}, bedtime=None, start=None))
        routine = {**row["routine"], **record["original"]}
        routine.setdefault("arrival", dict(time=None, reason="No bedroom arrival estimate is available."))

        def version():
            data = json.dumps([context["digest"], key, routine, record], sort_keys=True)
            return hashlib.sha256(data.encode("ascii")).hexdigest()

        if change and key == change["date"]:
            if version() != change["version"]:
                raise CorrectionError(409)
            # A legacy dashboard omits arrival. Only an explicit null clears it.
            values = {k: change.get(k, record.get(k)) for k in FIELDS}
            try:
                _values(day, values, routine, zone, now)
            except (ValueError, OverflowError, OSError) as exc:
                raise CorrectionError(400) from exc
            changed = {k for k in FIELDS if record.get(k) != values[k]}
            if changed:
                record = days[key] = dict(record, revision=record["revision"] + 1,
                                          original=record["original"].copy())
                for k in changed:
                    if values[k] is not None:
                        record["original"].setdefault(k, routine[k])
                    record[k] = values[k]
            change = None
        updates.append((row, routine, dict(version=version(), **_values(day, record, routine, zone))))
    if change:
        raise CorrectionError(404)
    return updates
