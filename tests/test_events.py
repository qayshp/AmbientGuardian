import unittest
from unittest.mock import patch

from hub.core import Camera
from hub.events import scene_header
from hub.fixture import FIXTURES, fixture_node
from hub.rooms import RoomState


class EventTests(unittest.TestCase):
    def setUp(self):
        self.settings = {"node": {"room": "West", "label": "Tablet", "enabled": True, "event_images": True}}
        self.state = RoomState(self.settings, now=0)
        self.jpeg = (FIXTURES / "upright.jpg").read_bytes()

    def submit(self, seq, at, visible, *events, **changes):
        row = dict(source_id="node", version=1, health="ok", freshness="fresh", session="session_a",
                   sequence=seq, capture_elapsed_ms=int(at*1000), age_upper_ms=50, time_basis="fixture-production",
                   person_visible=visible, scene_supported=True, scene_events=events)
        row.update(changes)
        number, _ = self.state.begin_round({"node"}, now=at)
        self.state.observe("node", row, poll_round=number, now=at+.1, wall=1000+at+.1, jpeg=self.jpeg)
        return self.state.snapshot(now=at+.1)

    def test_transitions_scene_age_same_frame_and_missing_model(self):
        first = self.submit(1, 1, True)
        self.assertEqual([e["type"] for e in first["events"]], ["person_detected"])
        first_seen = first["last_seen"]["at"]
        scene = self.submit(2, 2, None, (1, 2, 2000, "brightened"), health="model_unavailable")
        bright = scene["events"][0]
        self.assertEqual((bright["type"], bright["at"], bright["has_image"]),
                         ("view_brighter", "1970-01-01T00:16:42.050+00:00", True))
        self.assertIsNone(scene["current"]["room"])
        self.assertEqual(scene["last_seen"]["at"], first_seen)
        self.assertTrue(scene["sources"][0]["scene_supported"])
        self.assertIsNone(self.state.snapshot(4.2)["sources"][0]["scene_supported"])
        self.assertEqual(self.state.event_image(bright["id"], 2.1), self.jpeg)
        delayed = self.submit(3, 3, True, (1, 2, 2000, "brightened"), (2, 2, 2150, "left_to_right"))
        self.assertEqual(len(delayed["events"]), 3)
        self.assertEqual(delayed["events"][0]["direction"], "left_to_right")
        self.assertFalse(delayed["events"][0]["has_image"])
        self.submit(4, 4, False)
        after = self.submit(5, 5, True)
        self.assertEqual(sum(e["type"] == "person_detected" for e in after["events"]), 2)
        late = self.submit(6, 20, True, (3, 2, 2200, "movement"))
        self.assertEqual(len(late["events"]), 4)

    def test_no_prestart_remap_disabled_or_stale_history_and_image_purge(self):
        event = self.submit(1, 2, True)["events"][0]
        config = {"node": dict(self.settings["node"], room="East", event_images=False)}
        self.state.configure(config, now=5)
        self.assertIsNone(self.state.event_image(event["id"], 5))
        result = self.submit(2, 6, False, (1, 1, 2000, "dimmed"), (2, 2, 6000, "movement"))
        self.assertEqual([(e["room"], e["has_image"]) for e in result["events"]], [("East", False), ("West", False)])
        self.assertEqual(self.submit(2, 6, True, (3, 2, 6000, "movement"))["events"], result["events"])
        self.assertEqual(self.submit(3, 7, True, (4, 3, 7000, "movement"), freshness="stale")["events"], result["events"])
        self.state = RoomState(self.settings, now=9)
        self.assertFalse(self.submit(4, 10, None, (5, 2, 6000, "movement"))["events"])
        self.assertFalse(self.state.snapshot(11)["last_seen"])

    def test_count_bytes_expiry(self):
        with patch("hub.events.MAX_EVENTS", 2), patch("hub.events.MAX_IMAGE_BYTES", len(self.jpeg)):
            for i in range(1, 4):
                result = self.submit(i, i, False, (i, i, i*1000, "movement"))
            self.assertEqual([e["has_image"] for e in result["events"]], [True, False])
            key = result["events"][0]["id"]
            self.assertEqual(self.state.event_image(key, 3.1), self.jpeg)
            self.assertIsNone(self.state.event_image(key, 904))
            self.assertEqual(self.state.snapshot(904)["events"], [])

    def test_scene_header_bounds_and_corrupt_extension_does_not_suppress_person(self):
        self.assertEqual(scene_header(None, 3, 300), (False, ()))
        self.assertEqual(scene_header("none", 3, 300), (True, ()))
        for invalid in ("0:1:100:movement", "1:4:100:movement", "1:1:301:movement",
                        "1:1:10:unknown", "1:1:10:movement,1:2:20:dimmed", "x"*1401):
            with self.subTest(value=invalid[:50]):
                self.assertEqual(scene_header(invalid, 3, 300), (None, ()))
        with fixture_node(scene_frame=lambda i, seq, at, frame: (frame, f"1:{seq}:{at}:dimmed")) as (url, token):
            row, image = Camera("node", url, token, None).dashboard_sample(True)
            self.assertEqual(row["health"], "model_unavailable")
            self.assertEqual(row["freshness"], "fresh")
            self.assertTrue(row["scene_supported"])
            self.assertEqual(row["scene_events"][0][3], "dimmed")
            self.assertEqual(image, (FIXTURES / "walk.jpg").read_bytes())
