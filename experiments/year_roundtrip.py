"""Rehearse annual conversion against the actual legacy writer. Disposable data only."""
from datetime import date, timedelta
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from .archive_roundtrip import SHORT_WRITER, _export, _image, _snapshot
from hub.history import iso


def legacy():
    """Run from the isolated legacy export, with no network connections."""
    root = Path.cwd()
    assert root.name == SHORT_WRITER and root.parent.name.startswith("guardian-annual-")
    sys.path.insert(0, str(root))
    from hub import dashboard as old
    assert Path(old.__file__).resolve() == root / "hub/dashboard.py"
    home = root.parent / "demo"
    db = home / "history.db"
    step, future = json.load(sys.stdin)
    try:
        with patch("time.time", return_value=future):
            app = old.Dashboard([("demo-a", "http://127.0.0.1:1/v1/frame", "unused")],
                                home / "settings.json", True, history_path=db, morning_reports=True)
    except ValueError as exc:
        if step == "refuse" and "not an AmbientGuardian event archive" in str(exc):
            return
        raise
    try:
        assert step != "refuse", "Old writer opened annual history"
        if step == "create":
            from hub.morning import window as old_window
            a, b = old_window(date.today() - timedelta(days=1))
            assert app.state._timeline.archive.import_event(dict(
                id="1"*24, type="view_brighter", source_id="demo-a", room="Room A",
                label="Clock", at=iso(a+1000)), _image(1))
            assert app.reports.check(app.overnight, b+120000) == "ready"
        else:
            assert step == "return"
            assert len(app.state.event_page()["events"]) == 2
            assert app.state.event_image("2"*24) == _image(2)
    finally:
        app.state.close()


def run():
    from hub.dashboard import Dashboard
    from hub.morning import window
    from hub.retention import change_policy

    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    with tempfile.TemporaryDirectory(prefix="guardian-annual-") as folder:
        base = Path(folder).resolve()
        home = base / "demo"
        home.mkdir(mode=0o700)
        db, settings = home / "history.db", home / "settings.json"
        _export(SHORT_WRITER, base / SHORT_WRITER)

        def check_old(step, ahead=0):
            # Do not import the new hub into the child process.
            subprocess.run([sys.executable, "-I", "-B", "-c",
                "import sys; sys.path[:0]=sys.argv[1:]; from experiments.year_roundtrip import legacy; legacy()",
                str(base / SHORT_WRITER), str(Path(__file__).resolve().parents[1])],
                cwd=base / SHORT_WRITER, input=json.dumps([step, time.time() + ahead*86400]),
                text=True, check=True, timeout=30)

        check_old("create")
        before, identity, copies = _snapshot(home)
        assert len(copies) == len(before) == 1 and before[0][-1] == _image(1)
        assert change_policy(db, settings, enable=True)
        current = _snapshot(home)
        check_old("refuse", 30)
        assert current == _snapshot(home) and current[0] == before and current[2] == copies
        print("Older writer refused the annual archive even with a 30-day clock advance.")
        app = Dashboard([("demo-a", "http://127.0.0.1:1/v1/frame", "unused")], settings, True,
                        history_path=db, morning_reports=True)
        try:
            assert app.state._timeline.archive.import_event(dict(
                id="2"*24, type="motion_in_view", source_id="demo-a", room="Room A",
                label="Clock", at=iso(int(time.time()*1000)-1000)), _image(2))
            _, end = window(date.today()-timedelta(days=1))
            assert app.reports.check(app.overnight, end+120000) == "ready"
            assert app.reports.download(str(date.today()-timedelta(days=1)))
        finally:
            app.state.close()
        assert change_policy(db, settings, enable=False)
        check_old("return")
        after, restored, saved = _snapshot(home)
        assert after[:-1] == before and restored == identity and saved == copies
        print("Guarded return preserved both events and photos, the original cursor and text.")
        assert change_policy(db, settings, enable=True)
        with patch("time.time", return_value=time.time()+30*86400):
            from hub.history import History
            with History(db) as archive:
                assert len(archive.page()["events"]) == 2
                assert archive.scalar("SELECT count(*) FROM images") == 0
        print("After a simulated month both detailed events remained and both stills had expired.")


if __name__ == "__main__":
    run()
