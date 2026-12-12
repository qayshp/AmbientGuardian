from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from hub.events import Event, Timeline
from hub.history import History, iso


class SightingGroupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "private" / "history.sqlite3"
        self.base = int(time.time() * 1000) - 600_000
        self.now = time.monotonic()
        self.settings = {s: dict(label=s, room="West", enabled=True, event_images=True) for s in ("a", "b")}

    def timeline(self, persistent=True):
        timeline = Timeline(self.settings, self.now, self.path if persistent else None)
        self.addCleanup(timeline.close)
        return timeline

    def add(self, timeline, seq, *, at=None, source="a", room="West", label=None,
            kind="person_detected", image=None, memory=False):
        event = dict(id=f"{seq:024x}", at=iso(self.base + (seq * 1000 if at is None else at)), type=kind,
                     source_id=source, room=room, label=label or source, direction=None)
        if memory or not timeline.archive:
            timeline.events[event["id"]] = Event(self.now, event, image, None)
        else:
            timeline.archive.import_event(event, image)
        return event

    def test_old_and_memory_only_histories_group_with_original_still_and_real_change_boundaries(self):
        for persistent in (False, True):
            with self.subTest(persistent=persistent):
                timeline = self.timeline(persistent)
                self.add(timeline, 1)
                first = self.add(timeline, 2, image=b"second frame")
                latest = self.add(timeline, 3)
                self.add(timeline, 4, kind="view_darker")
                self.add(timeline, 5)
                self.add(timeline, 6, source="b")
                self.add(timeline, 7)
                self.add(timeline, 8, label="renamed")
                self.add(timeline, 9, label="renamed", room="East")
                self.add(timeline, 10, label="renamed", room="East", at=129_000)
                self.add(timeline, 11, label="renamed", room="East", at=249_001)
                page = timeline.page(self.now, grouped=True)
                self.assertEqual(page["rooms"], ["East", "West"])
                self.assertEqual([r["count"] for r in page["events"]], [1, 2, 2, 1, 1, 1, 3])
                group = page["events"][-1]
                self.assertEqual((group["at"], group["id"]), (latest["at"], latest["id"]))
                self.assertEqual((group["image_at"], group["image_id"]), (first["at"], first["id"]))
                self.assertEqual(group["first_at"], iso(self.base + 1000))
                self.assertEqual(timeline.image(group["image_id"], self.now), b"second frame")
                raw = timeline.page(self.now)["events"]
                self.assertEqual(len(raw), 11)
                self.assertEqual([row["label"] for row in raw[3:5]], ["renamed", "a"])
                timeline.reconfigure("a", self.now, purge=True, reset_person=False)
                group = timeline.page(self.now, grouped=True)["events"][-1]
                self.assertEqual((group["count"], group["image_id"], group["image_at"], group["has_image"]),
                                 (3, None, None, False))

    def test_filtered_archive_and_unsaved_events_preserve_hidden_boundaries_and_do_not_double_count(self):
        timeline = self.timeline()
        self.add(timeline, 1)
        self.add(timeline, 2, kind="motion_in_view")  # Archived, hidden by type.
        self.add(timeline, 3)
        self.add(timeline, 4, room="East", memory=True)  # Unsaved, hidden by room.
        self.add(timeline, 5)
        self.add(timeline, 6)
        duplicate = self.add(timeline, 6, image=b"pending", memory=True)
        rows = timeline.page(self.now, room="West", kind="person_detected", grouped=True)["events"]
        self.assertEqual([r["count"] for r in rows], [2, 1, 1])
        self.assertEqual(rows[0]["image_id"], duplicate["id"])
        self.assertEqual(timeline.image(rows[0]["image_id"], self.now), b"pending")
        with patch.object(History, "records", side_effect=sqlite3.OperationalError):
            recent = timeline.page(self.now, grouped=True)
            self.assertEqual(len(recent["events"]), 2)
            self.assertEqual(timeline.health()["status"], "degraded")

    def test_merged_rooms_share_filters_and_groups_without_rewriting_records(self):
        aliases = {"Old West": "West"}
        for persistent in (False, True):
            with self.subTest(persistent=persistent):
                timeline = self.timeline(persistent)
                first = self.add(timeline, 1, image=b"original")
                second = self.add(timeline, 2, room="Old West")
                self.add(timeline, 3, room="East")  # Different room still interrupts the run.
                fourth = self.add(timeline, 4, room="Old West", memory=True)
                newest = self.add(timeline, 5)
                original = timeline.snapshot(self.now)

                for room in ("West", "Old West"):
                    with patch("hub.events.PAGE_SIZE", 2), patch("hub.history.PAGE_SIZE", 2):
                        recent = timeline.page(self.now, room=room, room_aliases=aliases)
                        older = timeline.page(self.now, recent["next_cursor"], room=room, room_aliases=aliases)
                        rows = recent["events"] + older["events"]
                        self.assertEqual([(row["id"], row["room"]) for row in rows],
                                         [(e["id"], e["room"]) for e in (newest, fourth, second, first)])
                        self.assertIsNone(older["next_cursor"])
                    result = timeline.page(self.now, room=room, grouped=True, room_aliases=aliases)
                    self.assertEqual([(row["id"], row["count"]) for row in result["events"]],
                                     [(newest["id"], 2), (second["id"], 2)])
                    self.assertEqual(result["events"][-1]["image_id"], first["id"])

                self.assertEqual(timeline.snapshot(self.now), original)
                self.assertEqual(timeline.image(first["id"], self.now), b"original")

    def test_group_larger_than_raw_page_survives_restart_and_group_cursor_uses_oldest_member(self):
        timeline = self.timeline()
        for seq in range(1, 155):
            self.add(timeline, seq, kind="motion_in_view" if seq in (1, 153) else "person_detected")
        with patch("hub.events.PAGE_SIZE", 3):
            first = timeline.page(self.now, grouped=True)
            self.assertEqual([r["count"] for r in first["events"]], [1, 1, 151])
            cursor = first["next_cursor"]
            self.assertTrue(cursor)
            reopened = self.timeline()
            self.add(reopened, 155)
            tail = reopened.page(self.now, before=cursor, grouped=True)
            self.assertEqual([r["id"] for r in tail["events"]], [f"{1:024x}"])
            self.assertIsNone(tail["next_cursor"])
            with self.assertRaises(ValueError):
                reopened.page(self.now, before=cursor)
            with self.assertRaises(ValueError):
                reopened.page(self.now, before=cursor, room="West", grouped=True)
            raw_cursor = timeline.page(self.now)["next_cursor"]
            with self.assertRaises(ValueError):
                timeline.page(self.now, before=raw_cursor, grouped=True)
