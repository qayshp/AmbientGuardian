"""Existing-profile dashboard child for hub.supervisor. No enrollment or device setup."""
from contextlib import closing, ExitStack
from dataclasses import dataclass
import hashlib
import json
import os
import sqlite3
import threading
import time

from .dashboard import (Dashboard, DashboardServer, check_token, demo_sources, private_path,
                        room_aliases, room_names, settings_from_document, viewer_token)
from .history import APP_ID, consent_map, unique_fields
from .pairing import dashboard_sources
from .supervisor import (BUSY_PORT, FAILED, HEARTBEAT, HISTORY, PREREQUISITES, STALE, STOPPED, put)

KEY = "dashboard-viewer.key"
SETTINGS = "dashboard-settings.json"
HOST = "host.json"
SOURCES = "sources.json"
DEMO = ("demo-a", "demo-b")


def require(ok):
    if not ok:
        raise ValueError("Restore the matching private host profile.")


def demo(home, port):
    """Only this explicit command can provision a new, disposable profile."""
    require(home.is_absolute() and 1 <= port <= 65535)
    home = private_path(home)
    home.mkdir(mode=0o700, exist_ok=False)
    viewer_token(home / KEY)
    sources = [(name, "http://127.0.0.1:1/v1/frame", "unused") for name in DEMO]
    instance = Dashboard(sources, home / SETTINGS, True, history_path=home / HISTORY)
    instance.state.close()
    put(home / HOST, dict(mode="demo", port=port, morning_reports=True))


@dataclass(repr=False)
class Profile:
    port: int
    reports: bool
    token: str
    sources: list | None
    scope: str


def preflight(home):
    """Read existing inputs without opening a writer, touching nodes or contacting a listener."""
    def file(name):
        path = home / name
        require(path.resolve() == path and path.is_file() and path.stat().st_size > 0 and path.stat().st_nlink == 1)
        if os.name == "posix":
            require(path.stat().st_uid == os.getuid() and not path.stat().st_mode & 0o077)
        return path

    def document(name):
        return json.loads(file(name).read_text("utf-8-sig"), object_pairs_hook=unique_fields)

    spec = document(HOST)
    require(isinstance(spec, dict) and set(spec) == {"mode", "port", "morning_reports"})
    require(type(spec["port"]) is int and 1 <= spec["port"] <= 65535)
    require(type(spec["morning_reports"]) is bool)
    token = check_token(file(KEY).read_text("ascii").strip())
    routes = None
    if spec["mode"] == "paired":
        routes = dashboard_sources(file(SOURCES))
        # This portable child has no way to authenticate a local ADB forward.
        # That transport needs its own identity-checking adapter.
        require(all(url.startswith("https://") and binding.fingerprint for _, url, binding in routes))
        reserved = {home / name for name in (KEY, HOST, SETTINGS, HISTORY, SOURCES, KEY+".passkeys.sqlite3")}
        require(all(binding.path is None or binding.path.resolve() not in reserved for _, _, binding in routes))
        ids = [name for name, _, _ in routes]
    else:
        require(spec["mode"] == "demo" and not (home / SOURCES).exists())
        ids = list(DEMO)
    settings = document(SETTINGS)
    settings_from_document(settings, ids, persistent=True)
    aliases = room_names(settings)
    room_aliases(settings, aliases)
    approved = consent_map(settings["sources"])
    with closing(sqlite3.connect(file(HISTORY).as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
        require(db.execute("PRAGMA application_id").fetchone() == (APP_ID,))
        values = dict(db.execute("SELECT key,value FROM settings WHERE key IN ('cursor','source_roster')"))
        roster = json.loads(values["source_roster"], object_pairs_hook=unique_fields)
        require(isinstance(roster, dict) and all(type(active) is bool for active in roster.values()))
        require({name for name, active in roster.items() if active} == set(ids))
        require(all(name in roster for name, in db.execute("SELECT DISTINCT source_id FROM events")))
        # Never trigger automatic deletion by opening an inconsistent transfer.
        owners = db.execute("SELECT DISTINCT e.source_id FROM images i LEFT JOIN events e ON e.id=i.id")
        require(all(approved.get(name) for name, in owners))
        require(isinstance(values["cursor"], bytes) and len(values["cursor"]) == 32)
        fingerprint = hashlib.sha256(values["cursor"])
    fingerprint.update(token.encode("ascii"))
    fingerprint.update(json.dumps(spec, sort_keys=True).encode())
    if routes:
        fingerprint.update(file(SOURCES).read_bytes())
    return Profile(spec["port"], spec["morning_reports"], token, routes, fingerprint.hexdigest())


def serve(home, scope, enabled, ready):
    try:
        profile = preflight(home)
        require(profile.scope == scope)
    except (OSError, TypeError, ValueError, KeyError, sqlite3.Error):
        return PREREQUISITES
    if not enabled():
        return STOPPED
    with ExitStack() as stack:
        try:
            server = stack.enter_context(DashboardServer(
                profile.port, None, profile.token, passkeys_path=home / (KEY + ".passkeys.sqlite3")))
        except OSError:
            return BUSY_PORT
        is_demo = profile.sources is None
        sources = demo_sources(stack) if is_demo else profile.sources
        if not enabled():
            return STOPPED
        dashboard = Dashboard(sources, home / SETTINGS, is_demo, history_path=home / HISTORY,
                              morning_reports=profile.reports, existing=True)
        stack.callback(dashboard.state.close)
        server.dashboard = dashboard
        server.timeout = .25
        stop = threading.Event()
        poll = threading.Thread(target=dashboard.poll, args=(stop,), daemon=True)
        if not enabled():
            return STOPPED
        poll.start()
        next_beat = 0
        try:
            while enabled():
                if not poll.is_alive():
                    return FAILED
                now = time.monotonic()
                # Readiness describes the event loop and polling, independent
                # of whether individual sources or report storage are healthy.
                if (now >= next_beat and dashboard.last_round is not None
                        and now - dashboard.last_round <= STALE):
                    ready()
                    next_beat = now + HEARTBEAT
                server.handle_request()
        finally:
            stop.set()
            poll.join(5)
    return STOPPED
