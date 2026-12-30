"""Compare displayed evidence at two polling intervals using three local fixtures.

Run in its own process. INTERVAL also sets the reader timeout. No devices, saved
images or archive are used. This measures a host and scheduler, not camera FPS.
"""
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
from statistics import mean
import tempfile
import threading
import time
from unittest.mock import patch

from hub import dashboard
from hub.fixture import fixture_node
from hub.rooms import MAX_AGE_S


def compare(interval):
    starts = {name: [] for name in ("a", "b", "c")}

    def delayed(name):
        starts[name].append(time.monotonic())
        time.sleep(0.45)
        return 0

    with ExitStack() as stack:
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        settings = root / "settings.json"
        settings.write_text(json.dumps({"sources": [
            dict(id=name, label=name, room=name, enabled=True, event_images=False)
            for name in starts
        ]}), encoding="utf-8")
        sources = [(name, *stack.enter_context(fixture_node(
            ("upright",), index_at=lambda n=name: delayed(n)))) for name in starts]
        stack.enter_context(patch.object(dashboard, "INTERVAL", interval))
        app = dashboard.Dashboard(sources, settings, False)
        stack.callback(app.state.close)
        stop = threading.Event()
        poller = threading.Thread(target=app.poll, args=(stop,), daemon=True)
        poller.start()
        stack.callback(poller.join, 5)
        stack.callback(stop.set)

        until = time.monotonic() + 15
        while True:
            sources_now = app.snapshot()["sources"]
            if len(sources_now) == 3 and all(row["status"] == "positive" for row in sources_now):
                break
            if not poller.is_alive() or time.monotonic() >= until:
                raise RuntimeError("Three simultaneous public fixture positives required for warmup")
            time.sleep(0.025)

        # Each observation samples the display. Multiple observations may see
        # the same frame. Request times are counted separately after shutdown.
        observations = {name: Counter() for name in starts}
        begin = time.monotonic()
        lag = []
        for index in range(1, 51):
            target = begin + index * 0.2
            time.sleep(max(0, target - time.monotonic()))
            lag.append(time.monotonic() - target)
            for row in app.snapshot()["sources"]:
                observations[row["id"]][row["reason"]] += 1
        elapsed = time.monotonic() - begin
        if not poller.is_alive() or any(counter.total() != 50 for counter in observations.values()):
            raise RuntimeError("Incomplete display sample")
    if poller.is_alive():
        raise RuntimeError("Fixture polling did not stop")

    results = {}
    for name, times in starts.items():
        requests = [t for t in times if begin <= t < begin + 10]
        gaps = [b - a for a, b in zip(requests, requests[1:])]
        results[name] = dict(requests=len(requests), mean_gap_s=round(mean(gaps), 3) if gaps else None,
                             max_gap_s=round(max(gaps), 3) if gaps else None,
                             display_samples=dict(observations[name]))
    return dict(interval_and_timeout_s=interval, display_age_limit_s=MAX_AGE_S,
                observed_s=round(elapsed, 3), max_observer_lag_s=round(max(lag), 3), sources=results)


if __name__ == "__main__":
    for seconds in (2.0, 1.0):
        print(json.dumps(compare(seconds), sort_keys=True), flush=True)
