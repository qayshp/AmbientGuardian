"""Synthetic archives only. Exercise the real writer, leases, snapshots and reads."""
from contextlib import closing
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from hub.events import Event, Timeline
from hub.history import History, iso, supervisor_identity
from hub.leases import lease, writer_path
from hub.morning import DAY, window
from hub.report_store import MorningReports
from hub.retention import (ANNUAL_ID, APP_ID, DAY_MS, PHOTO_MS, anniversary_cutoff,
                           archive_policy, change_policy)


def ms(when):
    return int(datetime.fromisoformat(when).replace(tzinfo=timezone.utc).timestamp() * 1000)


def clock(stamp):
    return patch("time.time", return_value=stamp / 1000)


def sample(k, stamp):
    return dict(id=f"{k:024x}", source_id="a", label="Clock", room="Study",
                at=iso(stamp), type="person_detected", direction=None)


def report(start, end):
    return dict(as_of_ms=end, history=dict(persistent=True, status="ok"), events=[
        dict(at=iso(start), room_id="id", type="view_brighter", room_label="Study")])


class AnnualHistory(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.root / "demo.sqlite3"
        self.settings = self.root / "settings.json"
        self.source = dict(enabled=True, event_images=True, room="Study", label="Clock")
        self.settings.write_text(json.dumps(dict(sources=[dict(self.source, id="a")])))
        self.settings.chmod(0o600)
        self.t = ms("2031-07-10T12:00:00")
        self.event = sample(1, self.t)
        self.key = self.event["id"]
        with clock(self.t), History(self.path, decisions={"a": True}) as h:
            self.scope = h.report_scope()
            self.assertTrue(h.import_event(self.event, b"photo"))
            self.identity = supervisor_identity(h.db, {"a": True})

    def convert(self, at=None, enable=True, preview=False):
        with clock(self.t if at is None else at):
            return change_policy(self.path, self.settings, enable=enable, preview=preview)

    def test_conversion_is_explicit_reversible_and_leased(self):
        original = self.path.read_bytes()
        self.assertTrue(self.convert(preview=True))
        self.assertEqual(original, self.path.read_bytes())
        with lease(writer_path(self.path)) as free:
            self.assertTrue(free)
            with self.assertRaises(ValueError):
                self.convert()
        self.assertTrue(self.convert())
        self.assertFalse(self.convert(self.t + 1000))
        with clock(self.t + 1000), History(self.path, decisions={"a": True}, expected_archive=self.identity) as h:
            self.assertEqual(h.scalar("PRAGMA application_id"), ANNUAL_ID)
            self.assertEqual(h.annual_since, self.t)
            self.assertEqual(h.report_scope(), self.scope)
            self.assertEqual(h.image(self.key), b"photo")
            self.assertTrue(h.import_event(sample(2, self.t + 10), b"new"))
        self.assertTrue(self.convert(self.t + 2000, enable=False))
        with clock(self.t + 2000), History(self.path) as h:
            self.assertIsNone(h.annual_since)
            self.assertEqual(h.scalar("PRAGMA application_id"), APP_ID)
            self.assertEqual([h.image(e["id"]) for e in h.page()["events"]], [b"new", b"photo"])

    def test_inconsistent_markers_and_interrupted_change_refuse_pruning(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON settings BEGIN SELECT RAISE(ABORT,'fixture'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                self.convert()
            self.assertIsNone(archive_policy(db))
            db.execute("DROP TRIGGER fail")
            self.convert()
            db.execute(f"PRAGMA application_id={APP_ID}")
            with clock(self.t + 40*DAY_MS), self.assertRaises(ValueError):
                History(self.path)
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 1)

    def test_rollback_declines_aging_data_and_wrong_roster(self):
        text = self.settings.read_text()
        self.settings.write_text(text.replace('"a"', '"b"'))
        with self.assertRaises(ValueError):
            self.convert()
        self.settings.write_text(text)
        self.convert(self.t + PHOTO_MS - 2000)
        for offset in (0, DAY_MS):
            with self.assertRaises(ValueError):
                self.convert(self.t + PHOTO_MS + offset, enable=False)
        with clock(self.t + 16*DAY_MS), History(self.path) as h:
            self.assertIsNotNone(h.annual_since)
            self.assertEqual(len(h.page()["events"]), 1)
            self.assertIsNone(h.image(self.key))

    def test_equal_boundaries_late_attachment_and_grouped_and_raw_pages(self):
        self.convert()
        later = sample(2, self.t + 1000)
        with clock(self.t + 1000):
            timeline = Timeline({"a": self.source}, 0, self.path)
            self.addCleanup(timeline.close)
            h = timeline.archive
            self.assertTrue(h.import_event(later))
            self.assertEqual(h.available_images({self.key}, {"a"}), {self.key})
            self.assertEqual(timeline.page(1, grouped=True)["events"][0]["image_id"], self.key)
        with clock(self.t + PHOTO_MS - 1):
            self.assertEqual(timeline.image(self.key, 2), b"photo")
        with clock(self.t + PHOTO_MS):
            # Logical expiry applies before physical pruning.
            self.assertEqual(h.scalar("SELECT count(*) FROM images"), 1)
            self.assertIsNone(h.image(self.key))
            self.assertEqual(h.available_images({self.key}, {"a"}), set())
            self.assertFalse(h.page()["events"][-1]["has_image"])
            timeline.events[self.key] = Event(0, self.event, b"retry", ("session",))
            self.assertIsNone(timeline.image(self.key, 3))
            self.assertIsNone(timeline.events[self.key].jpeg)
            self.assertFalse(any(e["has_image"] for e in timeline.page(3)["events"]))
            self.assertEqual(timeline.page(3, grouped=True)["events"][0]["count"], 2)
            self.assertIsNone(timeline.page(3, grouped=True)["events"][0]["image_id"])
            self.assertEqual(len(list(timeline.window(3, self.t, self.t+2000))), 2)
            h.last_prune = -1e20
            h.prune()
            self.assertEqual(h.scalar("SELECT count(*) FROM images"), 0)
            self.assertFalse(h.attach(self.key, b"late"))
            self.assertTrue(h.import_event(self.event, b"late"))
            self.assertEqual(h.scalar("SELECT count(*) FROM images"), 0)
            self.assertTrue(h.attach(later["id"], b"on time"))
        with clock(ms("2032-07-10T11:59:59.999")):
            self.assertEqual(len(h.page()["events"]), 2)
        with clock(ms("2032-07-10T12:00:00")):
            self.assertEqual([e["id"] for e in h.page()["events"]], [later["id"]])
            self.assertFalse(h.import_event(self.event))
            self.assertEqual(timeline.health()["photo_retention_days"], 15)
            self.assertEqual(timeline.health()["event_retention"], "calendar_year")

    def test_restore_after_long_outage_purges_in_batches_and_preserves_only_eligible_events(self):
        self.convert()
        with clock(self.t + 150*DAY_MS), History(self.path) as h:
            for i in range(2, 98):
                h.import_event(sample(i, self.t + 150*DAY_MS), b"image")
            self.assertFalse(h.import_event(sample(99, self.t - PHOTO_MS)))
            self.assertFalse(h.import_event(sample(100, self.t + 151*DAY_MS), b"future"))
            self.assertEqual(h.scalar("SELECT count(*) FROM images"), 96)
        with clock(self.t + 400*DAY_MS), History(self.path) as h:
            self.assertEqual(h.scalar("SELECT count(*) FROM images"), 0)
            self.assertEqual(h.scalar("SELECT count(*) FROM events"), 96)
            self.assertFalse(h.available_images({self.key}, {"a"}))

    def test_leap_day_and_millisecond_anniversaries(self):
        self.assertEqual(anniversary_cutoff(ms("2032-02-29T14:52")), ms("2031-03-01")-1)
        self.assertEqual(anniversary_cutoff(ms("2032-03-01")), ms("2031-03-01"))
        self.assertLess(anniversary_cutoff(ms("2033-02-28T23:59:59.999")), ms("2032-02-29"))
        self.assertEqual(anniversary_cutoff(ms("2033-03-01T00:00:00.123")), ms("2032-03-01")+123)

    def test_preserves_downloads_and_checks_owned_report_before_undo(self):
        store = MorningReports(self.path, self.scope)
        self.assertEqual(store.check(report, self.t), "ready")
        files = {p.name: p.read_bytes() for p in store.folder.iterdir()}
        self.convert()
        self.assertEqual({p.name: p.read_bytes() for p in store.folder.iterdir()}, files)
        target = next(store.folder.glob("overnight-*.txt"))
        target.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.convert(enable=False)
        self.assertEqual(target.read_bytes(), b"changed")

    def test_through_date_is_exclusive_in_both_modes_and_follows_the_signed_cursor(self):
        self.convert()
        with clock(self.t + DAY_MS):
            timeline = Timeline({"a": self.source}, 0, self.path)
            self.addCleanup(timeline.close)
            end = self.t + 1000
            with timeline.archive.db as db:
                db.executemany("INSERT INTO events VALUES (?,?,'view_brighter','a','Clock','Study',NULL)",
                               [(f"{n:024x}", self.t + n) for n in range(2, 105)]
                               + [("0"*24, end), ("f"*24, end+1)])
            pending = sample(110, end)
            timeline.events[pending["id"]] = Event(0, pending, None, None)
            for grouped in (False, True):
                scope = dict(room="Study", grouped=grouped)
                page = timeline.page(1, until=end, **scope)
                cursor = page["next_cursor"]
                last = timeline.page(1, before=cursor, **scope)
                self.assertIsNone(last["next_cursor"])
                self.assertEqual([int(e["id"], 16) for e in page["events"] + last["events"]],
                                 list(range(104, 0, -1)))
                with self.assertRaises(ValueError):
                    timeline.page(1, before=cursor, until=end, **scope)
                for bad in (-1, 0, "1", 1.1, True, 253402300800000):
                    with self.assertRaises(ValueError):
                        timeline.page(1, until=bad, **scope)

    def test_annual_storage_pressure_and_withdrawal_do_not_remove_events(self):
        self.convert()
        with clock(self.t + DAY_MS), patch("hub.history.BUDGET", 440*1024):
            timeline = Timeline({"a": self.source}, 0, self.path)
            self.addCleanup(timeline.close)
            for i in range(2, 10):
                timeline.archive.import_event(sample(i, self.t+i), bytes(115*1024))
            self.assertGreater(timeline.archive.evicted_images, 0)
            self.assertEqual(len(timeline.page(0)["events"]), 9)
            timeline.reconfigure("a", 1, purge=True, reset_person=False)
            self.assertEqual(timeline.archive.scalar("SELECT count(*) FROM images"), 0)
            self.assertEqual(timeline.archive.scalar("SELECT count(*) FROM events"), 9)

    def test_indexed_room_list_omits_expired_rooms_and_keeps_aliases(self):
        self.convert()
        with clock(self.t + DAY_MS), History(self.path) as h:
            for i, room in enumerate(("A", "Older", "A", "Z", "Z", "Étage"), 1):
                self.assertTrue(h.import_event(dict(sample(i+10, self.t+i), room=room)))
            self.assertEqual(h.rooms_since(self.t + 2), ["A", "Z", "Étage"])
            self.assertEqual(h.rooms_since(self.t + 6), [])
            self.assertEqual(h.rooms_since(self.t - 1), ["A", "Older", "Study", "Z", "Étage"])

    def test_year_of_reports_and_three_daily_corrections_survive_and_expire(self):
        first = date(2031, 3, 2)
        last = date(2032, 3, 1)
        start = window(first, timezone.utc)[0]
        store = MorningReports(self.path, self.scope, zone=timezone.utc, annual_since=start)
        index = store._open(first)
        edits = dict(format=1, archive=self.scope, days={})
        for offset in range(366):
            d = first + DAY*offset
            key = str(d)
            data = b"AmbientGuardian | Overnight activity\n" + key.encode()
            store._file(key).write_bytes(data)
            index["files"][key] = [window(d, timezone.utc)[0], hashlib.sha256(data).hexdigest()]
            original = {k: dict(time=t, reason="Morning fixture. " * 6)
                        for k, t in (("bedtime","9:00 PM"), ("arrival","9:10 PM"), ("start","6:30 AM"))}
            edits["days"][key] = dict(revision=1, original=original, bedtime="21:20", arrival="21:30", start="06:40")
        self.assertEqual(d, last)
        store._store(index)
        store.annotations.write_text(json.dumps(edits))
        self.assertGreater(store.index.stat().st_size, 16384)
        self.assertGreater(store.annotations.stat().st_size, 131072)
        now = ms("2032-03-01T21:59:59.999")
        self.assertEqual(store.check(report, now), "ready")
        self.assertEqual(len(store.status()["mornings"]), 366)
        with clock(now):
            self.assertIsNotNone(store.download(str(first)))
        with patch.object(store, "_verified", wraps=store._verified) as read:
            self.assertEqual(store.check(report, now), "ready")
            read.assert_not_called()
        with clock(now+1):
            self.assertIsNone(store.download(str(first)))
        self.assertEqual(store.check(report, now+1), "ready")
        self.assertFalse(store._file(str(first)).exists())
        self.assertNotIn(str(first), json.loads(store.annotations.read_bytes())["days"])
        self.assertIn(str(first + DAY), json.loads(store.annotations.read_bytes())["days"])
