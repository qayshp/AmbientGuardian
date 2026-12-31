"""Check the browser's saved-story reader offline, including DST and malformed text."""
from datetime import date, timezone
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from hub.history import iso
from hub.morning import render, window
from hub.story import build


DAY = date(2030, 1, 5)
TICKS = "10:00 PM | 11:00 PM | 12:00 AM | 1:00 AM | 2:00 AM | 3:00 AM | 4:00 AM | 5:00 AM | 6:00 AM"


def synthetic(empty=False):
    a, b = window(DAY, timezone.utc)
    events = [] if empty else [
        (5, "motion_in_view"), (5, "view_brighter"), (6, "person_detected"), (7, "view_darker"),
        (11, "view_brighter"), (12, "person_detected"), (13, "view_darker"),
        (41, "motion_in_view"), (43, "doorway_motion")]
    rows = [dict(at=iso(a + minute*60000), room_id="b", room_label="Hall | North",
                 id=str(i), source_id="camera", type=kind) for i, (minute, kind) in enumerate(events)]
    checks = dict(rooms=[dict(label=label, person=0, total=0, scene=0)
                         for label in ("Study", "Hall | North", "Loft")], gaps=[])
    report = dict(events=rows, history=dict(status="ok"), as_of_ms=b+60000, bathroom_review=checks)
    report["story"] = build(report, a, b, ("a", "b", "c"), checks, {}, zone=timezone.utc)
    return render(report, a, b, timezone.utc)


@unittest.skipUnless(shutil.which("node"), "Install Node.js to test the browser parser")
class StoryParserTests(unittest.TestCase):
    def parse(self, *copies):
        source = Path(__file__).resolve().parents[1] / "hub" / "web" / "snapshot.js"
        reader = source.read_text(encoding="utf-8") + """
const input = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(input.map(copy => parseMorningSnapshot(copy, process.argv[1]))));
"""
        result = subprocess.run(["node", "-e", reader, DAY.isoformat()], input=json.dumps(copies).encode(),
                                stdout=subprocess.PIPE, check=True, timeout=10)
        return json.loads(result.stdout)

    def test_counts_labels_and_corrupted_copies(self):
        data = synthetic()
        edits = [("v2", "v3"), ("1 to review", "0 to review"), ("Review |", "Unknown |"),
                 ("10:06 PM", "10:16 PM"), ("10:41 PM", "8:41 AM"), ("2 motion events", "3 motion events"),
                 ("B.M.", "B..?"), ("B.M.", "B.."), ("Timeline | 10:00 PM", "Timeline | 11:00 PM"),
                 ("End of review", ""), (" | Hall | North\nChecks", " | Wrong room\nChecks"),
                 ("Checks | ???? ????", "Checks | ???"), ("Checks | ????", "Checks | ?.?.")]
        parsed, empty, *invalid = self.parse(data, synthetic(True), *(data.replace(a, b) for a, b in edits))
        self.assertEqual([None]*len(edits), invalid)
        self.assertIsNone(empty["bathroom"]["possible"])
        self.assertEqual(empty["story"]["periods"], [])
        self.assertIsNone(parsed["passage"])
        self.assertEqual(parsed["bathroom"]["other"], "Loft")
        story = parsed["story"]
        self.assertFalse(story["replay"])
        self.assertEqual(story["tracks"][1]["bins"], "B.M." + "."*32)
        self.assertEqual(story["trips"][0]["status"], "Review")
        self.assertEqual(story["periods"][0]["title"], "Hall | North")
        self.assertEqual([p["motion"] for p in story["periods"]], [1, 2])
        self.assertEqual(story["labels"][-1], "6:45 AM")

    def test_coverage_categories_and_older_reports_without_checks_lines(self):
        data = synthetic().replace("Checks | ????", "Checks | psmp", 1)
        # Older v2 text without per-track Checks lines still opens as unknown.
        legacy = "\n".join(line for line in data.split("\n") if not line.startswith("Checks | ")).rstrip("\n") + "\n"
        parsed, old, bad_code, bad_length = self.parse(
            data, legacy, data.replace("Checks | psmp", "Checks | psmx"),
            synthetic().replace("Checks | ????", "Checks | ppp", 1))
        self.assertEqual(parsed["story"]["tracks"][0]["coverage"], "psmp" + "?"*32)
        self.assertEqual(parsed["story"]["tracks"][1]["coverage"], "?"*36)
        self.assertTrue(all(track["coverage"] == "?"*36 for track in old["story"]["tracks"]))
        self.assertIsNone(bad_code)
        self.assertIsNone(bad_length)

    def test_spring_and_autumn_offsets_follow_hub_time(self):
        copies = []
        for spring in (True, False):
            # Invent offsets directly to exercise this even without the host's zone database.
            before, after = ("-0800", "-0700") if spring else ("-0700", "-0800")
            data = synthetic(True).replace("22:00:00+00:00", "22:00:00" + before[:3] + ":00")
            data = data.replace("+00:00", after[:3] + ":00")
            ticks = TICKS.split(" | ")
            labels = [t + " " + before for t in ticks[:4]]
            labels += [t + " " + after for t in ticks[5 if spring else 3:]]
            data = data.replace(TICKS, " | ".join(labels)).replace(" ...."*9, " ...."*len(labels))
            data = data.replace("???? "*8 + "????", " ".join(["????"]*len(labels)))
            copies.extend([data, data.replace("1:00 AM " + before, "1:00 AM " + after)])
        spring, bad_spring, autumn, bad_autumn = self.parse(*copies)
        self.assertIsNone(bad_spring)
        self.assertIsNone(bad_autumn)
        self.assertEqual(spring["story"]["labels"][16], "3:00 AM -0700")
        self.assertEqual(autumn["story"]["labels"][12:17:4], ["1:00 AM -0700", "1:00 AM -0800"])
