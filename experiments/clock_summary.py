"""Recount the published three-clock trial. No device or private logs needed."""
from collections import Counter, defaultdict
import csv
from pathlib import Path

TRIAL = Path(__file__).resolve().parents[1] / "docs" / "guardianclock-30min.csv"


def totals(rows):
    counts = defaultdict(Counter)
    minutes = defaultdict(set)
    for row in rows:
        device = row["device"]
        minute = int(row["minute"])
        if minute in minutes[device]:
            raise ValueError(f"Duplicate minute for {device} at {minute}")
        minutes[device].add(minute)
        stats = {k: int(v) for k, v in row.items() if k not in ("device", "minute")}
        if not (0 <= stats["new_frames_within_2s"] <= stats["jpegs_received"]
                <= stats["frame_slots_logged"] <= stats["planned_frame_polls"] == 30
                and 0 <= stats["matching_clock_checks"] <= stats["clock_checks"]):
            raise ValueError(f"Inconsistent counts for {device} at {minute}")
        counts[device].update(stats)
    if len(counts) != 3 or any(m != set(range(1, 31)) for m in minutes.values()):
        raise ValueError("Expected 30 distinct minutes for each of three devices")
    return counts


def main():
    with TRIAL.open(encoding="utf-8-sig", newline="") as source:
        devices = totals(csv.DictReader(source))
    for name, stats in devices.items():
        expected, logged = stats["planned_frame_polls"], stats["frame_slots_logged"]
        received, fresh = stats["jpegs_received"], stats["new_frames_within_2s"]
        print(f"{name}: {fresh}/{expected} new within 2 s ({fresh/expected:.1%}), "
              f"{expected-logged} skipped, {logged-received} failed, "
              f"{received-fresh} other JPEGs, "
              f"{stats['matching_clock_checks']}/{stats['clock_checks']} clock matches")
    print("Grouped by scheduled poll start. Minute totals cannot recover receipt gaps or ages.")


if __name__ == "__main__":
    main()
