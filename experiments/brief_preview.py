"""Print an invented private brief, or write it to a new HTML file with --html."""
import argparse
from dataclasses import replace
from datetime import date, timedelta, timezone
from pathlib import Path

from hub.brief import Alternative, Checks, Night, build
from hub.brief_page import html, text
from hub.history import iso
from hub.morning import window
from hub.passage import BRIGHT, DIM, PERSON, Route


MORNING = date(2030, 6, 8)
ROOMS = {"a": "Study", "b": "Hall", "c": "Library"}
SINCE = window(MORNING - timedelta(days=4), timezone.utc)[0]
LAYOUT = Route("a", "b", SINCE)
OTHER = Alternative("c", "patio", SINCE)


def example(day=MORNING, *, pairs=2, readings=True):
    start, end = window(day, timezone.utc)
    events = []

    def add(minute, room, kind):
        events.append(dict(id=f"{len(events):024x}", source_id="demo-" + room,
                           room_id=room, type=kind, at=iso(start + minute * 60_000)))

    for i in range(pairs):
        t = 40 + 100 * i
        add(t - 1, "a", PERSON)
        add(t - 0.5, "b", BRIGHT)
        add(t, "b", PERSON)
        add(t + 0.5, "b", PERSON)
        if i % 2:
            add(t + 3, "c", PERSON)
        add(t + 5.5, "b", "motion_in_view")
        add(t + 6, "b", PERSON)
        add(t + 6.5, "b", DIM)
        add(t + 7, "a", PERSON)
    report = dict(events=events, as_of_ms=end + 60_000, settings_version="sample",
                  history=dict(persistent=True, status="ok", retention_days=15))
    checks = ()
    if readings:
        # A fixed two-minute grid independent of the scripted crossings.
        checks = (Checks("a", start, end, 16200, 16200, 16200),
                  Checks("b", start, end, 16200, 16190, 16195),
                  *(Checks("c", t, t + 120_000, 60, 59, 60) for t in range(start, end, 120_000)))
    return Night(day, report, checks)


def preview():
    previous = [example(MORNING - timedelta(days=1), pairs=1, readings=False),
                example(MORNING - timedelta(days=2), pairs=0, readings=False)]
    review = build(example(), LAYOUT, ROOMS, {}, other=OTHER, previous=previous, zone=timezone.utc)
    return replace(review, synthetic=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, help="A new file for this synthetic example only")
    args = parser.parse_args()
    if args.html:
        with args.html.open("x", encoding="utf-8") as target:
            target.write(html(preview()))
    else:
        print(text(preview()), end="")
