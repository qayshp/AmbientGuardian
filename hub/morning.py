"""Plain-text snapshots of the dashboard's overnight records. No image or ID fields."""
from collections import Counter
from datetime import datetime, time, timedelta, timezone
import unicodedata

from .history import millis
from .passage import text_lines

DAY = timedelta(days=1)


def window(morning, zone=None):
    """Resolve each local boundary independently, including on clock-change days."""
    def boundary(day, hour):
        wall = datetime.combine(day, time(hour))
        stamp = int(wall.replace(tzinfo=zone).timestamp())
        if datetime.fromtimestamp(stamp, zone).replace(tzinfo=None) != wall:
            raise ValueError("Invalid local time boundary")
        return stamp * 1000

    return boundary(morning - DAY, 22), boundary(morning, 7)


def group_records(rows, minutes):
    """Rows come from legacy_report in (UTC time, ID) order. Match web/app.js."""
    groups = []
    previous = None
    for row in rows:
        current = millis(row["at"])
        if previous is None or current - previous > minutes * 60_000:
            groups.append([])
        groups[-1].append(row)
        previous = current
    return groups


def _label(value):
    # Keep a label on one line, even when importing legacy names.
    return " ".join("".join(" " if unicodedata.category(c).startswith("C") else c
                            for c in value).split())[:100]


def _counts(rows):
    kinds = Counter(row["type"] for row in rows)
    return (len(rows), kinds["person_detected"], kinds["motion_in_view"] + kinds["doorway_motion"],
            kinds["view_brighter"], kinds["view_darker"])


def render(report, start_ms, end_ms, zone=None):
    """Use host wall time unless a test supplies a zone. No inference about gaps."""
    def local(ms):
        if zone is None:
            return datetime.fromtimestamp(ms / 1000, timezone.utc).astimezone()
        return datetime.fromtimestamp(ms / 1000, zone)

    def stamp(ms):
        return local(ms).isoformat(" ", timespec="seconds")

    def clock(row):
        instant = local(millis(row["at"]))
        return instant.strftime("%H:%M:%S %z" if offset_change else "%H:%M:%S")

    def count(n, name):
        return f"{n:,} {name}" + ("" if n == 1 else "s")

    rows = report["events"]
    offset_change = local(start_ms).utcoffset() != local(end_ms).utcoffset()
    total, person, motion, up, down = _counts(rows)
    lines = [
        "AmbientGuardian | Overnight activity",
        f"{stamp(start_ms)} to {stamp(end_ms)} (end excluded)",
        f"Snapshot saved from records available at {stamp(report['as_of_ms'])}.",
        "",
        " | ".join((count(total, "record"), count(person, "person detection"), count(motion, "motion event"))),
        " | ".join((count(up, "brightening"), count(down, "dimming"))),
        "",
        "Coverage unknown. Missing records can mean missing observations.",
        "One person can trigger many detections. Motion and light can have other causes.",
        "These records cannot establish who was there, sleep, trips or time in a room.",
    ]
    if report["history"]["status"] != "ok":
        lines.append("Storage reported a problem. Some records may be missing.")
    if "passage_review" in report:
        lines.extend(["", *text_lines(report["passage_review"])])
    if not rows:
        lines.append("No records were available for this window. Activity is unknown.")
        return "\n".join(lines) + "\n"

    rooms, hours = {}, {}
    for row in rows:
        rooms.setdefault(row["room_id"], []).append(row)
        hour = local(millis(row["at"])).strftime("%m-%d %H:00 %z")
        hours.setdefault(hour, []).append(row)

    def section(title):
        lines.extend(["", title, "  Total   Person   Motion   Lighter   Darker   Group"])

    def detail(group, label):
        lines.append("{:7,d} {:8,d} {:8,d} {:9,d} {:8,d}   {}".format(*_counts(group), label))

    section("Rooms with records")
    for group in rooms.values():
        detail(group, _label(group[0]["room_label"]))
    section("Clock hours with records")
    for hour, group in hours.items():
        detail(group, hour)
    only = [hour for hour, group in hours.items()
            if all(row["type"] == "person_detected" for row in group)]
    if only:
        lines.extend(["", "Only person detections were recorded in these hours:", "  " + ", ".join(only)])
    lines.extend(["", "Groups combine signals across rooms. A gap longer than the limit starts a new",
                  "group. Times show the first and last records, even when there are gaps inside."])
    for minutes in (5, 2):
        groups = group_records(rows, minutes)
        section(f"{count(len(groups), 'group')} with a {minutes}-minute limit")
        for group in groups:
            times = clock(group[0])
            if len(group) > 1:
                times += " - " + clock(group[-1])
            detail(group, times)
    return "\n".join(lines) + "\n"
