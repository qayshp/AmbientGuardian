"""Repeatable camera-off GuardianClock immersive walkthrough on a disposable emulator.

Runs clock -> reveal bars -> Quick Settings -> clock -> camera controls -> clock,
requires both status and navigation bar sources for each bar claim, verifies a
reachable Quick Settings tile, and leaves the camera permission ungranted.
Refuses any serial that is not an emulator. It uninstalls the debug clock and
sets the emulator's first-use immersive confirmation setting; use it only on a
disposable emulator.
"""
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = "com.qayshp.ambientguardian.clock"
DEFAULT_APK = "android/clock/build/outputs/apk/debug/clock-debug.apk"


def run(adb, *args, timeout=30):
    return subprocess.run([*adb, *args], check=True, capture_output=True,
                          text=True, timeout=timeout).stdout


def screen_with(adb, view):
    deadline = time.monotonic() + 25
    last_target, seen = None, set()
    while time.monotonic() < deadline:
        path = "/data/local/tmp/guardian-clock-ui.xml"
        result = run(adb, "shell", "uiautomator", "dump", path)
        if path in result:
            tree = ET.fromstring(run(adb, "exec-out", "cat", path))
            nodes = {node.get("resource-id").split("/")[-1]: node
                     for node in tree.iter("node")
                     if node.get("resource-id", "").startswith(PACKAGE + ":id/")}
            seen.update(nodes)
            if view != "camera_entry" and view in nodes:
                return nodes
            target = ready_entry(nodes.get(view), tree.get("rotation")) if view == "camera_entry" else None
            if target and target == last_target:
                return nodes, target
            last_target = target
        else:
            last_target = None
        time.sleep(0.3)
    raise RuntimeError(f"GuardianClock did not show a ready {view}. Clock view IDs seen {sorted(seen)}")


def ready_entry(entry, rotation):
    if entry is None or entry.get("enabled") != "true" or entry.get("clickable") != "true":
        return None
    bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", entry.get("bounds", ""))
    if bounds:
        left, top, right, bottom = map(int, bounds.groups())
        if left < right and top < bottom:
            return left, top, right, bottom, rotation
    return None


BARS = ("statusBars", "navigationBars")


def bar_states(window_dump):
    states = {bar: [] for bar in BARS}
    for line in window_dump.splitlines():
        match = re.match(
            r"\s*InsetsSource\b[^\n]*\btype=(statusBars|navigationBars)\b[^\n]*\bvisible=(true|false)\b",
            line)
        if match:
            states[match[1]].append(match[2] == "true")
    return states


def missing_bars(states):
    return [bar for bar in BARS if not states[bar]]


def bars_match(states, visible):
    if missing_bars(states):
        return False
    if visible:
        return all(any(states[bar]) for bar in BARS)
    return not any(any(states[bar]) for bar in BARS)


def wait_for_bars(adb, visible, timeout):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = run(adb, "shell", "dumpsys", "window")
        states = bar_states(last)
        if bars_match(states, visible):
            return
        time.sleep(0.25)
    states = bar_states(last or "")
    raise RuntimeError(
        f"System bars did not become {'visible' if visible else 'hidden'}: "
        f"missing={missing_bars(states)}, observed={states}")


def focus(adb):
    match = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([^\n}]+)", run(adb, "shell", "dumpsys", "window"))
    return match[1] if match else ""


def wait_focus(adb, fragment, timeout=5):
    deadline = time.monotonic() + timeout
    current = ""
    while time.monotonic() < deadline:
        current = focus(adb)
        if fragment in current:
            return current
        time.sleep(0.2)
    raise RuntimeError(f"Expected focus {fragment}, got {current!r}")


def quick_settings_tile(adb, timeout=5):
    deadline = time.monotonic() + timeout
    problem = "no Quick Settings dump"
    while time.monotonic() < deadline:
        path = "/data/local/tmp/guardian-clock-qs.xml"
        try:
            result = run(adb, "shell", "uiautomator", "dump", path)
            if path in result:
                tree = ET.fromstring(run(adb, "exec-out", "cat", path))
                container = False
                labels, clickable = [], []
                for node in tree.iter("node"):
                    rid = node.get("resource-id", "")
                    if rid in ("com.android.systemui:id/quick_settings_container",
                               "com.android.systemui:id/quick_qs_panel"):
                        container = True
                    if rid == "com.android.systemui:id/tile_label":
                        text = node.get("text", "").strip()
                        if text:
                            labels.append(text)
                    if (node.get("package") == "com.android.systemui"
                            and node.get("clickable") == "true"
                            and node.get("enabled") == "true"):
                        clickable.append((node.get("text", "") + " "
                                          + node.get("content-desc", "")).lower())
                if container:
                    for label in labels:
                        if any(label.lower() in value for value in clickable):
                            return label
                    problem = f"no clickable Quick Settings tile for labels {labels}"
                else:
                    problem = "Quick Settings container was absent"
            else:
                problem = "uiautomator dump did not write the Quick Settings hierarchy"
        except (subprocess.CalledProcessError, ET.ParseError) as error:
            problem = f"Quick Settings hierarchy unavailable: {error}"
        time.sleep(0.3)
    raise RuntimeError(f"Quick Settings control was not reachable: {problem}")


def physical_size(adb):
    match = re.search(r"(\d+)x(\d+)", run(adb, "shell", "wm", "size"))
    if not match:
        raise RuntimeError("Could not read emulator display size")
    return int(match[1]), int(match[2])


def walkthrough(adb, apk=DEFAULT_APK, package=PACKAGE):
    if len(adb) != 3 or adb[:2] != ["adb", "-s"] or not re.fullmatch(r"emulator-\d+", adb[2]):
        raise RuntimeError("Clock walkthrough requires an explicit CI emulator")
    apk_path = Path(apk)
    if not apk_path.is_file():
        raise RuntimeError(f"Missing clock APK: {apk}")
    width, height = physical_size(adb)
    x = width // 2
    # Start clean so a rerun does not keep old permissions or recovery state.
    subprocess.run([*adb, "uninstall", package], capture_output=True, text=True, timeout=30)
    run(adb, "install", str(apk_path))
    # Suppress Android's first-immersive-use education overlay on this disposable emulator.
    run(adb, "shell", "settings", "put", "secure", "immersive_mode_confirmations", "confirmed")
    run(adb, "shell", "am", "force-stop", package)
    run(adb, "shell", "am", "start", "-W", "-n", package + "/.ClockActivity", timeout=60)
    clock, (left, top, right, bottom, _) = screen_with(adb, "camera_entry")
    for field in ("clock_time", "clock_date", "clock_weekday", "clock_daypart"):
        if not clock[field].get("text", "").strip():
            raise RuntimeError(f"GuardianClock field is blank: {field}")
    current_year = run(adb, "shell", "date", "+%Y").strip()
    if current_year not in clock["clock_date"].get("text"):
        raise RuntimeError("Clock date does not contain the emulator's current year")
    wait_for_bars(adb, False, 3)
    print("Emulator clock hides both system bars on launch with the camera off.", flush=True)

    # Edge swipe reveals both transient bars; the system hides them after its timeout.
    run(adb, "shell", "input", "touchscreen", "swipe", str(x), "0", str(x), str(height // 2), "500")
    wait_for_bars(adb, True, 2)
    wait_for_bars(adb, False, 8)
    print("A top-edge swipe revealed both system bars and the system transient timeout hid them again.", flush=True)

    # A second top swipe opens Quick Settings; Back returns to the clock and re-hides bars.
    for _ in range(4):
        run(adb, "shell", "input", "touchscreen", "swipe", str(x), "0", str(x), str(height * 3 // 4), "400")
        try:
            wait_focus(adb, "NotificationShade", 0.6)
            break
        except RuntimeError:
            pass
    else:
        raise RuntimeError("Top-edge swipes did not open Quick Settings")
    tile = quick_settings_tile(adb)
    run(adb, "shell", "input", "keyevent", "BACK")
    wait_focus(adb, "ClockActivity", 5)
    wait_for_bars(adb, False, 5)
    print(f"Quick Settings opened from the clock with a reachable {tile} tile; "
          "Back returned to the clock with bars hidden.", flush=True)

    # Camera controls remain reachable with bars hidden; Back returns to the clock.
    _, entry = screen_with(adb, "camera_entry")
    run(adb, "shell", "input", "tap", str((entry[0] + entry[2]) // 2), str((entry[1] + entry[3]) // 2))
    screen_with(adb, "camera_start")
    wait_for_bars(adb, False, 3)
    run(adb, "shell", "input", "keyevent", "BACK")
    screen_with(adb, "clock_time")
    wait_for_bars(adb, False, 5)
    permissions = run(adb, "shell", "dumpsys", "package", package)
    if "android.permission.CAMERA: granted=false" not in permissions:
        raise RuntimeError("Camera permission must remain ungranted in this camera-off walkthrough")
    print("Camera controls and Back worked with bars hidden; camera permission stayed ungranted.", flush=True)
    run(adb, "shell", "am", "force-stop", package)
    return True


def main():
    if len(sys.argv) not in (2, 3):
        raise SystemExit("Usage: android_clock_walkthrough.py emulator-<n> [clock-debug.apk]")
    serial = sys.argv[1]
    apk = sys.argv[2] if len(sys.argv) == 3 else DEFAULT_APK
    walkthrough(["adb", "-s", serial], apk)
    print("Camera-off immersive emulator walkthrough passed.", flush=True)


if __name__ == "__main__":
    main()
