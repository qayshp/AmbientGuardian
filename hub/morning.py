"""Plain-text snapshots of the dashboard's overnight records. No image or ID fields."""
from collections import Counter
from datetime import datetime, time, timedelta, timezone
import unicodedata

from .history import millis
from .passage import text_lines
from .story import lines as story_lines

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


def period(start, end, zone=None):
    def stamp(ms):
        value = datetime.fromtimestamp(ms / 1000, zone)
        return (value if zone else value.astimezone()).isoformat(" ", timespec="seconds")
    return f"{stamp(start)} to {stamp(end)} (end excluded)"


def _label(value):
    # Keep a label on one line, even when importing legacy names.
    return " ".join("".join(" " if unicodedata.category(c).startswith("C") else c
                            for c in value).split())[:100]


def _counts(rows):
    kinds = Counter(row["type"] for row in rows)
    return (len(rows), kinds["person_detected"], kinds["motion_in_view"] + kinds["doorway_motion"],
            kinds["view_brighter"], kinds["view_darker"])


def _check_lines(review, clock, story=None):
    lines = ["Camera checks | Hub local time"]
    for i, room in enumerate(review["rooms"], 1):
        lines.append(f'Room {i} | {room["person"]} of {room["total"]} person checks usable | '
                     f'{room["scene"]} scene replies | {_label(room["label"])}')
    for gap in review["gaps"]:
        lines.append(f'Gap | {gap["index"]} | {clock(gap["start"])} to {clock(gap["end"])} | {gap["reason"]}')
    if story:
        return lines + story_lines(story)
    counts = Counter(row["status"] for row in review["outcomes"])
    lines.extend(["Bathroom estimate | Experimental", f'Other route | {_label(review["other"])}',
                  f'Possible | {counts["Possible"] or "unknown"}', f'Excluded | {counts["Excluded"]}',
                  f'Unresolved | {counts["Unresolved"]}',
                  "Limits | Only pairs with enough checks on the other route qualify. "
                  "Missed crossings or different people can change the count. No visit is confirmed."])
    for i, row in enumerate(review["outcomes"], 1):
        lines.append(f'Pair {i} | {row["status"]} | {row["note"]}')
    return lines


def matches_records(copy, current):
    """Compare totals and the hour/group breakdown. Room renames are harmless."""
    marker = "\nClock hours with records\n"
    return ("\nStorage reported a problem." not in copy
            and copy.split("\n", 6)[4:6] == current.split("\n", 6)[4:6]
            and copy.partition(marker)[2] == current.partition(marker)[2])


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
    checks = report.get("bathroom_review")
    offset_change = local(start_ms).utcoffset() != local(end_ms).utcoffset()
    total, person, motion, up, down = _counts(rows)
    lines = [
        "AmbientGuardian | Overnight activity",
        period(start_ms, end_ms, zone),
        f"Snapshot saved from records available at {stamp(report['as_of_ms'])}.",
        "",
        " | ".join((count(total, "record"), count(person, "person detection"), count(motion, "motion event"))),
        " | ".join((count(up, "brightening"), count(down, "dimming"))),
        "",
        ("Camera checks are samples. Activity between checks may be missed." if checks else
         "Coverage unknown. Missing records can mean missing observations."),
        "One person can trigger many detections. Motion and light can have other causes.",
        "These records cannot establish who was there, sleep, trips or time in a room.",
    ]
    if report["history"]["status"] != "ok":
        lines.append("Storage reported a problem. Some records may be missing.")
    if checks:
        def minute(ms):
            return local(ms).strftime("%H:%M %z" if offset_change else "%H:%M")
        lines.extend(["", *_check_lines(checks, minute, report.get("story"))])
    if "passage_review" in report and "story" not in report:
        story = report["passage_review"]
        if checks and not story["reason"]:
            story = dict(story, rule=story["rule"] + " For the bathroom estimate, "
                         "compare the closest sightings only. A person on the other route excludes the pair. "
                         "Motion there, conflicting evidence or insufficient checks leave it unresolved. "
                         "Each minute on that route needs at least 15 person results and 15 scene replies, "
                         "with no break over 10 seconds. The passage and origin also need scene replies.")
            if story["count"]:
                story["headline"] = count(story["count"], "passage pair")
        lines.extend(["", *text_lines(story)])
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
