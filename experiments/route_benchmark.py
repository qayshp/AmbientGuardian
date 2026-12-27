"""Compare passage-pairs-v1 to independent, invented observer marks.

Run python -m experiments.route_benchmark. No private inputs or dashboard needed.
"""
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from hub.history import iso, millis
from hub.passage import PERSON, Route, analyze

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "routes"
ROOMS = {"a": "Study", "b": "Hall", "c": "Library"}
IDS = {value: key for key, value in ROOMS.items()}
TOLERANCE = 15_000  # Scoring convention for these independent scripts only.


def read(name):
    with (FIXTURES / name).open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def at(period, stamp):
    if period not in ("day", "night"):
        raise ValueError("Unknown example window")
    day = "01" if period == "night" and stamp >= "22:00:00" else "02"
    return millis(f"2030-05-{day}T{stamp}Z")


def clock(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%H:%M:%S")


@dataclass(frozen=True)
class Crossing:
    origin: str
    passage: str
    start: int
    end: int

    def __post_init__(self):
        if self.origin == self.passage or self.end <= self.start:
            raise ValueError("Expected a route and two ordered marks")


@dataclass(frozen=True)
class Score:
    errors: tuple  # Signed (first, second) timing errors in ms, prediction minus mark.
    missed: tuple
    extra: tuple


def score(marks, candidates, tolerance=TOLERANCE):
    """One-to-one, same route and both endpoints within the agreed tolerance.

    These scripts have widely spaced marks. Reject an ambiguous assignment
    instead of breaking ties to the advantage of the detector.
    """
    if type(tolerance) is not int or tolerance < 0:
        raise ValueError("Expected a non-negative tolerance in milliseconds")
    edges = []
    for i, mark in enumerate(marks):
        for j, candidate in enumerate(candidates):
            if (mark.origin, mark.passage) != (candidate.origin, candidate.passage):
                continue
            delta = candidate.start - mark.start, candidate.end - mark.end
            if max(map(abs, delta)) <= tolerance:
                edges.append((i, j, delta))
    left = {i for i, _, _ in edges}
    right = {j for _, j, _ in edges}
    if len(edges) != len(left) or len(edges) != len(right):
        raise ValueError("Ambiguous benchmark marks. Adjudicate separately.")
    return Score(tuple(e for _, _, e in edges),
                 tuple(m for i, m in enumerate(marks) if i not in left),
                 tuple(c for j, c in enumerate(candidates) if j not in right))


@dataclass(frozen=True)
class Recording:
    name: str
    period: str
    start: int
    end: int
    route: Route
    rows: tuple
    # None means unknown. An empty tuple explicitly says no injected gaps.
    losses: tuple | None

    @property
    def alternative(self):
        return "c" if self.route.origin == "a" else "a"

    def report(self):
        return dict(events=list(self.rows), as_of_ms=self.end,
                    history=dict(persistent=True, status="ok", retention_days=15))

    def pairs(self):
        result = analyze(self.report(), self.start, self.end, self.route, ROOMS, {})
        return tuple(Crossing(self.route.origin, self.route.passage, p["first"][1], p["second"][0])
                     for p in result.get("pairs", ()))

    def other_room(self, pair):
        """Like the #31 experiment, only this fixture knows exactly what was lost."""
        if any(r["room_id"] == self.alternative and r["type"] == PERSON
               and pair.start <= millis(r["at"]) <= pair.end for r in self.rows):
            return "overlap"
        if self.losses is None or any(
            room == self.alternative and a <= pair.end and pair.start < b
            for room, a, b in self.losses
        ):
            return "unknown"
        return "compatible"


def recordings():
    """Build the detector's inputs without access to the observer's route log."""
    sightings = read("sightings.csv")
    examples = {}
    for sample in read("windows.csv"):
        name, period = sample["example"], sample["period"]
        if name in examples:
            raise ValueError("Duplicate example")
        start, end = (("22:00:00", "07:00:00") if period == "night" else ("08:00:00", "18:00:00"))
        a, b = at(period, start), at(period, end)
        route = Route(IDS[sample["configured_origin"]], "b", a)
        availability = sample["person_checks"]
        if availability == "gap":
            loss = IDS[sample["missing_in"]], at(period, sample["from"]), at(period, sample["until"])
            if not a <= loss[1] < loss[2] <= b:
                raise ValueError("Out of range loss")
            losses = (loss,)
        elif availability in ("unknown", "available"):
            losses = None if availability == "unknown" else ()
        else:
            raise ValueError("Unknown check status")
        rows = []
        for hit in sightings:
            if hit["example"] != name:
                continue
            room, t = IDS[hit["room"]], at(period, hit["at"])
            if not a <= t < b or (hit["kind"] == PERSON and any(
                r == room and first <= t < last for r, first, last in losses or ()
            )):
                raise ValueError("Sighting outside the window or inside a person-check gap")
            rows.append(dict(id=f"{len(rows):024x}", at=iso(t), type=hit["kind"], room_id=room,
                             source_id="fixture-" + room, room_label=ROOMS[room]))
        examples[name] = Recording(name, period, a, b, route, tuple(rows), losses)
    if {r["example"] for r in sightings} != examples.keys():
        raise ValueError("Check the example names")
    return examples


def evaluate():
    examples = recordings()
    proposals = {k: v.pairs() for k, v in examples.items()}
    truth = {key: [] for key in examples}
    for item in read("observer.csv"):
        rec = examples[item["example"]]
        mark = Crossing(IDS[item["origin"]], IDS[item["via"]],
                        at(rec.period, item["start"]), at(rec.period, item["return"]))
        if not rec.start <= mark.start < mark.end < rec.end:
            raise ValueError("Observer marks must be inside the example")
        truth[rec.name].append((mark, item["destination"]))
    for key, rec in examples.items():
        pairs = proposals[key]
        marks = truth[key]
        outcomes = tuple(rec.other_room(p) for p in pairs)
        all_routes = score([m for m, _ in marks], pairs)
        side_only = score([m for m, dest in marks if dest == "Side room"],
                          [p for p, result in zip(pairs, outcomes, strict=True) if result == "compatible"])
        yield rec, pairs, outcomes, all_routes, side_only


def preview():
    lines = ["Invented routes | May 1–2, 2030 | local time UTC"]
    totals = [[0, 0, 0], [0, 0, 0]]
    for rec, pairs, outcomes, all_routes, side_only in evaluate():
        lines.extend(["", f"{rec.name} ({rec.period})"])
        if rec.losses is None:
            lines.append("Person checks unknown.")
        for room, start, end in rec.losses or ():
            lines.append(f"{ROOMS[room]} person checks missing {clock(start)} to {clock(end)}.")
        for row in rec.rows:
            lines.append(f"  {clock(millis(row['at']))} {row['room_label']} · {row['type'].replace('_', ' ')}")
        for p, outcome in zip(pairs, outcomes, strict=True):
            lines.append(f"Hall at {clock(p.start)} and {clock(p.end)}. {ROOMS[rec.alternative]} "
                         f"comparison · {outcome}. {(p.end-p.start)//1000} seconds between sightings.")
        for i, result in enumerate((all_routes, side_only)):
            for j, values in enumerate((result.errors, result.missed, result.extra)):
                totals[i][j] += len(values)
        for m in all_routes.missed:
            lines.append(f"Missed mark from {ROOMS[m.origin]} · {clock(m.start)} to {clock(m.end)}.")
        for p in all_routes.extra:
            lines.append(f"Extra pair for {ROOMS[p.origin]} · {clock(p.start)} to {clock(p.end)}.")
        for first, last in all_routes.errors:
            lines.append(f"Matched timing error in seconds · start {first/1000:+g}, return {last/1000:+g}.")
    for label, (matched, missed, extra) in zip(("Configured returns", "Side-room screen"), totals, strict=True):
        lines.append(f"{label} · {matched} matched, {missed} missed, {extra} extra.")
    lines.append("A pair cannot establish who moved, the destination or time away. "
                 "Only the invented observer script supplies those route labels.")
    return "\n".join(lines)


if __name__ == "__main__":
    print(preview())
