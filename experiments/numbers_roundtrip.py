"""Upgrade a disposable annual dashboard through the current source bundle.

Requires the trusted local Git history. Accepts no archive, model or device paths.
"""
from contextlib import closing
from datetime import date, datetime, time
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

PILOT = "6e410275e279702ac6747cf027cb874fc8221349"
BASE = Path(__file__).resolve().parents[1]
FIRST = date(2031, 4, 1)
PRIOR = {"seed", "rollback"}
INTERRUPTED = 74


def check(phase):
    root = Path.cwd()
    assert root.parent.name.startswith("ag-numbers-") and root.name == ("old" if phase in PRIOR else "new")
    sys.path.insert(0, str(root))
    from hub import dashboard
    from hub.history import History, iso
    from hub.leases import lease, writer_path
    from hub.morning import DAY, window
    from hub.passage import MINUTE, Route
    from hub.retention import change_policy
    assert Path(dashboard.__file__).resolve().parent == root / "hub"

    home = root.parent / "demo"
    db, settings = home / "store.sqlite3", home / "settings.json"
    rows = [dict(room=room, label="Demo " + key, enabled=True, event_images=True, id=key)
            for key, room in zip("abc", ("Office", "Door", "Studio"))]
    sources = [(row["id"], "http://127.0.0.1:1/v1/frame", "unused") for row in rows]
    photo = (root.parent / "new/tests/fixtures/camera.jpg").read_bytes()
    extra = (root.parent / "new/tests/fixtures/chelsea.jpg").read_bytes()
    new_id = "f" * 24
    last = FIRST+DAY*31

    def noon(day):
        return int(datetime.combine(day, time(12)).timestamp())

    def open_hub():
        return dashboard.Dashboard(sources, settings, False, history_path=db, morning_reports=True,
            morning_route=Route("Office", "Door", 1000, "Studio"),
            **({} if phase in PRIOR else {"nightly_history_from": str(FIRST)}))

    def snapshot(a, b):
        report = app.overnight(a, b)
        report["bathroom_review"] = dict(rooms=[dict(label=r["room"], total=16200, person=14000, scene=16200)
                                                for r in rows], gaps=[], other="Studio", outcomes=[])
        return report

    def inventory(*, appended=False):
        store = app.state._timeline.archive
        events = list(store.db.execute("SELECT * FROM events ORDER BY id"))
        shots = list(store.db.execute("SELECT id,jpeg FROM images ORDER BY id"))
        if appended:
            assert shots.pop() == (new_id, extra)
            assert events[-1][0] == new_id
            events.pop()
        assert all(v == photo for _, v in shots)
        reports = {day: sha256(app.reports.download(day)).hexdigest() for day in app.reports.status()["mornings"]}
        assert len(reports) == 32 and len(events) == 190 and len(shots) == 105
        assert {int(k, 16)//10 for k, _ in shots} == set(range(17, 32))
        return sha256(json.dumps([events, [k for k, _ in shots], reports], sort_keys=True).encode()).hexdigest()

    if phase == "seed":
        settings.write_text(json.dumps({"sources": rows}))
        settings.chmod(0o600)
        with patch("time.time", return_value=noon(FIRST)):
            with History(db, decisions={c: True for c in "abc"}):
                pass
            assert change_policy(db, settings, enable=True)
            app = open_hub()
        try:
            for i in range(32):
                day = FIRST+DAY*i
                with patch("time.time", return_value=noon(day)):
                    a, _ = window(day)
                    h = app.state._timeline.archive
                    h.last_prune = -1e9  # Advance the cleanup clock as well as the wall clock.
                    count, spacing = (5, 70) if i < 22 else (8, 45)
                    for j in range(count):
                        at = a+(124+j*spacing)*MINUTE
                        source = rows[j % 3]
                        assert h.import_event(dict(at=iso(at), type="motion_in_view", id=f"{i*10+j:024x}",
                            source_id=source["id"], label=source["label"], room=source["room"], direction=None), photo)
                    assert app.reports.check(snapshot, noon(day)*1000) == "ready"
        finally:
            app.state.close()

    with lease(writer_path(db)) as own, patch("time.time", return_value=noon(last)):
        assert own
        app = open_hub()
        try:
            assert app.reports.check(snapshot, noon(last)*1000) == "ready"
            appended = phase not in ("seed", "partial")
            digest = inventory(appended=appended)
            if phase not in PRIOR:
                assert (root / "hub/web/numbers.js").is_file()
                calls = 0
                while app.collect_numbers():
                    calls += 1
                    assert calls <= 32
                    if phase == "partial" and calls == 5:
                        break
                state = app.movement_history()
                assert not state["delayed"] and inventory(appended=appended) == digest
                if phase == "partial":
                    assert state["count"] == 5
                    # Commit a distinct daytime event outside the saved windows.
                    store = app.state._timeline.archive
                    assert store.import_event(dict(at=iso(noon(last)*1000-60000), type="view_brighter",
                        id=new_id, source_id="b", label="Demo b", room="Door", direction=None), extra)
                    assert inventory(appended=True) == digest
                    print(digest, flush=True)
                    os._exit(INTERRUPTED)  # No normal SQLite, dashboard or lease cleanup.
                else:
                    comparison = state["comparison"]
                    assert state["count"] == 32 and comparison["recent"]["periods"]["median"] == 8
                    assert comparison["reference"]["periods"]["median"] == 5
                    assert comparison["recentN"] == 7 and len(comparison["referenceDates"]) == 14
            print(digest)
        finally:
            app.state.close()


def run():
    from .hub_bundle import build, FILES
    with TemporaryDirectory(prefix="ag-numbers-") as path:
        root = Path(path).resolve()
        (root / "demo").mkdir(mode=0o700)
        git = ["git", "--no-replace-objects", "--no-lazy-fetch"]
        prior = subprocess.check_output(git+["archive", "--format=zip", PILOT, "--", "hub"], cwd=BASE, timeout=30)
        revision = subprocess.check_output(git+["rev-parse", "HEAD"], text=True, cwd=BASE, timeout=15).strip()
        for name, raw in (("old", prior), ("new", build(revision))):
            target = root / name
            target.mkdir()
            with ZipFile(BytesIO(raw)) as data:
                if name == "new":
                    assert FILES.issubset(data.namelist())
                else:
                    assert data.comment == PILOT.encode("ascii")
                for item in data.namelist():
                    if item.endswith("/") or not (item.startswith("hub/") or item in
                                                  {"tests/fixtures/camera.jpg", "tests/fixtures/chelsea.jpg"}):
                        continue
                    dest = target / item
                    assert dest.resolve().is_relative_to(target)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with dest.open("xb") as output:
                        output.write(data.read(item))

        def stage(name):
            folder = root / ("old" if name in PRIOR else "new")
            child = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), name],
                                   cwd=folder, stdout=subprocess.PIPE, text=True, timeout=90)
            assert child.returncode == (INTERRUPTED if name == "partial" else 0)
            return child.stdout.strip()

        def compact(expected):
            database = root / "demo" / "store.sqlite3"
            with closing(sqlite3.connect(database.as_uri()+"?mode=ro", uri=True)) as db:
                assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
                meta, = db.execute("SELECT value FROM settings WHERE key='nightly_numbers_v1'").fetchone()
                rows = db.execute("SELECT * FROM nightly_numbers ORDER BY day").fetchall()
                assert len(rows) == expected
                event = db.execute("SELECT * FROM events WHERE id=?", ("f" * 24,)).fetchone()
                assert event is not None
                return meta, rows, event

        digest = stage("seed")
        assert len(digest) == 64
        for name, count in (("partial", 5), ("resume", 32)):
            assert stage(name) == digest
            before = compact(count)
            assert stage("rollback") == digest
            assert compact(count) == before
        assert stage("reopen") == digest and compact(32) == before
        print("Matched 190 events, 105 current stills and 32 reports. 85 old stills expired.")
        print("Both rollbacks kept the added event, still and nightly records. Fixed and recent medians were 5 and 8.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without Python optimization")
    if len(sys.argv) == 1:
        run()
    elif len(sys.argv) == 2 and sys.argv[1] in PRIOR | {"partial", "resume", "reopen"}:
        with patch("socket.create_connection", side_effect=AssertionError("Offline rehearsal only")):
            check(sys.argv[1])
    else:
        raise ValueError("Run the module without arguments")
