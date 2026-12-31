"""Run the timeline browser rehearsal against disposable settings and history."""
from contextlib import closing
import json
import os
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


PHOTOS = (0, 22, 45, 65, 101, 104)


def events():
    # Viewer timezone is UTC. IDs 16 and 17 straddle midnight. Include a
    # 20-minute series of sightings two minutes apart, and a three-way tie.
    at = (int(time.time()) // 86400 - 2) * 86400 - 18
    gaps = {69: 300, 77: 0, 78: 0, 87: 301, 121: 121, 179: 301}
    kinds = {23: "person_detected", 98: "view_brighter", 100: "view_darker", 105: "doorway_motion"}
    for i in range(203):
        stationary = 38 <= i <= 48
        at += 120 if stationary else gaps.get(i, 1)
        other = i == 77
        yield dict(id=f"{i:024x}", source_id="other" if other else "cam",
                   label="Other camera" if other else "Test camera",
                   room="Elsewhere" if other else ("Keep room" if i % 2 else "Old room"),
                   type="person_detected" if stationary else kinds.get(i, "motion_in_view"),
                   at=iso(at * 1000))


def originals(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return (db.execute("SELECT * FROM events ORDER BY id").fetchall(),
                db.execute("SELECT id, jpeg FROM images ORDER BY id").fetchall())


def check(root):
    archive = root / "events.sqlite3"
    settings = root / "settings.json"
    config = {"sources": [
        dict(id=name, label=label, room=room, enabled=True, event_images=True)
        for name, label, room in (("cam", "Test camera", "Old room"),
                                  ("other", "Other camera", "Elsewhere"))
    ]}
    # WebKit rehearses only the read-only viewer. Start it in the state
    # produced by the two-tab Chrome editor test, without relaxing cookies.
    if os.environ.get("AG_GALLERY_WEBKIT") == "1":
        config["sources"][0].update(label="Moved camera", room="Elsewhere")
        config.update(rooms={"Old room": "Old room", "Keep room": "Study"},
                      room_aliases={"Old room": "Keep room"})
    settings.write_text(json.dumps(config), encoding="utf-8")
    still = (ROOT / "tests/fixtures/chelsea.jpg").read_bytes()
    with History(archive) as history:
        for i, event in enumerate(events()):
            if not history.import_event(event, still if i in PHOTOS else None):
                raise AssertionError("Fixture import failed")
    before = originals(archive)
    if len(before[0]) != 203 or before[1] != [(f"{i:024x}", still) for i in PHOTOS]:
        raise AssertionError("Expected 203 original events and six copies of the public fixture still")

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
                               check=True, timeout=150)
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
    print("Timeline passed. Settings survived reopen, 203 events and six public stills unchanged.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        check(Path(directory).resolve())
