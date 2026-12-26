"""Optional paired browser smoke test. All data and keys are disposable."""
from datetime import date, timedelta
import hashlib
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from hub.dashboard import Dashboard, DashboardServer
from hub.history import iso
from hub.morning import window


def check():
    with tempfile.TemporaryDirectory() as base:
        root = Path(base)
        sources = [(str(i), "http://127.0.0.1:1/v1/frame", "unused") for i in range(3)]
        dashboard = Dashboard(sources, root / "settings.json", False,
                              history_path=root / "demo.sqlite3", morning_reports=True)
        try:
            yesterday = date.today() - timedelta(days=1)
            start, end = window(yesterday)
            if end - start < 9 * 3_600_000:
                yesterday -= timedelta(days=1)
                start, end = window(yesterday)
            for n in range(126):
                kind = ["person_detected", "motion_in_view", "view_brighter", "view_darker", "doorway_motion"][n % 5]
                dashboard.state._timeline.archive.import_event(dict(
                    at=iso(start + n*240_000), id=f"{n+1:024x}", type=kind, source_id=str(n % 2),
                    room="Room A" if n % 2 == 0 else "Room B", label="Test",
                    direction="left_to_right" if kind == "doorway_motion" else None))
            reports = dashboard.reports
            assert reports.check(dashboard.overnight, end + 60_000) == "ready"
            reports.check(dashboard.overnight, int(time.time()*1000))
            digest = hashlib.sha256(reports.download(str(yesterday))).hexdigest()
            for _ in range(3):
                dashboard.state.begin_round(set())
            cycle, _ = dashboard.state.begin_round({"1"})
            dashboard.state.observe("1", dict(session="trial", sequence=1, capture_elapsed_ms=100,
                                    time_basis="fixture-production", age_upper_ms=90, freshness="fresh",
                                    health="unusable_frame", error="low_contrast", scene_supported=True),
                                    poll_round=cycle)
            token = secrets.token_urlsafe(32)
            with DashboardServer(0, dashboard, token) as server:
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    subprocess.run(["node", str(Path(__file__).with_suffix(".cjs")), str(server.server_port),
                                    str(yesterday), str(yesterday - timedelta(days=1)), digest],
                                   input=token, text=True, timeout=75, check=True)
                finally:
                    server.shutdown()
                    worker.join()
        finally:
            dashboard.state.close()


if __name__ == "__main__":
    check()
