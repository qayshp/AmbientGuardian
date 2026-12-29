"""Bounded three-source replay for #20. No device, live profile or external request."""
import argparse
from collections import Counter
from contextlib import closing, contextmanager, ExitStack
from hashlib import sha256
import hmac
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from math import ceil
from pathlib import Path
import platform
import secrets
import sqlite3
from tempfile import TemporaryDirectory
import threading
import time

import cv2
import numpy as np
import psutil

from hub.dashboard import Dashboard, DashboardServer, INTERVAL, MAX_AGE_MS
from hub.fixture import FIXTURES
from .source_schedule import CADENCE, MAX_AGE, SOURCES, Clock, Slot, summary


def ms():
    return time.perf_counter_ns() // 1_000_000


def wait_until(stop, target):
    # An individual timed wait can return a few milliseconds early on Windows.
    while (remaining := target - ms()) > 0:
        if stop.wait(remaining / 1000):
            return False
    return not stop.is_set()


def percentile(values, percent=95):
    return sorted(values)[ceil(percent * len(values) / 100) - 1] if values else None


def source_clock(source, challenge):
    return Clock(period={"A": 500, "B": 250, "C": 400}[source],
                 restarts=(8000,) if challenge and source == "B" else ())


def publication(source, clock, now, end, challenge):
    """Select by elapsed time even if the hub did not request the intervening frames."""
    frame = clock.frame(now)
    photo = ("walk", "chelsea")[(frame.produced // 10_000 + SOURCES.index(source)) % 2]
    if challenge:
        tick = now // CADENCE
        if source == "A" and tick == 1:
            return clock.frame(0), "walk", 0
        if source == "B" and tick == 2:
            return frame, photo, 3250
        if source == "C":
            if tick == 2:
                # A distinct publication after the 2 s sample. Age it in transit
                # so the stale path is exercised independently of duplicates.
                return clock.frame(now - 1600), photo, 550
            if tick == 5:
                return frame, "dim", 0
            if tick == 7:
                return frame, None, 0
            if tick == end // CADENCE - 1:
                return frame, photo, 2500
    return frame, photo, 0


@contextmanager
def feed(source, images, start, end, challenge, stop):
    clock = source_clock(source, challenge)
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            if self.path != "/v1/frame" or not hmac.compare_digest(
                    self.headers.get("Authorization", ""), "Bearer " + token):
                self.send_error(403)
                return
            now = ms() - start()
            frame, photo, delay = publication(source, clock, now, end, challenge)
            if photo is None:
                self.send_error(503)
                return
            if delay and stop.wait(delay / 1000):
                return
            payload = images[photo]
            try:
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("X-AG-Time-Basis", "fixture-production")
                self.send_header("X-AG-Scene-Events", "none")
                self.send_header("X-AG-Session", f"replay-{source}-{frame.generation}")
                self.send_header("X-AG-Sequence", str(frame.sequence))
                self.send_header("X-AG-Capture-Ms", str(frame.produced))
                self.send_header("X-AG-Age-Ms", str(ms() - start() - frame.produced))
                self.end_headers()
                self.wfile.write(payload)
            except (ConnectionError, TimeoutError):
                pass  # The dashboard times out a stalled request independently.

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        try:
            yield source, f"http://127.0.0.1:{server.server_port}/v1/frame", token
        finally:
            server.shutdown()
            thread.join()


def grade(due, end, finished, row, accepted, deferred, clock):
    """Use the actual age through publication and the independent trial deadline."""
    if finished >= end:
        return Slot(due, "unfinished")
    if deferred:
        return Slot(due, "skipped")
    if row.get("receipt_utc") is None:
        outcome = "no_delivery"
    elif not 0 <= row["capture_elapsed_ms"] <= finished:
        outcome = "bad_time"
    elif row["session"] != f"replay-{row['source_id']}-{clock.frame(finished).generation}":
        outcome = "wrong_generation"
    elif (clock.frame(row["capture_elapsed_ms"]).produced != row["capture_elapsed_ms"]
          or clock.frame(row["capture_elapsed_ms"]).sequence != row["sequence"]):
        outcome = "bad_sequence"
    elif row["error"] == "capture_did_not_advance":
        outcome = "duplicate"
    elif row["freshness"] == "stale" or finished - row["capture_elapsed_ms"] > MAX_AGE:
        outcome = "stale"
    elif accepted is None:
        outcome = "late_round"
    elif accepted and row["health"] == "ok" and type(row["person_visible"]) is bool:
        outcome = "usable"
    else:
        outcome = "unusable"
    return Slot(due, outcome, finished)


def report(slots, end):
    result = summary(slots, 0, end)
    fresh = [s.finished for s in slots if s.outcome == "usable"]
    result.update(windows_with_result=len({t // 10_000 for t in fresh}),
                  windows=end // 10_000, first_usable_ms=min(fresh, default=None),
                  due_to_result_p95_ms=percentile([s.finished - s.due for s in slots if s.outcome == "usable"]))
    return result


def observe(app, start, end, rounds, slots, stats, challenge):
    # Instrument only this temporary instance. Keep the ordinary processing,
    # retry, publication, timeline and archive paths.
    publish = app.state.observe

    def measure(name, row, **kwargs):
        accepted = publish(name, row, **kwargs)
        done = ms() - start
        due = rounds[kwargs["poll_round"]]
        slot = grade(due, end, done, row, accepted, kwargs.get("deferred", False),
                     source_clock(name, challenge))
        slots[name][due] = slot
        if slot.outcome == "skipped":
            stats[name]["retry"] += 1
        elif slot.outcome != "unfinished" and row.get("receipt_utc") is not None:
            stats[name]["jpeg_bytes"] += row["jpeg_bytes"]
            if slot.outcome == "usable":
                stats[name]["max_age_ms"] = max(stats[name]["max_age_ms"], done - row["capture_elapsed_ms"])
                stats[name]["positive"] += int(row["person_visible"])
                if row["session"].endswith("-1") and "rejoined_ms" not in stats[name]:
                    stats[name]["rejoined_ms"] = done
            if accepted and row.get("scene_supported") and slot.outcome in ("usable", "unusable"):
                stats[name]["scene"] += 1
        return accepted

    app.state.observe = measure


def view(server, key, start, end, stop, times, failures):
    # A separate viewer cannot govern the producer clock or sample scheduler.
    for due in range(0, end, 5000):
        if not wait_until(stop, start + due):
            return
        for path in ("/api/state", "/api/events"):
            if stop.is_set() or ms() >= start + end:
                return
            client = HTTPConnection(*server.server_address, timeout=2)
            then = ms()
            try:
                client.request("GET", path, headers={"Authorization": "Bearer " + key})
                response = client.getresponse()
                body = json.loads(response.read())
                if response.status != 200 or path == "/api/state" and body["history"]["status"] != "ok":
                    raise ValueError("Unavailable viewer or archive")
                finished = ms()
                if finished < start + end:
                    times.append(finished - then)
            except (HTTPException, ValueError, KeyError, OSError):
                failures.append(due)
            finally:
                client.close()


def drive(app, server, key, start, end, challenge, stop):
    proc = psutil.Process()
    slots = {name: {} for name in SOURCES}
    stats = {name: Counter(retry=0, busy=0, late_scheduler=0, scene=0, jpeg_bytes=0, positive=0)
             for name in SOURCES}
    rounds, cameras, workers = {}, {}, {}
    times, failures, errors = [], [], []
    observe(app, start, end, rounds, slots, stats, challenge)
    viewer = threading.Thread(target=view, args=(server, key, start, end, stop, times, failures), daemon=True)
    peak = proc.memory_info().rss
    cpu = time.process_time()
    viewer.start()

    def work(source, revision, current):
        try:
            app.sample(source, cameras, revision, current, stop)
        except Exception as error:
            errors.append(error)

    try:
        for due in range(0, end, CADENCE):
            wait_until(stop, start + due)
            peak = max(peak, proc.memory_info().rss)
            if ms() >= start + due + CADENCE:
                for name in SOURCES:
                    stats[name]["late_scheduler"] += 1
                    slots[name][due] = Slot(due, "skipped")
                continue
            available = {k for k in SOURCES if k not in workers or not workers[k].is_alive()}
            current, revisions = app.state.begin_round(available)
            rounds[current] = due
            for source in app.sources:
                name = source[0]
                if name not in revisions or ms() >= start + due + CADENCE:
                    stats[name]["busy" if name not in revisions else "late_scheduler"] += 1
                    slots[name][due] = Slot(due, "skipped")
                    continue
                slots[name][due] = Slot(due, "unfinished")
                worker = threading.Thread(target=work, args=(source, revisions[name], current), daemon=True)
                workers[name] = worker
                worker.start()
        wait_until(stop, start + end)
        duration = ms() - start
        cpu = time.process_time() - cpu
    finally:
        stop.set()
        for thread in [viewer, *workers.values()]:
            thread.join(timeout=5)
            if thread.is_alive():
                raise RuntimeError("Replay worker did not stop cleanly")
    if errors:
        raise errors[0]
    if any(worker.is_alive() for worker in app.image_workers.values()):
        raise RuntimeError("Unexpected secondary image request")
    sources = {k: report(list(slots[k].values()), end) | stats[k] for k in SOURCES}
    for row in sources.values():
        if row["skipped"] != row["busy"] + row["retry"] + row["late_scheduler"]:
            raise RuntimeError("Unexplained schedule loss")
    return dict(window_ms=end, elapsed_ms=duration, challenge=challenge, sources=sources,
                viewer=dict(expected=end // 5000 * 2, completed=len(times), failed=len(failures),
                            p95_ms=percentile(times), max_ms=max(times, default=None)),
                cpu_one_core_pct=round(100_000 * cpu / duration, 2), peak_sampled_rss_mib=round(peak / 2**20, 1))


def run(seconds=30, challenge=False):
    if type(seconds) is not int or not 20 <= seconds <= 1800 or seconds % 10:
        raise ValueError("Choose a whole number of ten-second windows from 20 to 1800 seconds")
    if INTERVAL * 1000 != CADENCE or MAX_AGE_MS != MAX_AGE:
        raise RuntimeError("Review the benchmark against the current dashboard timing")
    end = seconds * 1000
    images = {name: (FIXTURES / (name + ".jpg")).read_bytes() for name in ("walk", "chelsea")}
    if challenge:
        ok, flat = cv2.imencode(".jpg", np.full((720, 1280), 12, np.uint8))
        if not ok:
            raise RuntimeError("Cannot encode low contrast fixture")
        images["dim"] = flat.tobytes()
    stop = threading.Event()
    with TemporaryDirectory(prefix="guardian-load-") as folder, ExitStack() as stack:
        root = Path(folder)
        sources = [stack.enter_context(feed(name, images, lambda: start, end, challenge, stop)) for name in SOURCES]
        settings = root / "settings.json"
        settings.write_text(json.dumps({"sources": [
            dict(id=k, label=k, room="room-" + k, enabled=True, event_images=True) for k in SOURCES]}))
        db = root / "replay.sqlite3"
        app = Dashboard(sources, settings, False, history_path=db)
        stack.callback(app.state.close)
        key = secrets.token_urlsafe(32)
        server = stack.enter_context(DashboardServer(0, app, key))
        thread = threading.Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        stack.callback(thread.join)
        stack.callback(server.shutdown)
        initial = db.stat().st_size
        start = ms() + 100
        result = drive(app, server, key, start, end, challenge, stop)
        stack.close()
        with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as cx:
            if cx.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Temporary archive failed its integrity check")
            count, = cx.execute("SELECT COUNT(*) FROM events").fetchone()
            photos, = cx.execute("SELECT COUNT(*) FROM images").fetchone()
        result.update(events=count, photos=photos, growth_bytes=db.stat().st_size - initial,
                      backend="nanodet", python=platform.python_version(), os=platform.system(),
                      architecture=platform.machine(), opencv=cv2.__version__,
                      images={name: sha256(raw).hexdigest() for name, raw in images.items()})
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--challenge", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.seconds, args.challenge), indent=2, sort_keys=True))
