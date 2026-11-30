"""Run GuardianHub diagnostics with bundled fixtures or privately configured nodes."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import threading
import time

from .core import Camera, parse_source
from .activity import Activity
from .detector import HogDetector
from .fixture import fixture_node


def detector_for(backend):
    if backend == "nanodet":
        from .nanodet import NanoDetDetector
        return NanoDetDetector()
    return HogDetector()


def describe(row):
    if row["health"] != "ok":
        return "Unknown", row["health"].replace("_", " ") + " / " + str(row["error"]).replace("_", " ")
    state = "Person detected" if row["person_visible"] else "No person detected"
    return state, "fresh"


def display_row(row):
    state, detail = describe(row)
    age = row["age_upper_ms"]
    score = row["score"]
    return (f'{row["source_id"]:<18} {state:<19} {detail}  '
            f'frame {row["sequence"] if row["sequence"] is not None else "—"}  '
            f'{age_label(row)} {round(age) if age is not None else "—"} ms  '
            f'score {f"{score:.2f}" if score is not None else "—"}')


def age_label(row):
    return {"sensor-realtime":"sensor age", "image-delivery":"since delivery",
            "fixture-production":"fixture age"}.get(row["time_basis"],"reported age")


def interval_for(row, interval, hybrid):
    if hybrid and row["freshness"] == "fresh" and row.get("motion") is True:
        return min(.5, interval)
    return interval


def read_config(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    sources = []
    for entry in data["sources"]:
        alias = entry["id"]
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", alias) or any(s[0] == alias for s in sources):
            raise ValueError("source IDs must be unique short aliases")
        parse_source(entry["url"])
        env_key = entry["token_env"]
        token = os.environ.get(env_key)
        if not token or "\n" in token or "\r" in token:
            raise ValueError("missing/invalid token in configured environment variable")
        sources.append((alias,entry["url"],token))
    if not 1 <= len(sources) <= 16:
        raise ValueError("expected 1–16 configured sources")
    return sources


def ui(latest, lock, stop, workers, interval, timeout, max_age_ms, demo):
    import tkinter as tk
    root = tk.Tk()
    root.title("GuardianHub • source health")
    root.configure(bg="#16262d", padx=24, pady=18)
    root.minsize(700, 230)
    fg = "#edf4f7"
    def label(text, size, color=fg, bold=False):
        w = tk.Label(root, text=text, anchor="w", bg="#16262d", fg=color,
                     font=("Segoe UI", size, "bold" if bold else "normal"), justify="left")
        w.pack(fill="x",pady=2)
        return w
    label("GuardianHub", 22, bold=True)
    label("Public fixture demonstration" if demo else "Local source diagnostics", 12, "#b9d5db")
    rows = {alias: (label(alias,11,"#b9d5db",True),label("Waiting for first result…",15))
            for alias in workers}
    def refresh():
        now = time.monotonic()
        with lock:
            snapshot = latest.copy()
        for alias, (returned, row) in snapshot.items():
            state, detail = describe(row)
            elapsed = max(0., now-returned)
            age = None if row["age_upper_ms"] is None else row["age_upper_ms"] + elapsed*1000
            if not workers[alias].is_alive() and not stop.is_set():
                state, detail = "Unknown","worker offline"
            elif elapsed > interval + timeout + .25 or (age is not None and age > max_age_ms):
                state, detail = "Unknown","stale result"
            elif "activity" in row:
                event = row["activity"]["event"]
                quiet = row["activity"]["visible_low_scene_change_s"]
                if event:
                    detail += " / " + event.replace("_", " ")
                if quiet is not None:
                    detail += f" / low scene change {quiet:g} s"
            age_text = "—" if age is None else str(round(age))
            seq = row["sequence"] if row["sequence"] is not None else "—"
            rows[alias][1].configure(text=f"{state}   ·   {detail}   ·   #{seq}   ·   {age_label(row)} ≤{age_text} ms" if age is not None
                                      else f"{state}   ·   {detail}   ·   #{seq}   ·   age unavailable",
                                      fg=fg if state != "Unknown" else "#ffd29c")
        if stop.is_set():
            root.destroy()
            return
        root.after(200, refresh)
    root.protocol("WM_DELETE_WINDOW", lambda: (stop.set(),root.destroy()))
    root.after(0, refresh)
    root.mainloop()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true", help="two in-memory public fixture sources")
    group.add_argument("--config", type=Path, help="private JSON configuration file")
    p.add_argument("--backend", choices=["hog","nanodet"],default="nanodet")
    p.add_argument("--count",type=int,default=0,help="samples per source, zero runs until stopped")
    p.add_argument("--interval",type=float,default=2)
    p.add_argument("--hybrid",action="store_true",help="poll at up to 2 Hz on fresh source motion; keep periodic checks when quiet")
    p.add_argument("--activity", action="store_true", help="include experimental local detector transitions and quiet-scene duration")
    p.add_argument("--timeout",type=float,default=3)
    p.add_argument("--max-age-ms",type=float,default=5000)
    view = p.add_mutually_exclusive_group()
    view.add_argument("--json",action="store_true",help="emit observation JSON to standard output")
    view.add_argument("--window",action="store_true",help="show an in-memory caregiver diagnostic window")
    args = p.parse_args()
    if not (0 <= args.count and .05 <= args.interval <= 3600 and .05 <= args.timeout <= 60
            and 10 <= args.max_age_ms <= 60000):
        p.error("invalid sampling, timeout, count or freshness limits")
    with ExitStack() as stack:
        if args.demo:
            sources = [
                ("fixture-changing", *stack.enter_context(fixture_node(("upright","upright","chelsea","camera")))),
                ("fixture-frozen", *stack.enter_context(fixture_node(("upright",),mode="frozen"))),
            ]
        else:
            try:
                sources = read_config(args.config)
            except (OSError,ValueError,KeyError,TypeError):
                p.error("could not load private node configuration or its token environment variable")
        stop = threading.Event()
        lock = threading.Lock()
        latest = {}
        workers = {}
        def worker(alias,url,token):
            try:
                detector = detector_for(args.backend)
            except Exception:
                detector = None
            src = Camera(alias,url,token,detector,args.max_age_ms,args.timeout,backend=args.backend)
            activity = Activity(args.interval + args.timeout + .25) if args.activity else None
            tick = time.monotonic()
            count = 0
            while not stop.is_set():
                row = src.sample()
                if activity:
                    row["activity"] = activity.observe(row, time.monotonic())
                with lock:
                    latest[alias] = (time.monotonic(),row)
                    if args.json:
                        print(json.dumps(row, separators=(",",":")),flush=True)
                    elif not args.window:
                        line = display_row(row)
                        if activity and row["activity"]["event"]:
                            line += "  " + row["activity"]["event"]
                        print(line,flush=True)
                count += 1
                if args.count and count >= args.count:
                    return
                interval = interval_for(row,args.interval,args.hybrid)
                tick += interval
                now = time.monotonic()
                if tick <= now:
                    tick += (int((now-tick)/interval)+1) * interval
                stop.wait(max(0,tick-now))
        for alias,url,token in sources:
            w = threading.Thread(target=worker,args=(alias,url,token),daemon=True)
            workers[alias] = w
            w.start()
        try:
            if args.window:
                ui(latest,lock,stop,workers,args.interval,args.timeout,args.max_age_ms,args.demo)
            else:
                while any(w.is_alive() for w in workers.values()):
                    time.sleep(.1)
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            for w in workers.values():
                w.join(timeout=args.timeout+1)


if __name__ == "__main__":
    main()
