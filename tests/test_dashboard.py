"""The private dashboard shares one metadata snapshot across paired browsers."""
from contextlib import ExitStack
import http.client
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from hub.core import Camera
from hub.dashboard import Dashboard, DashboardServer, demo_sources, main, private_path, viewer_token
from hub.guardianhub import detector_for


def fixture_observation(sequence):
    return {"health": "ok", "freshness": "fresh", "person_visible": True, "session": "test",
            "sequence": sequence, "capture_elapsed_ms": sequence*100,
            "time_basis": "fixture-production", "age_upper_ms": 25}


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.path = self.dir / "private" / "settings.json"
        self.sources = [("left", "http://127.0.0.1:1/v1/frame", "private-node-secret"),
                        ("right", "http://127.0.0.1:2/v1/frame", "another-node-secret")]
        self.dashboard = Dashboard(self.sources, self.path, False)
        self.token = viewer_token(self.dir / "pairing")
        self.server = DashboardServer(0, self.dashboard, self.token)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": .01}, daemon=True)
        self.thread.start()
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def request(self, verb, path, *, token=None, headers=None, data=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        final_headers = dict(headers or {})
        if token is not None:
            final_headers["Authorization"] = "Bearer " + token
        body = None
        if data is not None:
            body = json.dumps(data).encode()
            final_headers.setdefault("Content-Type", "application/json")
        try:
            conn.request(verb, path, body=body, headers=final_headers)
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def document(self):
        return {"sources": [{"id": key, "label": key.capitalize()+" camera", "room": room, "enabled": True}
                            for key, room in (("left", "West room"), ("right", "East room"))]}

    def test_stage_totals_require_explicit_direct_operator_read(self):
        opt_in = {"X-Guardian-Check-Timings": "1"}
        self.assertEqual(self.request("GET", "/api/state", headers=opt_in)[0], 401)
        for headers, expected in (({}, False), ({"X-Guardian-Check-Timings": "0"}, False), (opt_in, True)):
            code, reply, body = self.request("GET", "/api/state", token=self.token, headers=headers)
            self.assertEqual(code, 200)
            self.assertEqual(reply["Cache-Control"], "no-store")
            self.assertEqual("stage_us" in json.loads(body)["source_health"]["left"], expected)
        origin = "http://127.0.0.1:" + str(self.server.server_port)
        browser = {"Origin": origin, "X-Guardian-Browser": "a" * 64}
        code, reply, _ = self.request("POST", "/api/session", headers=browser, token=self.token, data={})
        self.assertEqual(code, 200)
        browser["Cookie"] = reply["Set-Cookie"].split(";")[0]
        code, _, body = self.request("GET", "/api/state", headers={**browser, **opt_in})
        self.assertEqual(code, 200)
        self.assertNotIn("stage_us", json.loads(body)["source_health"]["left"])

    def test_morning_photo_index_requires_an_explicit_gateway_grant(self):
        path = "/api/mornings/2030-05-03/context"
        with patch.object(self.dashboard, "morning_context", return_value={"week": {}}) as context:
            for headers, expected in (({}, False), ({"X-Guardian-Still-Index": "0"}, False),
                                      ({"X-Guardian-Still-Index": "1"}, True)):
                code, reply, _ = self.request("GET", path, token=self.token, headers=headers)
                self.assertEqual(code, 200)
                self.assertEqual(reply["Cache-Control"], "no-store")
                context.assert_called_once_with("2030-05-03", include_stills=expected)
                context.reset_mock()

    def test_pairing_and_origins(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        for verb, path in (("GET", "/api/state"), ("GET", "/api/events?room=West"), ("POST", "/api/settings")):
            for token in (None, "wrong" * 8):
                with self.subTest(verb=verb, token=bool(token)):
                    code, headers, _ = self.request(verb, path, token=token, data=self.document())
                    self.assertEqual(code, 401)
                    self.assertNotIn("Access-Control-Allow-Origin", headers)
            for headers in ({"Host": "private.example"}, {"Origin": "http://foreign.example"},
                            {"Origin": "null"}, {"Host": "localhost:65432", "Origin": "http://localhost:12"}):
                with self.subTest(verb=verb, headers=headers):
                    self.assertEqual(self.request(verb, path, token=self.token, headers=headers,
                                                  data=self.document())[0], 403)
        # A second browser may be using a different local SSH forward port.
        code, headers, data = self.request("GET", "/api/state", token=self.token, headers={
            "Host": "localhost:65432", "Origin": "http://localhost:65432"})
        self.assertEqual(code, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn(self.token.encode(), data)
        for _, url, node_token in self.sources:
            self.assertNotIn(node_token.encode(), data)
            self.assertNotIn(url.encode(), data)
        self.assertEqual(self.request("GET", "/api/state?token="+self.token)[0], 401)

    def test_static_routes_share_no_state_or_filesystem(self):
        code, headers, data = self.request("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertNotIn(self.token.encode(), data)
        for path in ("/app.js", "/snapshot.js", "/briefing.js", "/numbers.js", "/style.css"):
            self.assertEqual(self.request("GET", path)[0], 200)
        for path in ("/v1/frame", "/api/shutdown", "/../../settings.json", "/../.git/config"):
            self.assertEqual(self.request("GET", path, token=self.token)[0], 404)

    def test_event_image_requires_pairing_and_opt_out_releases_it(self):
        from hub.fixture import FIXTURES
        doc = self.document()
        doc["sources"][0]["event_images"] = True
        self.dashboard.set_settings(doc)
        image = (FIXTURES / "upright.jpg").read_bytes()
        number, _ = self.dashboard.state.begin_round({"left"})
        self.dashboard.state.observe("left", dict(fixture_observation(1), age_upper_ms=0),
                                     poll_round=number, jpeg=image)
        event = self.dashboard.snapshot()["events"][0]
        code, headers, body = self.request("GET", "/api/events?room=West+room&type=person_detected", token=self.token)
        self.assertEqual(code, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        page = json.loads(body)
        self.assertEqual(page["events"], [event])
        self.assertIsNone(page["next_cursor"])
        code, _, body = self.request("GET", "/api/events?room=Elsewhere", token=self.token)
        self.assertEqual((code, json.loads(body)["events"]), (200, []))
        for invalid in ("before=not-a-cursor", "room=one&room=two", "other=1", "room=%ff"):
            self.assertEqual(self.request("GET", "/api/events?" + invalid, token=self.token)[0], 400)
        path = f"/api/events/{event['id']}/image"
        self.assertTrue(event["has_image"])
        self.assertEqual(self.request("GET", path)[0], 401)
        self.assertEqual(self.request("GET", path, token=self.token, headers={"Origin": "https://foreign.example"})[0], 403)
        code, headers, body = self.request("GET", path, token=self.token)
        self.assertEqual((code, body), (200, image))
        self.assertEqual(headers["Content-Type"], "image/jpeg")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.dashboard.set_settings(self.document())
        self.assertFalse(self.dashboard.snapshot()["events"][0]["has_image"])
        self.assertEqual(self.request("GET", path, token=self.token)[0], 404)

    def test_direction_requires_current_stills_and_rechecks_before_responding(self):
        from hub.direction import Plan
        from hub.retention import PHOTO_MS
        token = "a"*32
        path = f"/api/mornings/2030-02-03/direction/left/{token}"
        plan = Plan(token, 0, tuple(dict(id=f"{i:024x}", expiresAt=PHOTO_MS+i*2000)
                                    for i in range(4)), 2)
        headers = {"X-Guardian-Still-Index": "1"}
        with patch.object(self.dashboard, "morning_context", return_value=plan) as lookup, \
                patch.object(self.dashboard.state, "event_image", return_value=b"mock") as read, \
                patch("hub.still_review.positions", return_value=[None]*4) as check:
            self.assertEqual(self.request("GET", path)[0], 401)
            self.assertEqual(self.request("GET", path, token=self.token)[0], 403)
            for invalid in (path+"?id=1", path+"/", path[:-1], path.replace("/left/", "/up/")):
                self.assertEqual(self.request("GET", invalid, token=self.token, headers=headers)[0], 404)
            lookup.assert_not_called()
            read.assert_not_called()
            status, reply, body = self.request("GET", path, token=self.token, headers=headers)
            self.assertEqual((status, reply["Cache-Control"]), (200, "no-store"))
            self.assertEqual(json.loads(body)["outcome"], "unclear")
            self.assertEqual(lookup.call_count, 2)
            lookup.assert_called_with("2030-02-03", direction_token=token)
            check.assert_called_once_with([b"mock"]*4)
            self.assertEqual([c.args for c in read.call_args_list], [(p["id"],) for p in plan.photos]*2)
            for changes in ([None], [plan, None]):
                self.server.stills._next = 0
                lookup.side_effect = changes
                code, _, body = self.request("GET", path, token=self.token, headers=headers)
                self.assertEqual(code, 404)
                self.assertNotIn(token.encode(), body)

    def test_review_requires_pairing_and_still_grant_and_reads_twice(self):
        key = "b"*24
        path = f"/api/events/{key}/review"
        headers = {"X-Guardian-Still-Index": "1"}
        with patch.object(self.dashboard.state, "event_image", return_value=b"mock") as read, \
                patch("hub.still_review.isolated", return_value={"status": "low_contrast"}) as check:
            self.assertEqual(self.request("GET", path)[0], 401)
            self.assertEqual(self.request("GET", path, token=self.token)[0], 403)
            for invalid in (path+"?new=1", path+"/", path.replace(key, key[:-1])):
                self.assertEqual(self.request("GET", invalid, token=self.token, headers=headers)[0], 404)
            read.assert_not_called()
            status, reply, body = self.request("GET", path, token=self.token, headers=headers)
            self.assertEqual((status, reply["Cache-Control"]), (200, "no-store"))
            self.assertEqual(json.loads(body), {"status": "low_contrast"})
            check.assert_called_once_with(b"mock")
            self.assertEqual([c.args for c in read.call_args_list], [(key,), (key,)])

    def test_persistence_and_concurrent_editor_revision(self):
        initial = json.loads(self.request("GET", "/api/state", token=self.token)[2])
        doc = self.document()
        doc["version"] = initial["settings_version"]
        code, _, data = self.request("POST", "/api/settings", token=self.token, data=doc)
        self.assertEqual(code, 200)
        state = json.loads(data)
        self.assertNotEqual(state["settings_version"], initial["settings_version"])
        self.assertEqual([s["room"] for s in state["sources"]], ["West room", "East room"])
        self.assertEqual(self.request("POST", "/api/settings", token=self.token, data=doc)[0], 409)
        saved = json.loads(self.path.read_text())
        self.assertEqual(saved["sources"], [dict(s, event_images=False) for s in doc["sources"]])
        self.assertEqual(saved["rooms"], {name: name for name in ("Room A", "Room B", "West room", "East room")})
        for invalid in ({"sources": []}, {"sources": [doc["sources"][0], doc["sources"][0]]},
                        {"sources": doc["sources"], "extra": True}):
            self.assertEqual(self.request("POST", "/api/settings", token=self.token, data=invalid)[0], 400)
            self.assertEqual(json.loads(self.path.read_text()), saved)
        with patch("hub.dashboard.os.replace", side_effect=PermissionError):
            altered = self.document()
            altered["sources"][0]["room"] = "Changed room"
            self.assertEqual(self.request("POST", "/api/settings", token=self.token, data=altered)[0], 500)
        self.assertEqual(self.dashboard.snapshot(), state)
        self.assertEqual(json.loads(self.path.read_text()), saved)
        poll_round, revs = self.dashboard.state.begin_round({"left", "right"})
        # Simulate a capture after the room change even on sub-25 ms test runs.
        positive = dict(fixture_observation(1), age_upper_ms=0)
        self.dashboard.state.observe("left", positive, generation=revs["left"], poll_round=poll_round)
        self.dashboard.state.observe("right", dict(positive, person_visible=False), generation=revs["right"],
                                     poll_round=poll_round)
        before = json.loads(self.request("GET", "/api/state", token=self.token)[2])
        self.assertEqual(before["last_seen"]["room"], "West room")
        self.assertEqual([c["person_usable"] for c in before["sample_checks"].values()], [1, 1])
        restarted = Dashboard(self.sources, self.path, False).snapshot()
        self.assertEqual([c["total"] for c in restarted["sample_checks"].values()], [0, 0])
        self.assertEqual(restarted["settings_version"], state["settings_version"])
        self.assertEqual(restarted["sources"], state["sources"])
        self.assertIsNone(restarted["last_seen"])
        self.assertIsNone(restarted["current"]["room"])

    def test_room_registry_rename_and_device_move_survive_restart(self):
        history = self.path.with_suffix(".sqlite3")
        dashboard = Dashboard(self.sources, self.path, False, history_path=history)
        self.addCleanup(dashboard.state.close)
        self.server.dashboard = dashboard

        def detect(sequence):
            result = dict(fixture_observation(sequence), age_upper_ms=0)
            poll_round, revisions = dashboard.state.begin_round({"left", "right"})
            dashboard.state.observe("left", result, generation=revisions["left"], poll_round=poll_round)
            dashboard.state.observe("right", dict(result, person_visible=False), generation=revisions["right"],
                                    poll_round=poll_round)
            return dashboard.snapshot()["events"][0]

        original = detect(1)
        self.assertEqual(original["room"], "Room A")
        old_version = dashboard.snapshot()["settings_version"]
        sources = [{key: source[key] for key in ("id", "label", "room", "enabled", "event_images")}
                   for source in dashboard.snapshot()["sources"]]
        rename = {"sources": sources, "version": old_version, "rooms": {"Room A": "Workshop", "new-room": "Studio"}}
        code, _, body = self.request("POST", "/api/settings", token=self.token, data=rename)
        self.assertEqual(code, 200)
        renamed = json.loads(body)
        self.assertEqual(renamed["rooms"]["Room A"], "Workshop")
        self.assertEqual(renamed["last_seen"]["room"], "Room A")
        self.assertEqual(renamed["events"], [original])
        self.assertNotEqual(renamed["settings_version"], old_version)
        self.assertEqual(self.request("POST", "/api/settings", token=self.token, data=rename)[0], 409)

        move_sources = [{**sources[0], "room": "new-room"}, sources[1]]
        moved = dashboard.set_settings({"sources": move_sources, "rooms": {}})
        self.assertEqual(moved["rooms"], renamed["rooms"])
        self.assertEqual(moved["last_seen"]["room"], "Room A")
        later = detect(2)
        self.assertEqual(later["room"], "new-room")
        for url, event in (("/api/events?room=Room+A", original), ("/api/events?room=new-room", later)):
            code, _, data = self.request("GET", url, token=self.token)
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(data)["events"], [event])
        invalid = [
            {"sources": sources, "rooms": {"Room B": "Workshop"}},
            {"sources": [{**sources[0], "room": "missing"}, sources[1]], "rooms": {}},
            {"sources": sources, "rooms": []},
        ]
        for document in invalid:
            self.assertEqual(self.request("POST", "/api/settings", token=self.token, data=document)[0], 400)

        restored = Dashboard(self.sources, self.path, False, history_path=history)
        self.addCleanup(restored.state.close)
        self.assertEqual(restored.snapshot()["rooms"], renamed["rooms"])
        self.assertEqual(restored.snapshot()["events"], [later, original])

    def test_room_merge_preserves_events_and_uses_target_for_future_observations(self):
        from hub.fixture import FIXTURES

        history = self.path.with_suffix(".sqlite3")
        dashboard = Dashboard(self.sources, self.path, False, history_path=history)
        self.addCleanup(dashboard.state.close)
        self.server.dashboard = dashboard
        document = self.document()
        document["sources"][0]["event_images"] = True
        document["sources"][1]["event_images"] = False
        dashboard.set_settings(document)
        base_wall = time.time() - 60

        def publish(sequence, person, image=None):
            poll_round, revisions = dashboard.state.begin_round({"left", "right"})
            for source in ("left", "right"):
                observation = dict(fixture_observation(sequence), age_upper_ms=0, person_visible=source == person)
                dashboard.state.observe(source, observation, generation=revisions[source], poll_round=poll_round,
                                        wall=base_wall + sequence, jpeg=image if source == person else None)

        image = (FIXTURES / "upright.jpg").read_bytes()
        publish(1, "right")
        publish(2, "left", image)
        original = dashboard.snapshot()
        old_event = original["events"][0]
        self.assertEqual(old_event["room"], "West room")
        self.assertEqual(original["last_seen"]["room"], "West room")

        merge = {**document, "version": original["settings_version"],
                 "merge_room": {"from": "West room", "into": "East room"}}
        code, _, body = self.request("POST", "/api/settings", token=self.token, data=merge)
        self.assertEqual(code, 200)
        merged = json.loads(body)
        self.assertEqual(merged["room_aliases"], {"West room": "East room"})
        self.assertEqual(merged["events"], original["events"])
        for field in ("room", "at"):
            self.assertEqual(merged["last_seen"][field], original["last_seen"][field])
        self.assertEqual([source["room"] for source in merged["sources"]], ["East room", "East room"])
        self.assertEqual(self.request("POST", "/api/settings", token=self.token, data=merge)[0], 409)

        for source, target in (("West room", "East room"), ("East room", "West room"),
                               ("East room", "East room"), ("East room", "Absent room")):
            invalid = {**document, "merge_room": {"from": source, "into": target}}
            self.assertEqual(self.request("POST", "/api/settings", token=self.token, data=invalid)[0], 400)
        self.assertEqual(json.loads(self.path.read_text())["room_aliases"], merged["room_aliases"])
        self.assertEqual(self.request("GET", f"/api/events/{old_event['id']}/image", token=self.token)[2], image)
        publish(3, "left")
        newest = dashboard.snapshot()["events"][0]
        self.assertNotEqual(newest["id"], old_event["id"])
        self.assertEqual(newest["room"], "East room")
        for room in ("East+room", "West+room"):
            code, _, data = self.request("GET", f"/api/events?room={room}", token=self.token)
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(data)["events"], [newest, *original["events"]])

        further_merge = {**document, "merge_room": {"from": "East room", "into": "Room A"}}
        remapped = dashboard.set_settings(further_merge)
        self.assertEqual(remapped["room_aliases"], {"West room": "Room A", "East room": "Room A"})
        restored = Dashboard(self.sources, self.path, False, history_path=history)
        self.addCleanup(restored.state.close)
        self.assertEqual(restored.snapshot()["room_aliases"], remapped["room_aliases"])
        self.assertEqual(restored.event_page(room="Room A")["events"], [newest, *original["events"]])

    def test_reconfiguration_cannot_publish_an_inflight_old_reading(self):
        entered, release, stop = threading.Event(), threading.Event(), threading.Event()

        class SlowCamera:
            def __init__(self, *args, **kwargs):
                pass

            def dashboard_sample(self, event_images):
                entered.set()
                if not release.wait(3):
                    raise AssertionError("worker never released")
                return fixture_observation(1), None

        with patch("hub.dashboard.detector_for", return_value=object()), patch("hub.dashboard.Camera", SlowCamera):
            poll_round, revs = self.dashboard.state.begin_round({"left"})
            worker = threading.Thread(target=self.dashboard.sample, daemon=True,
                                      args=(self.sources[0], {}, revs["left"], poll_round, stop))
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                doc = self.document()
                doc["sources"][0]["enabled"] = False
                self.assertEqual(self.request("POST", "/api/settings", token=self.token, data=doc)[0], 200)
            finally:
                stop.set()
                release.set()
                worker.join(4)
        self.assertFalse(worker.is_alive())
        state = self.dashboard.snapshot()
        self.assertIsNone(state["current"]["room"])
        self.assertIsNone(state["last_seen"])
        self.assertEqual(state["sources"][0]["status"], "disabled")

    def test_scheduler_continues_when_peer_exceeds_the_round_deadline(self):
        entered, release, stop = threading.Event(), threading.Event(), threading.Event()
        requests = {"left": 0, "right": 0}

        class TestCamera:
            def __init__(self, name, *args, **kwargs):
                self.name = name

            def dashboard_sample(self, event_images):
                requests[self.name] += 1
                if self.name == "right":
                    entered.set()
                    release.wait(3)
                return fixture_observation(requests[self.name]), None

        with patch("hub.dashboard.detector_for", return_value=object()), patch("hub.dashboard.Camera", TestCamera), \
             patch("hub.dashboard.INTERVAL", .10):
            worker = threading.Thread(target=self.dashboard.poll, args=(stop,), daemon=True)
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                deadline = time.monotonic() + 2
                while time.monotonic() < deadline:
                    state = self.dashboard.snapshot()
                    if state["current"]["room"] == "Room A":
                        break
                    stop.wait(.005)
                self.assertEqual(state["current"]["room"], "Room A")
                self.assertEqual(state["last_seen"]["room"], "Room A")
                self.assertIn("deadline", state["sources"][1]["reason"])
                self.assertGreaterEqual(requests["left"], 2)
                self.assertEqual(requests["right"], 1)
            finally:
                stop.set()
                release.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.dashboard.snapshot()["sources"][1]["status"], "unknown")

    def test_credentials_and_file_locations(self):
        self.assertEqual(viewer_token(self.dir / "pairing"), self.token)
        self.assertGreaterEqual(len(self.token), 32)
        if os.name != "nt":
            self.assertEqual((self.dir / "pairing").stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            private_path(Path(__file__).parent / "private-token")

    def test_demo_pairing_is_separate_from_configured_sources(self):
        config = self.dir / "source-config.json"
        config.write_text(json.dumps({"sources": [
            {"id": "fixture", "url": "http://127.0.0.1:9/v1/frame", "token_env": "TEST_SOURCE_TOKEN"}
        ]}))
        profile = self.dir / "profile"
        with patch("hub.dashboard.private_directory", return_value=profile), patch("hub.dashboard.DashboardServer"), \
             patch.object(Dashboard, "poll"), patch("builtins.print"), patch.dict(os.environ, {"TEST_SOURCE_TOKEN": "fixture"}):
            os.environ.pop("AMBIENTGUARDIAN_VIEWER_TOKEN", None)
            for args in (["--demo"], ["--config", str(config)]):
                with patch.object(sys, "argv", ["dashboard", *args]):
                    main()
        keys = list(profile.glob("*-viewer-key"))
        self.assertEqual(len(keys), 2)
        self.assertNotEqual(keys[0].read_text(), keys[1].read_text())
        archives = list(profile.glob("*.history.sqlite3"))
        self.assertEqual(len(archives), 1)
        self.assertFalse(archives[0].name.startswith("demo"))


class DemoTests(unittest.TestCase):
    def test_one_shared_clock_controls_both_camera_endpoints(self):
        now = 0
        with ExitStack() as stack:
            sources = demo_sources(stack, clock=lambda: now)
            detector = detector_for("nanodet")
            cameras = [Camera(name, url, token, detector, max_age_ms=2000)
                       for name, url, token in sources]
            for i, expected in enumerate(((True, False), (True, True), (False, True),
                                          (False, False), (None, None), (True, False))):
                with self.subTest(phase=i):
                    now = i * 8 + 1
                    rows = [camera.sample() for camera in cameras]
                    self.assertEqual(tuple(r["person_visible"] for r in rows), expected)
                    expected_health = "camera_unavailable" if expected[0] is None else "ok"
                    self.assertTrue(all(r["health"] == expected_health for r in rows))
