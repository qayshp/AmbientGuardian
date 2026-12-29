"""One manual two-second-cadence smoke test. Public images and loopback only."""
from contextlib import ExitStack
import http.client
import json
from pathlib import Path
import secrets
import tempfile
import threading
import time

import cv2
import numpy as np

from experiments.feed_freshness import FreshnessWindow
from hub.dashboard import Dashboard, DashboardServer
from hub.fixture import fixture_node


def check():
    ok, flat = cv2.imencode(".jpg", np.full((720, 1280), 12, np.uint8))
    assert ok
    covered = flat.tobytes()

    def normal(index, sequence, captured, photo):
        return photo, "none"

    def delay(index, sequence, captured, photo):
        if sequence == 6:
            time.sleep(3.25)
        return photo, "none"

    def dim(index, sequence, captured, photo):
        return (covered if sequence % 2 == 0 else photo), "none"

    with tempfile.TemporaryDirectory() as folder, ExitStack() as resources:
        root = Path(folder)
        attempts = 0

        def fault():
            nonlocal attempts
            attempts += 1
            # Two explicit failures, then allow recovery on the existing route.
            return None if attempts in (13, 14) else 0

        sources = [(key, *resources.enter_context(
            fixture_node(("walk", "chelsea"), index_at=fault if key == "b" else None, scene_frame=scene)))
            for key, scene in (("a", normal), ("b", delay), ("c", dim))]
        settings = root / "settings.json"
        settings.write_text(json.dumps({"sources": [
            dict(id=k, label=k, room="scene-"+k, enabled=True, event_images=True)
            for k, *_ in sources]}), encoding="utf-8")
        db = root / "test.sqlite3"
        app = Dashboard(sources, settings, False, history_path=db)
        resources.callback(app.state.close)
        key = secrets.token_urlsafe(32)
        server = resources.enter_context(DashboardServer(0, app, key))
        stop = threading.Event()
        serve = threading.Thread(target=server.serve_forever, args=(.05,), daemon=True)
        poll = threading.Thread(target=app.poll, args=(stop,), daemon=True)
        serve.start()
        resources.callback(serve.join, 3)
        resources.callback(server.shutdown)
        timings = []

        def read(path):
            start = time.monotonic()
            client = http.client.HTTPConnection(*server.server_address, timeout=3.)
            try:
                headers = {"Authorization": "Bearer " + key}
                if path == "/api/state":
                    headers["X-Guardian-Check-Timings"] = "1"
                client.request("GET", path, headers=headers)
                response = client.getresponse()
                assert response.status == 200
                data = response.read()
            finally:
                client.close()
            timings.append(round((time.monotonic()-start)*1000, 2))
            return json.loads(data)

        start = time.monotonic()
        poll.start()
        interrupted = False
        window = FreshnessWindow()
        try:
            while time.monotonic() - start < 89:
                view = read("/api/state")
                assert view["history"]["status"] == "ok"
                window.observe(view)
                interrupted |= view["source_health"]["b"]["gap"]
                timeline = read("/api/events")["events"]
                time.sleep(.5)
            view = read("/api/state")
            window.observe(view)
        finally:
            stop.set()
            poll.join(5)
        assert not poll.is_alive() and interrupted
        totals = view["sample_checks"]
        status = view["source_health"]
        print("seconds", round(time.monotonic()-start, 2), "reads", len(timings),
              "read-p95-ms", sorted(timings)[int(.95*len(timings))], "bytes", db.stat().st_size,
              "events", len(timeline), "images", sum(bool(e["has_image"]) for e in timeline))
        summary = window.summary()
        print("By enabled source, first read as baseline", summary, flush=True)
        for sample in summary:
            measured = sample["stage_mean_ms"]["fixture-production"]
            assert measured["usable"]["count"] == sample["person_usable"]
            assert sum(row["count"] for row in measured.values()) <= sample["slots"]
        assert summary[2]["stage_mean_ms"]["fixture-production"]["low_contrast"]["count"] >= 21
        for name in "abc":
            print(name, totals[name], status[name]["recoveries"], status[name].get("losses"),
                  status[name].get("low_contrast_scene"), flush=True)
            assert not status[name]["gap"] and status[name]["last_reply_s"] < 3
            assert totals[name]["total"] == 45
            if "losses" in status[name]:
                assert sum(status[name]["losses"].values()) + totals[name]["scene_received"] == 45
        assert totals["a"]["scene_received"] == totals["a"]["person_usable"] == 45
        assert totals["c"]["scene_received"] == 45 and totals["c"]["person_usable"] == 23
        assert 0 < totals["b"]["scene_received"] < 45 and status["b"]["recoveries"] >= 1
        assert any(e["has_image"] for e in timeline)
        if "losses" in status["b"]:
            losses = status["b"]["losses"]
            assert losses["camera_unavailable"] == 2 and losses["retry"] >= 1
            assert status["c"]["low_contrast_scene"] == 22


if __name__ == "__main__":
    check()
