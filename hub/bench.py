"""Run or resume a timed single-source soak. Save aggregate metrics only."""
import argparse
from contextlib import nullcontext
import json
import math
from pathlib import Path
import platform
import time

import cv2
import psutil

from .core import Camera
from .fixture import fixture_node
from .guardianhub import detector_for, read_config


def pct(hist, q):
    threshold = math.ceil(sum(hist.values()) * q)
    run = 0
    for value, count in sorted(hist.items(), key=lambda pair: int(pair[0])):
        run += count
        if run >= threshold:
            return int(value) / 10
    return None


def summary(s):
    sec = s["active_seconds"]
    return dict(active_seconds=round(sec, 2), samples=s["samples"], fresh=s["fresh"],
                health=s["health"], error_reasons=s.get("errors"), scheduled_ticks_skipped=s["skipped"],
                fps=round(s["fresh"] / sec, 4) if sec else None,
                cpu_one_core_pct=round(100 * s["cpu_seconds"] / sec, 2) if sec else None,
                peak_sampled_rss_mib=round(s["max_rss"] / (1024**2), 2),
                jpeg_payload_kib_s=round(s["bytes"] / 1024 / sec, 2) if sec else None,
                model_init_ms_by_run=s["init_ms"], segments=s["segments"], workload=s["config"],
                time_bases=s.get("time_bases"), observed_source_restarts=s.get("source_restarts"),
                sequence_numbers_skipped_by_consumer=s.get("sequence_gaps"),
                latency_ms={k: {"p50": pct(h,.5), "p95": pct(h,.95)} for k,h in s["hist"].items()})


def run(path, seconds, interval, fixture_names, backend="hog", source=None):
    init = time.perf_counter()
    detector = detector_for(backend)
    init_ms = round((time.perf_counter() - init)*1000, 2)
    config = dict(interval=interval, fixture_names=fixture_names, opencv=cv2.__version__,
                  machine=platform.machine(), python=platform.python_version(), backend=detector.name)
    if source:
        config["source_alias"] = source[0]
    if path and path.exists():
        s = json.loads(path.read_text(encoding="utf-8"))
        if s["config"] != config:
            raise ValueError("checkpoint settings differ")
    else:
        s = dict(config=config, active_seconds=0., fresh=0, samples=0, skipped=0, bytes=0,
                 cpu_seconds=0., max_rss=0, health={}, hist={}, segments=0, init_ms=[])
    base = s["active_seconds"]
    if base >= seconds:
        print(json.dumps(summary(s), indent=2))
        return
    proc = psutil.Process()
    s["init_ms"].append(init_ms)
    s["segments"] += 1
    print("Started GuardianHub soak. Checkpoint contains aggregate metrics only.", flush=True)
    s.setdefault("source_restarts", 0)
    s.setdefault("sequence_gaps", 0)
    s.setdefault("time_bases", {})
    s.setdefault("errors", {})
    def save():
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".partial")
            tmp.write_text(json.dumps(s), encoding="utf-8")
            tmp.replace(path)
    endpoint = nullcontext(source[1:]) if source else fixture_node(fixture_names)
    alias = source[0] if source else "public-fixture"
    with endpoint as (url, token):
        src = Camera(alias, url, token, detector)
        previous_session = previous_seq = None
        start = time.perf_counter()
        end = start + (seconds-base)
        cpu_start = time.process_time()
        cpu_base = s["cpu_seconds"]
        next_sample = start
        last_save = start
        try:
            while time.perf_counter() < end:
                now = time.perf_counter()
                if now < next_sample:
                    time.sleep(min(next_sample, end) - now)
                    continue
                row = src.sample()
                session, seq, basis = row["session"], row["sequence"], row["time_basis"]
                if session is not None:
                    if previous_session is not None:
                        if previous_session != session:
                            s["source_restarts"] += 1
                        elif seq > previous_seq:
                            s["sequence_gaps"] += seq - previous_seq - 1
                    previous_session, previous_seq = session, seq
                if basis:
                    s["time_bases"][basis] = s["time_bases"].get(basis, 0) + 1
                s["samples"] += 1
                s["health"][row["health"]] = s["health"].get(row["health"],0) + 1
                if row["error"]:
                    s["errors"][row["error"]] = s["errors"].get(row["error"],0) + 1
                if row["freshness"] == "fresh" and row["health"] == "ok":
                    s["fresh"] += 1
                    for k, value in dict(**row["timings_ms"],age_upper=row["age_upper_ms"]).items():
                        bucket = str(round(value * 10))
                        h = s["hist"].setdefault(k,{})
                        h[bucket] = h.get(bucket,0) + 1
                s["bytes"] += row["jpeg_bytes"]
                s["max_rss"] = max(s["max_rss"], proc.memory_info().rss)
                now = time.perf_counter()
                next_sample += interval
                if next_sample <= now:
                    missed = math.floor((now-next_sample)/interval)+1
                    s["skipped"] += missed
                    next_sample += interval * missed
                s["active_seconds"] = base + now - start
                s["cpu_seconds"] = cpu_base + time.process_time() - cpu_start
                if now-last_save >= 10 or s["samples"] == 1:
                    save()
                    last_save = now
        finally:
            s["active_seconds"] = base + time.perf_counter() - start
            s["cpu_seconds"] = cpu_base + time.process_time() - cpu_start
            save()
    print(json.dumps(summary(s),indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seconds",type=float,default=1800)
    p.add_argument("--interval",type=float,default=2)
    p.add_argument("--checkpoint",type=Path)
    p.add_argument("--backend",choices=["hog","nanodet"],default="hog")
    source_args = p.add_mutually_exclusive_group()
    source_args.add_argument("--fixtures",nargs="+",choices=["walk","walk2","upright","camera","astronaut","aldrin","chelsea"])
    source_args.add_argument("--config",type=Path,help="private config containing exactly one authorized source")
    args = p.parse_args()
    if not (0 < args.seconds <= 31*86400 and .05 <= args.interval <= 3600):
        p.error("invalid duration or interval")
    source = None
    if args.config:
        try:
            sources = read_config(args.config)
        except (OSError,ValueError,KeyError,TypeError):
            p.error("could not read private source configuration or token")
        if len(sources) != 1:
            p.error("select exactly one source for each benchmark process")
        source = sources[0]
    fixtures = [] if source else (args.fixtures or ["walk"])
    run(args.checkpoint,args.seconds,args.interval,fixtures,args.backend,source)
