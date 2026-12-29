"""Optional offline check between two pinned, merged dashboard revisions.

Requires local Git history. Uses only temporary data, no listener or camera.
Run as python -m experiments.archive_roundtrip from the repository root.
"""
from contextlib import closing
from datetime import date, timedelta
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
from zipfile import ZipFile


PILOT = "56902a05368af4af6eae85d0877a4b682f222a0f"
SUPERVISED = "5e9e77b2a2c67d3d324be2e59c21464876834df9"
SHORT_WRITER = "d817c14c78afa4eae133c463daa5a5354dc9e384"


def _export(revision, folder):
    """Only read reviewed local commits. No fetch, checkout or staged package."""
    if revision not in (PILOT, SUPERVISED, SHORT_WRITER):
        raise ValueError("Unknown source")
    data = subprocess.check_output(
        ["git", "--no-replace-objects", "--no-lazy-fetch", "archive", "--format=zip",
         revision, "--", "hub/*.py"], cwd=Path(__file__).resolve().parents[1], timeout=30)
    package = folder / "hub"
    package.mkdir(parents=True)
    (package / "__init__.py").touch()
    with ZipFile(io.BytesIO(data)) as files:
        if files.comment != revision.encode("ascii"):
            raise ValueError("Unexpected source revision")
        for name in files.namelist():
            if name == "hub/":
                continue
            if not re.fullmatch(r"hub/[a-z_]+\.py", name):
                raise ValueError("Unexpected source file")
            with (folder / name).open("xb") as output:
                output.write(files.read(name))


def _image(sequence):
    import cv2
    import numpy as np

    pixels = np.full((32, 48, 3), sequence * 40, dtype=np.uint8)
    ok, data = cv2.imencode(".jpg", pixels)
    assert ok and cv2.imdecode(data, cv2.IMREAD_COLOR).shape == pixels.shape
    return data.tobytes()


def _probe():
    """Each process imports exactly one local export and owns a single writing turn."""
    assert Path.cwd().name in (PILOT, SUPERVISED)
    assert Path.cwd().parent.name.startswith("guardian-compat-")
    sys.path.insert(0, str(Path.cwd()))
    from hub import dashboard
    from hub.history import iso
    from hub.morning import window

    assert Path(dashboard.__file__).resolve() == Path.cwd() / "hub/dashboard.py"
    sequence, morning, supervised = json.load(sys.stdin)
    assert supervised == (Path.cwd().name == SUPERVISED)
    home = Path.cwd().parent / "demo"
    assert home.resolve() == home and home.is_dir()
    db, settings = home / "history.db", home / "settings.json"
    sources = [(name, "http://127.0.0.1:1/v1/frame", "unused") for name in ("demo-a", "demo-b")]
    options = {}
    if supervised:
        from hub.history import supervisor_identity
        from hub.leases import lease, writer_path
        with lease(writer_path(db)) as available:
            assert not available, "The harness must hold the writer lease"
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as prior:
            options["expected_archive"] = supervisor_identity(prior, {s[0]: True for s in sources})
    app = dashboard.Dashboard(sources, settings, True, history_path=db, morning_reports=True, **options)
    try:
        if sequence == 2:
            rows = [dict(id=k, **v) for k, v in app.settings.items()]
            rows[0]["label"] = "New label"
            app.set_settings(dict(sources=rows, version=app.version))
        if sequence >= 2:
            assert app.settings["demo-a"]["label"] == "New label"
        start, end = window(date.fromisoformat(morning))
        event = dict(id=f"{sequence:024x}", type="view_brighter", source_id="demo-a",
                     at=iso(start + 300_000), label=app.settings["demo-a"]["label"], room="Room A")
        assert app.state._timeline.archive.import_event(event, _image(sequence))
        assert len(app.overnight(start, end)["events"]) == 1
        assert app.reports.check(app.overnight, end + 120_000) == "ready"
        saved = app.reports.status()["mornings"]
        assert len(saved) == sequence
        assert all(app.reports.download(day) for day in saved)
    finally:
        app.state.close()


def _snapshot(home):
    db = home / "history.db"
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as cx:
        assert cx.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        events = cx.execute("SELECT e.*,i.jpeg FROM events e LEFT JOIN images i USING(id) "
                            "ORDER BY e.id").fetchall()
        identity = cx.execute("SELECT key,value FROM settings ORDER BY key").fetchall()
    reports = {p.name: sha256(p.read_bytes()).hexdigest()
               for p in (home / "history.db.reports").glob("overnight-*.txt")}
    return events, identity, reports


def run():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    from hub.leases import lease, writer_path

    with tempfile.TemporaryDirectory(prefix="guardian-compat-") as folder:
        root = Path(folder).resolve()
        home = root / "demo"
        home.mkdir(mode=0o700)
        for revision in (PILOT, SUPERVISED):
            _export(revision, root / revision)
        previous, identity, reports = [], None, {}
        first = date.today() - timedelta(days=4)
        for i, revision in enumerate((PILOT, SUPERVISED, PILOT, SUPERVISED), 1):
            morning = (first + timedelta(days=i - 1)).isoformat()
            with lease(writer_path(home / "history.db")) as available:
                assert available
                subprocess.run([sys.executable, "-I", "-B", "-c",
                                "import runpy,sys; runpy.run_path(sys.argv[1])['_probe']()",
                                str(Path(__file__).resolve())], cwd=root / revision,
                               input=json.dumps([i, morning, revision == SUPERVISED]),
                               text=True, check=True, timeout=45)
                current, settings, copies = _snapshot(home)
                assert current[:-1] == previous and len(current) == i
                assert current[-1][0] == f"{i:024x}" and current[-1][-1] == _image(i)
                assert settings and (identity is None or settings == identity)
                assert reports.items() <= copies.items() and len(copies) == i
                assert f"overnight-{morning}.txt" in copies
                previous, identity, reports = current, settings, copies
            print(f"{revision[:7]} / events={i} JPEGs={i} readable reports={i} / integrity ok")


if __name__ == "__main__":
    run()
