"""Counterfactual morning reviews with invented events and known missing samples.

Run python -m experiments.night_replay. This is a fixed UTC exercise. It never
reads the pilot, estimates availability from events or changes the saved report.
"""
from dataclasses import dataclass
from datetime import date, datetime, timezone

from hub.history import iso, millis
from hub.morning import window
from hub.passage import BRIGHT, DIM, PERSON, Route, analyze, describe

START, END = window(date(2030, 5, 2), timezone.utc)
ROOMS = {"a": "Study", "b": "Hall", "c": "Library"}
ROUTE = Route("a", "b", START)
MOTION = "motion_in_view"


def at(local_time):
    hour, minute = map(int, local_time.split(":"))
    return START + ((hour - 22) % 24 * 60 + minute) * 60_000


def clock(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%I:%M %p").lstrip("0")


@dataclass(frozen=True)
class Loss:
    """Explicit loss in the fixture. Start included, end excluded."""
    room: str
    start: int
    end: int
    scene_available: bool

    def blocks(self, room, kind, when):
        return (room == self.room and self.start <= when < self.end
                and (kind == PERSON or not self.scene_available))

    def note(self):
        effect = ("No usable person checks. Scene samples still arrived."
                  if self.scene_available else "No usable person or scene checks.")
        return f"{ROOMS[self.room]}, {clock(self.start)} to {clock(self.end)}. {effect}"


RETURN = Loss("b", at("01:37"), at("01:39"), False)
CONFLICT = Loss("a", at("03:44"), at("03:49"), True)


def events(losses):
    """Two staged round trips, two unrelated Hall visitors and one light-only change."""
    rows = []

    def add(when, room, kind):
        if not any(loss.blocks(room, kind, when) for loss in losses):
            rows.append(dict(id=f"{len(rows):024x}", at=iso(when), type=kind, room_id=room,
                             source_id="demo-" + room, room_label=ROOMS[room]))

    for first, second, trip in (("23:12", "23:18", True), ("01:30", "01:38", True),
                                ("03:42", "03:51", False)):
        start, end = at(first), at(second)
        if trip:
            add(start - 45_000, "a", PERSON)
        add(start - 10_000, "b", BRIGHT)
        add(start, "b", PERSON)
        if trip:
            add(start + 60_000, "c", PERSON)
        else:
            # One person remains in Study while two others pass separately.
            add(at("03:46"), "a", PERSON)
            add(at("03:47"), "a", BRIGHT)
        add(end - 5_000, "b", MOTION)
        add(end, "b", PERSON)
        add(end + 10_000, "b", DIM)
        if trip:
            add(end + 30_000, "a", PERSON)
    add(at("05:00"), "b", BRIGHT)
    add(at("05:02"), "b", DIM)
    return rows


def replay(losses, *, end=END):
    """Rerun the rule on a prefix. A later return or light cannot explain an earlier cutoff."""
    if not START < end <= END:
        raise ValueError("Choose a cutoff inside the example night")
    rows = [row for row in events(losses) if millis(row["at"]) < end]
    report = dict(events=rows, history=dict(persistent=True, status="ok", retention_days=15),
                  as_of_ms=END)
    return analyze(report, START, end, ROUTE, ROOMS, {})


def other_room(pair, rows, room, losses=None):
    """Check a single room between the closest sightings, including both endpoints.

    Only this staged example has a complete list of injected losses. An absent
    list means unknown checks. No outcome establishes a destination.
    """
    start, end = pair["first"][1], pair["second"][0]
    if any(row["room_id"] == room and row["type"] == PERSON
           and start <= millis(row["at"]) <= end for row in rows):
        return "person detected"
    if losses is None or any(loss.room == room and loss.start <= end and start < loss.end
                             for loss in losses):
        return "checks unknown or incomplete"
    return "no person detection in the example"


def comparison():
    """Hold the underlying activity fixed while changing what can be observed."""
    cut = Loss("b", RETURN.start, END, False)
    lines = ["Same activity, two recordings | synthetic example | UTC",
             f"Recording A. {cut.note()} Recording B has no injected loss."]
    for end, label in ((END, "Full night"), (cut.start, f"Before {clock(cut.start)} in both")):
        a, b = replay([cut], end=end), replay([], end=end)
        lines.append(f"{label}. Hall sighting groups · A {a['groups']}, B {b['groups']}. "
                     f"Matching pairs · A {a['count']}, B {b['count']}.")
    lines.append("The missing return changed the count. The staged trips were identical.")

    lost = Loss("c", at("01:31"), at("01:36"), True)
    lines.extend(["", "Same trip, different evidence in another room", lost.note()])
    for label, losses in (("Original", []), ("With missing person checks", [lost])):
        pair = replay(losses)["pairs"][1]
        left, right = clock(pair["first"][1]), clock(pair["second"][0])
        status = other_room(pair, events(losses), lost.room, losses)
        lines.append(f"{label}. Hall sightings at {left} and {right}. Library — {status}.")
    lines.append("A missing Library detection cannot establish a visit elsewhere.")
    return "\n".join(lines)


def preview(losses):
    """Keep the fixture's ground truth out of the caregiver-facing interpretation."""
    losses = tuple(sorted(losses, key=lambda loss: loss.start))
    result = replay(losses)
    story = describe(result, START, END, timezone.utc)
    lines = ["Example night | May 1–2, 2030 | UTC", ""]
    if losses:
        lines.extend(loss.note() for loss in losses)
    else:
        lines.append("No missing checks were introduced in this example.")
    if story["reason"]:
        return "\n".join(lines + ["", story["reason"]])
    lines.extend(["", "Recorded activity"])
    for item in story["times"]:
        first, last = item["first_minute"], item["last_minute"]
        when = f"at {first}" if first == last else f"first at {first} and last at {last}"
        lines.append(f"{item['room']} detected a person {when}.")
    if not result["pairs"]:
        return "\n".join(lines + ["", story["headline"], story["explanation"], story["away"]])
    lines.extend(["", story["headline"] + " through the Hall"])
    if losses:
        lines.append("Missing checks can hide a return or make unrelated sightings look like a trip.")
    else:
        lines.append("The cameras cannot confirm who moved or where they went.")
    paired = set()
    rows = events(losses)
    for pair, entry in zip(result["pairs"], story["entries"], strict=True):
        start, end = pair["first"][0], pair["second"][1]
        paired.update((start, end))  # Each pass in this fixture has a single person record.
        affected = [ROOMS[loss.room] for loss in losses if loss.room in (ROUTE.origin, ROUTE.passage)
                    and loss.start <= end and start < loss.end]
        warning = " Missing checks in " + " and ".join(affected) + " during this pair." if affected else ""
        nearby = [f"{row['room_label']} detected a person at {clock(millis(row['at']))}."
                  for row in rows if row["type"] == PERSON and row["room_id"] != ROUTE.passage
                  and start <= millis(row["at"]) <= end]
        lines.append(" ".join([f"Hall sightings at {entry['clocks']}, {entry['gap']} apart." + warning,
                               *nearby]))
    lines.append(f"Time between paired sightings totaled {story['elapsed']}. " + story["away"])
    for row in rows:
        when = millis(row["at"])
        if row["type"] == PERSON and row["room_id"] == ROUTE.passage and when not in paired:
            lines.append(f"The Hall sighting at {clock(when)} had no matching sighting. It is excluded.")
    return "\n".join(lines)


if __name__ == "__main__":
    print(preview([RETURN, CONFLICT]))
    print()
    print(comparison())
