"""Replay the synthetic side-room challenge from #68 against the current rule.

Run python -m experiments.replay_brief /path/to/trusted/checkout/of/pr-68
from this checkout. The argument supplies the original benchmark code and
fixtures. When those are present in the current tree the path is optional.
"""
import argparse
from collections import Counter
from pathlib import Path
import runpy

from hub.night_checks import Point, review_checks
from hub.passage import Route
from hub.route_review import assess


def predict(rec, rooms, clock):
    """Use only the event and check scripts. Never pass observer marks to assess."""
    keys = rec.route.origin, rec.route.passage, rec.alternative
    route = Route(keys[0], keys[1], rec.start, keys[2])
    # Each script with known checks gets idealized two-second scene replies
    # and person results outside its declared loss intervals. No extra hits.
    points = {}
    if rec.losses is not None:
        for key in keys:
            losses = [(a, b) for room, a, b in rec.losses if room == key]
            points[key] = [Point(t, person=not any(a <= t < b for a, b in losses), scene=True)
                           for t in range(rec.start, rec.end, 2000)]
    checks = review_checks(rec.report(), {}, route, rooms, {}, points, rec.start, rec.end)
    return assess(rec.rows, keys, tuple(rooms[k] for k in keys), checks, points, clock)


def run(benchmark):
    cases = benchmark["recordings"]()
    found = {name: predict(rec, benchmark["ROOMS"], benchmark["clock"]) for name, rec in cases.items()}
    marks = {name: [] for name in cases}
    crossing, ids, at = benchmark["Crossing"], benchmark["IDS"], benchmark["at"]
    for row in benchmark["read"]("observer.csv"):
        if row["destination"] == "Side room":
            name = row["example"]
            period = cases[name].period
            marks[name].append(crossing(ids[row["origin"]], ids[row["via"]],
                                        at(period, row["start"]), at(period, row["return"])))

    print("Synthetic challenge only. Results do not establish field accuracy.")
    print(f"{len(cases)} scripts, {sum(map(len, marks.values()))} side-room marks")
    print("Each score shows matched, missed, extra. Adding Review is a sensitivity check.")
    groups = [("Possible",), ("Possible", "Review")]
    totals = [Counter(), Counter()]
    counts = Counter()
    for name, rec in cases.items():
        outcomes = found[name]
        counts.update(row["status"] for row in outcomes)
        scores = []
        for statuses, total in zip(groups, totals):
            guesses = [crossing(rec.route.origin, rec.route.passage, row["first"], row["last"])
                       for row in outcomes if row["status"] in statuses]
            score = benchmark["score"](marks[name], guesses)
            values = dict(matched=len(score.errors), missed=len(score.missed), extra=len(score.extra))
            total.update(values)
            scores.append("/".join(map(str, values.values())))
        print(name, *scores, ", ".join(row["status"] for row in outcomes) or "No pair")
    for statuses, total in zip(groups, totals):
        print(" + ".join(statuses), dict(total))
    print("Decisions", dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, nargs="?", default=Path.cwd())
    script = parser.parse_args().checkout.resolve() / "experiments" / "route_benchmark.py"
    if not script.is_file():
        parser.error("Supply a local checkout containing experiments/route_benchmark.py from #68.")
    run(runpy.run_path(str(script)))
