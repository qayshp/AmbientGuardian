"""Opt-in foreground dashboard supervisor. No task registration or device control."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time

from .leases import lease, writer_path

ROOT = Path(__file__).resolve().parents[1]
HISTORY = "dashboard-history.sqlite3"
HEARTBEAT = 2
STALE = 15
STARTUP = 30
STABLE = 120
RETRY_MAX = 60
PREREQUISITES = 20
BUSY_PORT = 21
FAILED = 22
STOPPED = 23
DUPLICATE = 24
FAILURES = {PREREQUISITES: "prerequisites", BUSY_PORT: "port_busy", FAILED: "worker_error",
            0: "clean_exit", DUPLICATE: "writer_busy", STOPPED: "stopped"}


def put(path, data):
    """Write small operator state atomically. A crash never changes Stop to Enable."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="ascii") as stream:
        tmp = Path(stream.name)
        try:
            json.dump(data, stream, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(.05)
    finally:
        tmp.unlink(missing_ok=True)


def read(path):
    # A concurrent status replacement on Windows can briefly deny a read.
    # Never substitute stale state or infer intent from a persistent denial.
    for attempt in range(5):
        try:
            value = json.loads(path.read_text("ascii"))
            return value if isinstance(value, dict) else {}
        except (FileNotFoundError, ValueError):
            return {}
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(.05)


def backoff(previous, lifetime):
    return 2 if lifetime >= STABLE or not previous else min(2 * previous, RETRY_MAX)


class Supervisor:
    def __init__(self, home):
        if not home.is_absolute() or home.resolve().is_relative_to(ROOT):
            raise ValueError("Use an absolute private directory outside the checkout.")
        self.home = home.resolve()
        if not self.home.is_dir() or (os.name == "posix" and
                (self.home.stat().st_mode & 0o077 or self.home.stat().st_uid != os.getuid())):
            raise ValueError("Use a private directory owned by this user.")
        self.ops = self.home / "supervision"
        self.ops.mkdir(mode=0o700, exist_ok=True)
        if self.ops.resolve() != self.ops:
            raise ValueError("Expected a directory without indirection.")
        self.intent = self.ops / "intent.json"
        self.maintenance = self.ops / "maintenance.json"
        self.writer = writer_path(self.home / HISTORY)
        self.watch_lock = self.ops / "watch.lock"
        self.control = self.ops / "control.lock"
        self.ready = self.ops / "ready.json"
        self.progress = self.ops / "progress.json"

    def held(self, intent=None):
        # The installer can die while replacing files. Even an unreadable
        # marker must block an ordinary launch until recovery is verified.
        try:
            self.maintenance.lstat()
        except FileNotFoundError:
            return "maintenance" in (read(self.intent) if intent is None else intent)
        return True

    def generation(self):
        value = read(self.intent)
        key = value.get("generation")
        if (value.get("enabled") is True and isinstance(key, str)
                and re.fullmatch(r"[a-f0-9]{32}", key) and not self.held(value)):
            return key
        return None

    def change(self, enable):
        with lease(self.control, timeout=3) as own:
            if not own:
                raise RuntimeError("Busy control")
            scope = None
            if enable:
                if self.held():
                    raise RuntimeError("Finish or recover maintenance before enabling")
                if self.generation():
                    return
                with lease(self.writer, timeout=.1) as free:
                    if not free:
                        raise RuntimeError("Wait for the previous writer to exit")
                    from .managed import preflight
                    scope = preflight(self.home, writer_owned=True).scope
            try:
                put(self.intent, dict(enabled=enable, generation=secrets.token_hex(16), scope=scope))
            except OSError:
                if enable:
                    raise
                # Even when the disk is full, removing our own enable marker
                # can still make Stop durable. An absent marker means paused.
                self.intent.unlink(missing_ok=True)

    def status(self):
        # A stale file alone never establishes liveness. Do not display free text
        # or configuration fields from files, even if a previous worker wrote them.
        with lease(self.watch_lock) as free:
            watching = not free
        with lease(self.writer) as free:
            writer = not free
        key = self.generation()
        progress, ready = read(self.progress), read(self.ready)
        if not key or key != progress.get("generation"):
            progress = {}
        now = time.time()
        beat = ready.get("at")
        launched = progress.get("started")
        known_start = type(launched) in (int, float)
        # A killed worker may leave a recent heartbeat. It cannot vouch for
        # a later attempt, or for an independent CLI holding the writer lease.
        valid = (key and key == ready.get("generation") and type(beat) in (float, int)
                 and known_start and launched <= beat and 0 <= now - beat <= STALE)
        reason = progress.get("reason")
        attempt = progress.get("attempt")
        if self.held():
            phase = "maintenance"
            key = None
        elif not key:
            phase = "stopping" if writer else "paused"
        elif writer and not known_start:
            phase = "writer_busy"
        elif writer:
            phase = "running" if valid else ("stalled" if now - launched > STARTUP else "starting")
        elif not watching:
            phase = "waiting_for_supervisor"
        elif reason in FAILURES.values() or reason == "abrupt_exit":
            phase = "retrying"
        else:
            phase = "starting"
        result = dict(enabled=bool(key), watching=watching, writer=writer, state=phase,
                      attempt=attempt if type(attempt) is int else 0)
        if phase == "retrying":
            result["reason"] = reason
        return result

    def launch(self, key):
        # Run exactly this checkout with this interpreter. No shell, no keys in
        # argv and no HTTP probe that might send viewer credentials to a stranger.
        return subprocess.run([sys.executable, "-B", "-E", "-s", "-m", "hub.supervisor",
                               "--home", str(self.home), "worker", key], cwd=ROOT,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, check=False).returncode

    def watch(self):
        with lease(self.watch_lock, timeout=.1) as own:
            if not own:
                return DUPLICATE
            delay = attempt = 0
            while key := self.generation():
                with lease(self.writer) as vacant:
                    pass
                if not vacant:
                    # A supervisor may have exited while its child survived.
                    # Observe the child's lease. Never kill or signal a PID.
                    time.sleep(.5)
                    continue
                attempt += 1
                put(self.progress, dict(generation=key, attempt=attempt, started=time.time(), watch_pid=os.getpid()))
                started = time.monotonic()
                try:
                    code = self.launch(key)
                except OSError:
                    code = FAILED
                if self.generation() != key:
                    return 0
                delay = backoff(delay, time.monotonic() - started)
                put(self.progress, dict(generation=key, attempt=attempt,
                                        reason=FAILURES.get(code, "abrupt_exit")))
                until = time.monotonic() + delay
                while self.generation() == key and time.monotonic() < until:
                    time.sleep(.2)
            return 0

    def worker(self, key):
        if not key or self.generation() != key:
            return STOPPED
        with lease(self.writer, timeout=.1) as own:
            if not own:
                return DUPLICATE
            if self.generation() != key:
                return STOPPED
            self.ready.unlink(missing_ok=True)
            try:
                from .managed import serve
                return serve(self.home, read(self.intent).get("scope"), lambda: self.generation() == key,
                             lambda: put(self.ready, dict(at=time.time(), generation=key, pid=os.getpid())))
            finally:
                self.ready.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("action", choices=("demo", "check", "enable", "stop", "watch", "status", "worker"))
    parser.add_argument("generation", nargs="?", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, help="demo initialization only")
    args = parser.parse_args()
    if bool(args.generation) != (args.action == "worker") or (args.port is not None and args.action != "demo"):
        parser.error("Unexpected command argument.")
    try:
        if args.action == "demo":
            from .managed import demo
            demo(args.home, 8766 if args.port is None else args.port)
        host = Supervisor(args.home)
        if args.action in ("enable", "stop"):
            host.change(args.action == "enable")
        if args.action == "watch":
            return host.watch()
        if args.action == "worker":
            return host.worker(args.generation)
        if args.action == "check":
            from .managed import preflight
            preflight(host.home)
        print(json.dumps(host.status(), sort_keys=True))
    except KeyboardInterrupt:
        return 130
    except Exception:
        print("Dashboard host unavailable. Check private prerequisites, locks and operator instructions.", file=sys.stderr)
        return FAILED
    return 0


if __name__ == "__main__":
    sys.exit(main())
