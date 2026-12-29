"""Run the timeline browser rehearsal against disposable settings and history."""
from contextlib import closing
import json
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hub.dashboard import Dashboard, DashboardServer
from hub.history import History, iso


def originals(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return (db.execute("SELECT * FROM events ORDER BY id").fetchall(),
                db.execute("SELECT id, jpeg FROM images ORDER BY id").fetchall())


def check(root):
    archive = root / "events.sqlite3"
    settings = root / "settings.json"
    settings.write_text(json.dumps({"sources": [
        dict(id=name, label=label, room=room, enabled=True, event_images=True)
        for name, label, room in (("cam", "Test camera", "Old room"),
                                  ("other", "Other camera", "Elsewhere"))
    ]}), encoding="utf-8")
    still = (ROOT / "tests/fixtures/chelsea.jpg").read_bytes()
    start = int(time.time() * 1000) - 3_600_000
    with History(archive) as history:
        for i in range(203):
            other = i == 77
            event = dict(id=f"{i:024x}", source_id="other" if other else "cam",
                         label="Other camera" if other else "Test camera",
                         room="Elsewhere" if other else ("Keep room" if i % 2 else "Old room"),
                         type="motion_in_view", at=iso(start + i * 1000))
            if not history.import_event(event, still if i == 0 else None):
                raise AssertionError("Fixture import failed")
    before = originals(archive)
    if len(before[0]) != 203 or before[1] != [("0" * 24, still)]:
        raise AssertionError("Expected exactly 203 original events and the public fixture still")

    # Construct the dashboard without starting any source pollers.
    sources = [(name, "http://127.0.0.1:1/v1/frame", "unused") for name in ("cam", "other")]
    dashboard = Dashboard(sources, settings, True, history_path=archive)
    try:
        token = secrets.token_urlsafe(32)
        with DashboardServer(0, dashboard, token) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                subprocess.run(["node", str(Path(__file__).with_suffix(".cjs")),
                                str(server.server_port)], input=token, text=True,
                               check=True, timeout=90)
            finally:
                server.shutdown()
                worker.join()
    finally:
        dashboard.state.close()

    reopened = Dashboard(sources, settings, True, history_path=archive)
    try:
        state = reopened.snapshot()
        if state["room_aliases"] != {"Old room": "Keep room"} or state["rooms"]["Keep room"] != "Study":
            raise AssertionError("Merged room or display label lost on reopen")
        actual = {s["id"]: (s["label"], s["room"]) for s in state["sources"]}
        expected = {"cam": ("Moved camera", "Elsewhere"), "other": ("Other camera", "Elsewhere")}
        if actual != expected:
            raise AssertionError("Camera labels or assignments changed on reopen")
    finally:
        reopened.state.close()
    if originals(archive) != before:
        raise AssertionError("Original events or still bytes changed")
    print("Timeline passed. Settings survived reopen, 203 events and one public still unchanged.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        check(Path(directory).resolve())
