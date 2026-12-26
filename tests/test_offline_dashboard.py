"""Cold starts and recovery through the real loopback dashboard and fixture nodes."""
from contextlib import contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from hub.dashboard import Dashboard, DashboardServer, dashboard_sources
from hub.fixture import FIXTURES, fixture_node
from hub.history import History, iso


class FixtureDetector:
    name = "fixture"
    upright = (FIXTURES / "upright.jpg").read_bytes()

    def analyze(self, jpeg):
        return jpeg == self.upright, 1.0, {}


class OfflineDashboardTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = directory / "routes.json"
        self.settings = directory / "settings.json"
        self.archive = directory / "history.sqlite3"
        self.token_file = directory / "c.key"
        self.viewer = "v" * 40
        self.enterContext(patch("hub.dashboard.detector_for", return_value=FixtureDetector()))
        self.enterContext(patch("hub.dashboard.INTERVAL", .2))
        self.enterContext(patch("hub.dashboard.RETRY_BASE", .1))
        self.enterContext(patch.dict(os.environ))
        self.online = threading.Event()
        self.offline = {name: threading.Event() for name in "abc"}
        self.queried = {name: threading.Event() for name in "abc"}
        self.routes, settings = [], []
        self.original = {}
        with History(self.archive) as history:
            for i, name in enumerate("abc"):
                def index(key=name):
                    self.queried[key].set()  # The fixture checked its bearer credential.
                    return 0 if self.online.is_set() and not self.offline[key].is_set() else None

                photo = "upright" if name == "a" else "chelsea"
                url, token = self.enterContext(fixture_node((photo,), index_at=index))
                if name == "c":
                    self.token = token
                    auth = dict(token_file=str(self.token_file), token_sha256=hashlib.sha256(token.encode()).hexdigest())
                else:
                    variable = f"AG_FIXTURE_{name.upper()}"
                    os.environ[variable] = token
                    auth = dict(token_env=variable)
                self.routes.append(dict(id=name, url=url, **auth))
                settings.append(dict(id=name, label=name, room="now-" + name, enabled=True, event_images=True))
                event = dict(id=f"{i+1:024x}", type="view_darker", at=iso(int(time.time()*1000)-60000),
                             source_id=name, room="then-" + name, label=name, direction=None)
                still = ("synthetic-" + name).encode()
                history.import_event(event, still)
                self.original[event["id"]] = dict(event, has_image=True), still
        self.settings.write_text(json.dumps({"sources": settings}), encoding="utf-8")

    @contextmanager
    def running(self):
        self.config.write_text(json.dumps({"sources": self.routes}), encoding="utf-8")
        dashboard = Dashboard(dashboard_sources(self.config), self.settings, False, history_path=self.archive)
        try:
            with DashboardServer(0, dashboard, self.viewer) as server:
                self.address = server.server_address
                stop = threading.Event()
                poll = threading.Thread(target=dashboard.poll, args=(stop,), daemon=True)
                serve = threading.Thread(target=server.serve_forever, args=(.01,), daemon=True)
                serve.start()
                poll.start()
                try:
                    yield
                finally:
                    stop.set()
                    server.shutdown()
                    serve.join(3)
                    poll.join(3)
                    self.assertFalse(poll.is_alive())
        finally:
            dashboard.state.close()

    def get(self, path, paired=True):
        connection = http.client.HTTPConnection(*self.address, timeout=3)
        try:
            headers = {"Authorization": "Bearer " + self.viewer} if paired else {}
            connection.request("GET", path, headers=headers)
            response = connection.getresponse()
            self.assertEqual(response.status, 200 if paired else 401)
            return response.read()
        finally:
            connection.close()

    def verify_history(self):
        self.get("/api/events", paired=False)
        events = {row["id"]: row for row in json.loads(self.get("/api/events"))["events"]}
        for key, (original, still) in self.original.items():
            self.assertEqual(events[key], original)
            path = f"/api/events/{key}/image"
            self.get(path, paired=False)
            self.assertEqual(self.get(path), still)

    def wait_for(self, statuses, room):
        until = time.monotonic() + 6
        while time.monotonic() < until:
            raw = self.get("/api/state")
            self.assertNotIn(self.token.encode(), raw)
            state = json.loads(raw)
            self.assertEqual(state["history"]["status"], "ok")
            rows = state["sources"]
            self.assertEqual([s["id"] for s in rows], list("abc"))
            if ([s["status"] for s in rows] == statuses and state["current"]["room"] == room
                    and all(s["reason"] != "Waiting for first observation" for s in rows)):
                return
            time.sleep(.03)
        self.fail(f"Last observations: {[(s['id'], s['status'], s['reason']) for s in rows]}")

    def test_offline_restart_and_reconnection_keep_authorized_history(self):
        self.online.set()
        with self.running():
            self.wait_for(["positive", "negative", "unknown"], "now-a")
            self.assertFalse(self.queried["c"].is_set())
            self.verify_history()
            self.token_file.write_text(self.token + "\n", encoding="ascii")
            self.token_file.chmod(0o600)
            self.wait_for(["positive", "negative", "negative"], "now-a")
            self.verify_history()
            self.online.clear()
            self.wait_for(["unknown"] * 3, None)
            self.verify_history()
        with self.running():
            self.wait_for(["unknown"] * 3, None)
            self.verify_history()
            self.online.set()
            self.wait_for(["positive", "negative", "negative"], "now-a")
            self.verify_history()

    def test_lost_source_healthy_peers_and_verified_recovery_keep_roster_and_stills(self):
        self.online.set()
        self.token_file.write_text(self.token, encoding="ascii")
        self.token_file.chmod(0o600)
        settings = self.settings.read_bytes()

        def snapshot():
            return json.loads(self.get("/api/state"))

        def wait_until(ready):
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                data = snapshot()
                if ready(data):
                    return data
                time.sleep(.03)
            self.fail("Expected source transition was not observed")

        with self.running():
            self.wait_for(["positive", "negative", "negative"], "now-a")
            self.offline["a"].set()
            self.wait_for(["unknown", "negative", "negative"], None)
            start = snapshot()
            failed = wait_until(lambda s: s["source_health"]["a"]["gap"] and
                                all(s["sample_checks"][peer]["person_usable"] >=
                                    start["sample_checks"][peer]["person_usable"] + 3 for peer in "bc"))
            self.assertIsNone(failed["current"]["room"])
            self.assertEqual(failed["last_seen"]["at"], start["last_seen"]["at"])
            self.assertEqual(failed["sources"][0]["reason"], "Camera unavailable")
            self.assertEqual(failed["source_health"]["a"]["recoveries"], 0)
            self.verify_history()
            self.offline["a"].clear()
            recovered = wait_until(lambda s: s["source_health"]["a"]["recoveries"] >= 1 and
                                   s["current"]["room"] == "now-a")
            self.assertGreaterEqual(recovered["source_health"]["a"]["last_gap_checks"], 3)
            self.assertFalse(recovered["source_health"]["a"]["gap"])
            self.assertGreater(recovered["last_seen"]["at"], failed["last_seen"]["at"])
            self.assertEqual(recovered["settings_version"], start["settings_version"])
            self.assertEqual(self.settings.read_bytes(), settings)
            self.verify_history()

    def test_missing_environment_and_wrong_pin_leave_other_source_working(self):
        self.online.set()
        del os.environ["AG_FIXTURE_B"]
        # This token would succeed at the fixture. Its configured identity differs.
        self.token_file.write_text(self.token, encoding="ascii")
        self.token_file.chmod(0o600)
        self.routes[2]["token_sha256"] = "0" * 64
        with self.running():
            self.wait_for(["positive", "unknown", "unknown"], "now-a")
            self.verify_history()
        self.assertFalse(self.queried["c"].is_set())

    def test_transport_outage_then_401_then_authorized_peer_at_the_same_port(self):
        self.online.set()
        selected = self.routes[1]
        with socket.socket() as held:
            held.bind(("127.0.0.1", 0))  # Reserve a port, initially without a listener.
            port = held.getsockname()[1]
            selected["url"] = f"http://127.0.0.1:{port}/v1/frame"
            with self.running():
                self.wait_for(["positive", "unknown", "unknown"], "now-a")
                self.verify_history()
                held.close()
                with fixture_node(("chelsea",), port=port, token="wrong-peer"):
                    until = time.monotonic() + 6
                    while time.monotonic() < until:
                        row = json.loads(self.get("/api/state"))["sources"][1]
                        self.assertEqual(row["status"], "unknown")
                        if row["reason"] == "Source authorization failed":
                            break
                        time.sleep(.03)
                    else:
                        self.fail("No authorization failure was reported")
                with fixture_node(("chelsea",), port=port, token=os.environ[selected["token_env"]]):
                    self.wait_for(["positive", "negative", "unknown"], "now-a")
                    self.verify_history()
