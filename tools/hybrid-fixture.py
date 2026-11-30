"""Compare elapsed-time hybrid/fixed schedules using the actual host pull/inference path."""
from pathlib import Path
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hub.core import Camera
from hub.fixture import fixture_node
from hub.guardianhub import interval_for
from hub.nanodet import NanoDetDetector


def trial(name, interval, hybrid):
    detector = NanoDetDetector()
    # Exercise an explicit source-reported change window. This fixture has no physical sensor.
    def change(seconds):
        return 1.8 <= seconds < 5.8

    with fixture_node(("upright",), motion_at=change) as (url, token):
        camera = Camera(name, url, token, detector)
        start = due = time.monotonic()
        rows = []
        while due < start + 12:
            time.sleep(max(0, due - time.monotonic()))
            row = camera.sample()
            rows.append(row)
            period = interval_for(row, interval, hybrid)
            due += period
            while due < time.monotonic():
                due += period
    print(f"{name}: {len(rows)} polls, {sum(r['jpeg_bytes'] for r in rows)} JPEG bytes, "
          f"{sum(r['motion'] is True for r in rows)} motion-tagged, "
          f"{sum(r['person_visible'] is True for r in rows)} visible, "
          f"first={rows[0]['person_visible']}, last={rows[-1]['person_visible']}")


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(trial, *config) for config in (
            ("periodic", 2, False), ("hybrid", 2, True), ("fixed-fast", .5, False))]
        for job in jobs:
            job.result()
