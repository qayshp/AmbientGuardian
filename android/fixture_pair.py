"""Reproducible public-fixture trials on two explicitly selected Android devices."""
import argparse
from pathlib import Path
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

LAB = "com.qayshp.ambientguardian.lab"


def run(adb, serial, *args, data=None, check=True):
    proc = subprocess.run([adb, "-s", serial, *args], input=data, capture_output=True)
    if check and proc.returncode:
        raise RuntimeError("ADB operation failed: " + args[0])
    return proc.stdout


def claim_lab(adb, serial):
    cmd = "run-as " + LAB + " sh -c 'mkdir -p files && mkdir files/trial.lock'"
    try:
        run(adb, serial, "shell", cmd)
    except RuntimeError as error:
        raise RuntimeError("Lab is busy or inaccessible on the selected device") from error


def release_lab(adb, serial):
    run(adb, serial, "shell", "run-as", LAB, "rmdir", "files/trial.lock", check=False)


def bench_args(mode, seconds, interval, port, fixture, backend, freeze_after):
    return ["shell", "am", "instrument", "-w", "-e", "mode", mode, "-e", "seconds", str(seconds),
            "-e", "interval_ms", str(interval), "-e", "port", str(port),
            "-e", "fixture", fixture, "-e", "backend", backend,
            "-e", "freeze_after_ms", str(freeze_after), LAB + "/.LabRunner"]


def summary(data):
    lines = data.decode("utf-8", "replace").splitlines()
    for line in lines:
        if line.startswith("INSTRUMENTATION_RESULT: error="):
            raise RuntimeError(line.partition("=")[2])
    if "INSTRUMENTATION_CODE: -1" in lines:
        for line in lines:
            if line.startswith("INSTRUMENTATION_RESULT: summary="):
                return json.loads(line.partition("=")[2])
    raise RuntimeError("No successful instrumentation summary")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--adb", default="adb")
    p.add_argument("--node", default=os.environ.get("AG_NODE_SERIAL"))
    p.add_argument("--hub", default=os.environ.get("AG_HUB_SERIAL"))
    p.add_argument("--seconds", type=int, default=20)
    p.add_argument("--interval-ms", type=int, default=2000)
    p.add_argument("--backend", choices=["hog","nanodet"], default="hog")
    p.add_argument("--dual", action="store_true", help="Add a negative local cat fixture on the hub")
    p.add_argument("--freeze-after-ms", type=int, default=0, help="Stop fixture publication, keep endpoint available")
    p.add_argument("--source-interval-ms", type=int, default=500)
    p.add_argument("--relay-info", type=Path, help="Temporary private pairing file for a concurrent computer hub; must not already exist")
    p.add_argument("--restart-source-at", type=int, default=0, help="Seconds into run to stop the fixture process and restart")
    p.add_argument("--downtime", type=int, default=5, help="Seconds to leave fixture publisher offline during restart")
    args = p.parse_args()
    if not args.node or not args.hub or args.node == args.hub: p.error("Supply two distinct serials")
    if not 1 <= args.seconds <= 86380: p.error("seconds must be 1–86380")
    if not 100 <= args.interval_ms <= 60000 or not 100 <= args.source_interval_ms <= 60000:
        p.error("sample intervals must be 100–60000ms")
    if args.freeze_after_ms < 0 or args.downtime < 0: p.error("negative fault interval")
    if args.restart_source_at and not 0 < args.restart_source_at < args.seconds-args.downtime:
        p.error("restart must leave time to observe recovery")
    node, hub, adb = args.node, args.hub, args.adb
    source_port, reverse_port = 18776, 18775
    local_port = None
    mapped = False
    source = None
    receiver = None
    paired = False
    relay_info_written = False
    claimed = []
    try:
        for device in (node, hub):
            claim_lab(adb, device)
            claimed.append(device)
        local_port = run(adb, node, "forward", "--no-rebind", "tcp:0", "tcp:"+str(source_port)).decode().strip()
        if not local_port.isdigit(): raise RuntimeError("ADB did not allocate a relay port")
        run(adb, hub, "reverse", "--no-rebind", "tcp:"+str(reverse_port), "tcp:"+local_port)
        mapped = True
        cmd = bench_args("source", args.seconds+12, args.source_interval_ms, source_port, "walk.jpg", "hog", args.freeze_after_ms)
        source = subprocess.Popen([adb, "-s", node, *cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        url = "http://127.0.0.1:"+local_port+"/v1/frame"
        deadline = time.monotonic()+9
        while time.monotonic()<deadline:
            # A 401 is the expected unauthenticated check, and confirms the service is up.
            try:
                with opener.open(url, timeout=.8): raise RuntimeError("Unauthorized request succeeded")
            except urllib.error.HTTPError as err:
                if err.code == 401: break
            except (OSError, urllib.error.URLError): pass
            time.sleep(.15)
        else: raise RuntimeError("Fixture endpoint did not return 401")
        token = run(adb, node, "exec-out", "run-as", LAB, "cat", "files/node-token").strip()
        if len(token) != 43: raise RuntimeError("Invalid private pairing token")
        run(adb, hub, "shell", "run-as "+LAB+" sh -c 'mkdir -p files && cat > files/remote-token'", data=token)
        paired = True
        if args.relay_info:
            descriptor = os.open(args.relay_info, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            relay_info_written = True
            with os.fdopen(descriptor, "w", encoding="ascii") as stream:
                json.dump({"url":url, "token":token.decode("ascii")}, stream)
        task = bench_args("dual-loopback" if args.dual else "hub", args.seconds,
                        args.interval_ms, reverse_port, "chelsea.jpg", args.backend, 0)
        receiver = subprocess.Popen([adb, "-s", hub, *task], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if args.restart_source_at:
            time.sleep(args.restart_source_at)
            run(adb, node, "shell", "am", "force-stop", LAB)
            source.communicate(timeout=8)
            time.sleep(args.downtime)
            remaining = args.seconds - args.restart_source_at - args.downtime + 10
            second_cmd = bench_args("source", remaining, args.source_interval_ms, source_port, "walk.jpg", "hog", 0)
            source = subprocess.Popen([adb, "-s", node, *second_cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        result, _ = receiver.communicate(timeout=args.seconds+30)
        print(json.dumps({"hub": summary(result)}, sort_keys=True), flush=True)
        data, _ = source.communicate(timeout=25)
        print(json.dumps({"node": summary(data)}, sort_keys=True), flush=True)
    finally:
        if receiver is not None and receiver.poll() is None:
            run(adb, hub, "shell", "am", "force-stop", LAB, check=False)
            receiver.terminate()
            receiver.wait(timeout=10)
        if source is not None and source.poll() is None:
            run(adb, node, "shell", "am", "force-stop", LAB, check=False)
            source.terminate()
            source.wait(timeout=10)
        if relay_info_written:
            args.relay_info.unlink(missing_ok=True)
        if paired:
            run(adb, hub, "shell", "run-as", LAB, "rm", "-f", "files/remote-token", check=False)
        if mapped:
            run(adb, hub, "reverse", "--remove", "tcp:"+str(reverse_port), check=False)
        if local_port and local_port.isdigit():
            run(adb, node, "forward", "--remove", "tcp:"+local_port, check=False)
        for device in claimed:
            release_lab(adb, device)


if __name__ == "__main__":
    main()
