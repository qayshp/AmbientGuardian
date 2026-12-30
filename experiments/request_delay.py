"""Reproduce the before/after timestamp delay trial from issue #112.

The fixture publisher and hub deliberately share one monotonic clock. The
elapsed-time cross-check would be invalid across separate devices. Run with
python -m experiments.request_delay in a standalone test process.
"""
from contextlib import ExitStack
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time

from experiments.feed_freshness import FreshnessWindow
from hub.dashboard import Dashboard
from hub.fixture import fixture_node


def trial(reverse=False, seconds=60):
    roles = ("normal", "after", "before") if reverse else ("normal", "before", "after")
    fixtures = dict(zip("abc", roles))
    with TemporaryDirectory() as tmp, ExitStack() as stack:
        def make(role):
            def index():
                if role == "before":
                    time.sleep(1.1)
                return 0

            def scene(index, seq, captured, jpeg):
                if role == "after":
                    time.sleep(1.1)
                return jpeg, "none"

            return stack.enter_context(fixture_node(("walk",), index_at=index, scene_frame=scene))

        sources = [(key, *make(role)) for key, role in fixtures.items()]
        root = Path(tmp)
        settings = root / "settings.json"
        settings.write_text(json.dumps({"sources": [
            dict(id=k, label=k, room="room-" + k, enabled=True, event_images=True)
            for k in fixtures]}), encoding="utf-8")
        app = Dashboard(sources, settings, False, history_path=root / "test.sqlite3")
        stack.callback(app.state.close)
        publish = app.state.observe
        brackets = {key: [] for key in fixtures}

        def observe(source, row, **kwargs):
            before = time.monotonic_ns() / 1e6
            result = publish(source, row, **kwargs)
            after = time.monotonic_ns() / 1e6
            if row.get("receipt_utc") is not None:
                stamp = row["capture_elapsed_ms"]
                brackets[source].append((before - stamp, after - stamp, row["jpeg_bytes"]))
            return result

        app.state.observe = observe
        window, stop = FreshnessWindow(), Event()
        thread = Thread(target=app.poll, args=(stop,), daemon=True)
        window.observe(app.snapshot(timings=True))
        start = time.monotonic()
        thread.start()
        try:
            i = 1
            while (target := 0.173 * i) <= seconds - 0.07:
                stop.wait(max(0, start + target - time.monotonic()))
                window.observe(app.snapshot(timings=True))
                i += 1
            stop.wait(max(0, start + seconds - 0.02 - time.monotonic()))
            final = app.snapshot(timings=True)
            window.observe(final)
            if not thread.is_alive() or final["history"]["status"] != "ok":
                raise RuntimeError("Incomplete fixture trial")
        finally:
            stop.set()
            thread.join(5)
        if thread.is_alive():
            raise RuntimeError("Fixture polling did not stop")
        results = {}
        enabled = [row["id"] for row in final["sources"] if row["enabled"]]
        if set(enabled) != set(fixtures):
            raise RuntimeError("Unexpected source roster")
        for key, summary in zip(enabled, window.summary(), strict=True):
            ages = brackets[key]
            if not ages or len(ages) != summary["timed"]:
                raise RuntimeError("Unmatched timing samples. Discard this trial.")
            entry, returned, size = [round(median(v), 1) for v in zip(*ages)]
            results[fixtures[key]] = dict(summary, entry_ms=entry, return_ms=returned,
                                          median_bytes=size, total_bytes=sum(a[2] for a in ages))
        return results


if __name__ == "__main__":
    for reversed_order in (False, True):
        print(json.dumps(trial(reversed_order)), flush=True)
