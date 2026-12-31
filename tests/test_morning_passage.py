"""Synthetic 07:00-08:45 passage review checks. No cameras, photos or household files."""
from datetime import date, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import time
import unittest
try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover
    ZoneInfo = None
    ZoneInfoNotFoundError = Exception

from hub.corrections import CorrectionError
from hub.dashboard import Dashboard
from hub.history import iso
from hub.morning import window
from hub.outings import morning_review
from hub.passage import Route
from hub.report_store import (
    DIRECTION_PREFIX, MORNING_DIRECTION_PREFIX, MORNING_OUTING_PREFIX, OUTING_PREFIX,
)
from hub.retention import PHOTO_MS
from hub.story import _clock
from hub.trip_history import receipt

DAY = date(2030, 1, 3)
START, END = window(DAY, timezone.utc)
UNTIL = END + 105 * 60_000
KEYS = ("a", "b", "c")
LABELS = ("Study", "Hall", "Loft")
CLOCK = _clock(END, UNTIL, timezone.utc)
MOVE, PERSON = "motion_in_view", "person_detected"


def event(at, room="b", kind=MOVE, n=0):
    return dict(id=f"{n:024x}", at=iso(at), room_id=room, room_label=room, type=kind, source_id="s-" + room)


def burst(at, *, person=True, second=1000):
    rows = [event(at, "b", MOVE)]
    if person:
        rows.append(event(at + second, "b", PERSON))
    return rows


def review(rows, *, observed=None, has_events=True):
    rows = sorted(rows, key=lambda e: e["at"])
    return morning_review(rows, KEYS, LABELS, END, UNTIL, CLOCK,
                          observed_end=UNTIL if observed is None else observed,
                          available=lambda ids: ids, has_events=has_events)


class MorningPassageTests(unittest.TestCase):
    def test_boundary_ownership_and_cutoffs(self):
        rows = []
        for n, item in enumerate(burst(END - 120_000) + burst(END + 180_000) +
                              burst(END + 20 * 60_000) + burst(END + 24 * 60_000)):
            rows.append(dict(item, id=f"{n:024x}"))
        # An event exactly at 08:45 is excluded. 08:44 stays unresolved.
        rows.append(dict(event(UNTIL, "b", MOVE), id="f" * 24))
        rows.append(dict(event(UNTIL - 60_000, "b", MOVE), id="e" * 24))
        rows.append(dict(event(UNTIL - 59_000, "b", PERSON), id="d" * 24))
        detail, _, pairs = review(rows)
        self.assertEqual([p[0] for p in pairs], ["morning-passage0"])
        boundary, = detail["boundary"]
        self.assertEqual((boundary["start"], boundary["end"], boundary["paired"]),
                         ("6:58 AM", "7:03 AM", True))
        self.assertIn("overnight totals are unchanged", boundary["note"])
        self.assertEqual([i["start"] for i in detail["items"]], ["7:20 AM", "8:44 AM"])
        self.assertEqual([i["status"] for i in detail["items"]], ["Review", "Unresolved"])
        self.assertTrue(detail["items"][1]["unfinished"])
        self.assertIn("8:45 AM cutoff", detail["items"][1]["reason"])
        self.assertNotIn("8:45 AM", [i["start"] for i in detail["items"]])
        # A new start exactly at 07:00 belongs to the morning window.
        rows = []
        for n, item in enumerate(burst(END) + burst(END + 4 * 60_000)):
            rows.append(dict(item, id=f"b{n:024x}"))
        detail, _, pairs = review(rows)
        self.assertEqual(detail["boundary"], [])
        self.assertEqual(len(pairs), 1)
        self.assertEqual(detail["items"][0]["start"], "7:00 AM")
        self.assertEqual(detail["items"][0]["status"], "Review")

    def test_contrary_evidence_and_incomplete_coverage_never_make_an_estimate(self):
        rows = burst(END + 10 * 60_000) + burst(END + 14 * 60_000)
        rows.append(event(END + 12 * 60_000, "c", PERSON))
        rows = [dict(e, id=f"c{n:024x}") for n, e in enumerate(rows)]
        detail, _, _ = review(rows)
        item, = detail["items"]
        self.assertEqual((item["status"], item["contrary"], item["limited"]), ("Excluded", True, True))
        self.assertIn("Loft recorded a person between", item["reason"])
        self.assertIn("Coverage for this window is unavailable", detail["coverage"])
        self.assertNotIn("Possible", json.dumps(detail))
        self.assertEqual(detail["counts"], dict(observedPairs=1, review=0, excluded=1, unresolved=0))

    def test_partial_morning_and_unavailable_or_empty_records(self):
        detail, _, _ = review([], observed=END + 20 * 60_000, has_events=False)
        self.assertEqual(detail["state"], "empty")
        self.assertIn("Activity is unknown", detail["note"])
        detail, _, _ = review([dict(event(END + 5 * 60_000), id="1" * 24)],
                              observed=END + 20 * 60_000)
        self.assertEqual((detail["state"], detail["partial"]), ("partial", True))
        self.assertEqual(detail["observedEnd"], "7:20 AM")
        self.assertIn("not a measured zero", detail["note"])
        details, stills, _ = review([], has_events=True)
        self.assertEqual(details["state"], "records")
        self.assertIn("not a measured zero", details["note"])
        self.assertEqual(details["items"], [])
        self.assertEqual(stills, {})

    def test_clock_change_day_uses_the_report_local_window(self):
        try:
            zone = ZoneInfo("America/Los_Angeles")
        except ZoneInfoNotFoundError:
            self.skipTest("Pacific time zone unavailable")
        day = date(2026, 11, 1)
        _, end = window(day, zone)
        until = end + 105 * 60_000
        clock = _clock(end, until, zone)
        rows = [dict(event(end + 10 * 60_000, "b", MOVE), id="1" * 24),
                dict(event(end + 14 * 60_000, "b", MOVE), id="2" * 24)]
        detail, _, _ = morning_review(sorted(rows, key=lambda e: e["at"]), KEYS, LABELS,
                                      end, until, clock, observed_end=until)
        self.assertEqual([i["start"] for i in detail["items"]], ["7:10 AM"])
        self.assertEqual(detail["items"][0]["bursts"], ["7:10 AM", "7:14 AM"])


class MorningContextTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.day = date.today() - timedelta(days=1)
        self.start, self.end = window(self.day)
        self.dash = Dashboard([(k, "http://127.0.0.1:1/v1/frame", "synthetic") for k in "abc"],
                              root / "settings.json", False, history_path=root / "archive.sqlite3",
                              morning_route=Route("a", "b", 0, "c"), morning_reports=True)
        self.addCleanup(self.dash.state.close)
        self.dash.set_settings(dict(rooms=dict(a="Study", b="Hall", c="Loft"), sources=[
            dict(id=k, room=k, label="Private name", event_images=k == "b", enabled=True) for k in "abc"]))
        self.n = 0

    def add(self, when, room="b", signal=MOVE, photo=False):
        self.n += 1
        event_id = f"{self.n:024x}"
        self.dash.state._timeline.archive.import_event(dict(
            id=event_id, source_id=room, room=room, label="Private name",
            at=iso(when), type=signal, direction=None))
        if photo:
            self.dash.state._timeline.archive.attach(event_id, b"synthetic")
        return event_id

    def pair(self, at, room="b"):
        self.add(at, room, MOVE)
        self.add(at + 1000, room, PERSON, photo=room == "b")

    def write(self):
        self.assertEqual(self.dash.reports.check(self.dash.morning_snapshot, self.end + 60_000), "ready")
        return self.dash.reports.download(str(self.day))

    def test_morning_review_keeps_overnight_unchanged_and_supports_reviews(self):
        # Overnight pair and movement stay exactly as before.
        self.pair(self.start + 120 * 60_000)
        self.pair(self.start + 124 * 60_000)
        # A crossing sequence and two morning sequences.
        self.pair(self.end - 120_000)
        self.pair(self.end + 180_000)
        self.pair(self.end + 20 * 60_000)
        self.pair(self.end + 24 * 60_000)
        self.pair(self.end + 40 * 60_000)
        self.pair(self.end + 44 * 60_000)
        self.add(self.end + 42 * 60_000, "c", PERSON)
        saved = self.write()
        context = self.dash.morning_context(str(self.day))
        self.assertEqual(context["digest"], sha256(saved).hexdigest())
        night = context["week"]["rows"][0]
        self.assertEqual(night["periods"], 2)  # midnight and 6:58 AM; crossing adds no count
        self.assertIsNone(night["possible"])
        passage = context["morningPassage"]
        self.assertEqual(passage["state"], "records")
        self.assertEqual(len(passage["items"]), 2)
        self.assertEqual([i["status"] for i in passage["items"]], ["Review", "Excluded"])
        boundary, = passage["boundary"]
        self.assertEqual((boundary["start"], boundary["end"]), ("6:58 AM", "7:03 AM"))
        # Crossing sequence is not a duplicate morning lead.
        self.assertEqual([i["start"] for i in passage["items"]], ["7:20 AM", "7:40 AM"])
        self.assertEqual([p["key"] for p in passage["patterns"]],
                         ["morning-passage0", "morning-passage1"])
        # Stable window-specific targets and photos.
        targets = {i["id"]: i for i in context["morningOutingReviews"]["items"]}
        self.assertEqual(len(targets), 2)
        self.assertTrue(all(i["original"] == "Pair" and i["window"] == "morning"
                            for i in targets.values()))
        self.assertIn("morning-passage0", context["stills"])
        self.assertNotIn("Private name", json.dumps(context))
        self.assertEqual(context["digest"], sha256(self.dash.reports.download(str(self.day))).hexdigest())
        # Save and clear the morning review through the existing outing endpoint path.
        item = next(i for i in targets.values() if i["refs"] == ["morning-passage0"])
        change = dict(date=str(self.day), outing=item["id"], version=item["version"],
                      assessment="bathroom", window="morning")
        rated = self.dash.morning_context(str(self.day), outing=change)
        saved_item = next(i for i in rated["morningOutingReviews"]["items"] if i["id"] == item["id"])
        self.assertEqual((saved_item["assessment"], saved_item["window"]), ("bathroom", "morning"))
        self.assertFalse(any(x["id"] == item["id"]
                             for x in rated.get("outingReviews", {}).get("items", [])))
        cleared = self.dash.morning_context(str(self.day), outing=dict(
            change, version=saved_item["version"], assessment=None))
        cleared_item = next(i for i in cleared["morningOutingReviews"]["items"] if i["id"] == item["id"])
        self.assertIsNone(cleared_item["assessment"])
        saved_again = self.dash.morning_context(str(self.day), outing=dict(
            change, version=cleared_item["version"], assessment="uncertain"))["morningOutingReviews"]
        saved_again = next(i for i in saved_again["items"] if i["id"] == item["id"])
        with self.assertRaises(CorrectionError):
            self.dash.morning_context(str(self.day), outing=dict(
                change, version=item["version"], assessment="uncertain"))
        # Morning save files are separate and expire with the report window.
        folder = self.dash.reports.folder
        self.assertTrue(list(folder.glob(MORNING_OUTING_PREFIX + "*.json")))
        self.assertFalse(list(folder.glob(OUTING_PREFIX + "*.json")))
        self.assertEqual(self.dash.reports.download(str(self.day)), saved)
        # A later arrival changes identities; the old review is left unmatched.
        self.add(self.end + 60 * 60_000, "b", MOVE)
        changed = self.dash.morning_context(str(self.day))
        self.assertNotEqual({i["id"] for i in changed["morningOutingReviews"]["items"]},
                            {item["id"]} | set(targets))
        self.assertEqual(changed["morningOutingReviews"]["unmatched"], 1)

    def test_morning_direction_plan_save_clear_and_expiry(self):
        for offset in (20, 24):
            self.add(self.end + offset * 60_000, "b", MOVE, photo=True)
            self.add(self.end + offset * 60_000 + 500, "b", MOVE, photo=True)
            self.add(self.end + offset * 60_000 + 1000, "b", PERSON, photo=True)
            self.add(self.end + offset * 60_000 + 1500, "b", PERSON, photo=True)
        saved = self.write()
        context = self.dash.morning_context(str(self.day))
        offers = context["morningDirectionChecks"]
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["window"], "morning")
        plan = self.dash.morning_context(str(self.day), direction_token=offers[0]["token"])
        self.assertEqual((plan.window, plan.index), ("morning", 0))
        now = int(time.time() * 1000)
        outcome = dict(token=plan.token, index=plan.index, side="left", outcome="both", last="right")
        change = dict(date=str(self.day), side="left", window="morning",
                      receipts=[receipt(str(self.day), outcome, now)],
                      version=context["morningTripHistory"][0]["version"])
        saved_context = self.dash.morning_context(str(self.day), direction_change=change)
        self.assertEqual(set(saved_context), {"date", "digest", "morningTripHistory"})
        row = saved_context["morningTripHistory"][0]
        self.assertEqual((row["side"], row["checked"], row["likely"]), ("left", 1, 0))
        self.assertEqual(row["entries"][0]["direction"], "both")
        self.assertEqual(self.dash.morning_context(str(self.day)).get("tripHistory", []),
                         [])  # overnight direction history stays empty
        self.assertEqual(self.dash.reports.download(str(self.day)), saved)
        self.assertTrue(list(self.dash.reports.folder.glob(MORNING_DIRECTION_PREFIX + "*.json")))
        self.assertFalse(list(self.dash.reports.folder.glob(DIRECTION_PREFIX + "*.json")))
        with self.assertRaises(CorrectionError):
            self.dash.morning_context(str(self.day), direction_change=change)
        cleared = self.dash.morning_context(str(self.day), direction_change=dict(
            change, side=None, receipts=[], version=row["version"]))
        self.assertIsNone(cleared["morningTripHistory"][0]["side"])
        self.assertEqual(self.dash.reports.download(str(self.day)), saved)
        # Short lifetime cleanup removes morning records independently.
        self.dash.reports._retire_outings(self.start + PHOTO_MS)
        self.assertFalse(list(self.dash.reports.folder.glob(MORNING_OUTING_PREFIX + "*.json")))
        self.assertFalse(list(self.dash.reports.folder.glob(MORNING_DIRECTION_PREFIX + "*.json")))

    def test_overnight_saved_report_totals_and_week_stay_unchanged(self):
        self.pair(self.start + 120 * 60_000)
        self.pair(self.start + 124 * 60_000)
        saved = self.write()
        before = self.dash.morning_context(str(self.day))
        self.pair(self.end + 20 * 60_000)
        self.pair(self.end + 24 * 60_000)
        after = self.dash.morning_context(str(self.day))
        # The saved overnight file is authoritative and its bytes did not change.
        self.assertEqual(self.dash.reports.download(str(self.day)), saved)
        for key in ("story", "passageActivity", "tripHistory", "outingReviews"):
            self.assertEqual(before.get(key), after.get(key), key)
        self.assertEqual(before["week"]["summary"], after["week"]["summary"])
        for field in ("state", "coverage", "periods", "possible", "review", "gap", "gapRange",
                      "bins", "startSpacing", "interruptions"):
            self.assertEqual(before["week"]["rows"][0].get(field),
                             after["week"]["rows"][0].get(field), field)
        self.assertEqual(before["morningPassage"]["state"], "empty")
        self.assertIn("Activity is unknown", before["morningPassage"]["note"])
        self.assertEqual(before["morningPassage"]["items"], [])
        self.assertEqual(len(after["morningPassage"]["items"]), 1)
        self.assertEqual(after["morningPassage"]["items"][0]["status"], "Review")


if __name__ == "__main__":
    unittest.main()
