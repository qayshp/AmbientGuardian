"""Short, explicitly attended Fire/Portal GuardianNode trial. Outputs aggregates only."""
import argparse
import collections
import json
import os
import re
import statistics
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hub.core import Camera, pull
from hub.detector import jpeg_dimensions
from hub.nanodet import NanoDetDetector

PACKAGE = "com.qayshp.ambientguardian.node"
CLOCK = "net.salisburys.dayclock/.MainActivity"

def show_optical_still(camera, seconds):
    """Display one fresh JPEG locally for alignment, then discard it before sampling."""
    import tkinter as tk
    import cv2
    import numpy as np

    started = time.monotonic()
    (_, _, _, age_ms, _, _), jpeg = pull(camera.parts, camera.token, camera.timeout)
    jpeg_dimensions(jpeg)
    bgr = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if bgr is None or age_ms + (time.monotonic() - started) * 1000 > camera.max_age_ms:
        raise RuntimeError("A fresh optical check image was unavailable")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    height, width = rgb.shape[:2]
    ppm = f"P6\n{width} {height}\n255\n".encode() + rgb.tobytes()
    window = tk.Tk()
    try:
        window.title("GuardianNode optical check")
        picture = tk.PhotoImage(master=window, data=ppm, format="PPM")
        tk.Label(window, image=picture).pack()
        tk.Label(window, text=f"Single still image • {width} × {height} • closes after {seconds} seconds").pack()
        tk.Button(window, text="Close view and begin sampling", command=window.quit).pack()
        window.protocol("WM_DELETE_WINDOW", window.quit)
        window.after(seconds * 1000, window.quit)
        window.mainloop()
    finally:
        window.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--serial", default=os.environ.get("AG_SERIAL"),
                        help="explicit, independently verified Tailscale ADB endpoint")
    parser.add_argument("--seconds", type=int, default=30, choices=range(10, 61), metavar="10..60")
    parser.add_argument("--attended-camera-approved", action="store_true",
                        help="operator is present, consents to capture and trusted computer inference now")
    parser.add_argument("--optical-still-seconds", type=int, default=0, choices=range(11), metavar="0..10",
                        help="with operator agreement, briefly show one image on this computer to check coverage and orientation")
    parser.add_argument("--keep-source-visible", action="store_true",
                        help="keep GuardianNode's caregiver activity visible during sampling to isolate camera lifecycle problems")
    args = parser.parse_args()
    if not args.serial or not args.attended_camera_approved:
        parser.error("Requires an explicit private serial and current attended camera approval")
    def adb(*command, timeout=12):
        try:
            result = subprocess.run([args.adb, "-s", args.serial, *command],
                                    capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError("Timed out during ADB operation: " + command[0]) from None
        if result.returncode:
            raise RuntimeError("ADB operation failed: " + command[0])
        return result.stdout.decode("utf-8", errors="replace").strip()

    def has_clock():
        return "net.salisburys.dayclock/.MainActivity" in adb(
            "shell", "dumpsys activity activities | grep -m1 mResumedActivity")

    key = uuid.uuid4().hex
    temp_xml = "/data/local/tmp/guardian-ui-" + key + ".xml"
    def views():
        # Only run on the known experiment activity or the permission dialog.
        for attempt in range(3):
            doc = adb("shell", f"uiautomator dump {temp_xml} >/dev/null && cat {temp_xml}; rm -f {temp_xml}")
            try:
                return list(ET.fromstring(doc).iter("node"))
            except ET.ParseError:
                if attempt == 2:
                    raise RuntimeError("The Fire/Portal accessibility tree was unavailable") from None
                time.sleep(.25)

    def tap(view):
        match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", view.get("bounds", ""))
        if not match:
            raise RuntimeError("Could not locate current visible control")
        x0, y0, x1, y1 = map(int, match.groups())
        adb("shell", "input", "tap", str((x0 + x1) // 2), str((y0 + y1) // 2))

    if not has_clock():
        raise RuntimeError("Expected existing Day Clock in foreground. No changes made.")
    if adb("shell", "getprop", "ro.build.version.sdk") not in ("28", "29"):
        raise RuntimeError("This attended controller recognizes the API 28/29 camera permission flow only.")
    if adb("shell", f"pidof {PACKAGE} || true"):
        raise RuntimeError("GuardianNode already running. Do not interrupt another session.")
    # Initialize before opening any camera. Only the local model is used.
    detector = NanoDetDetector()
    state = "/data/local/tmp/guardian-guard-" + key
    permission_marker = state + "-restore-permission"
    # The device restores the original clock even if ADB or the controller dies.
    deadline = args.seconds + args.optical_still_seconds + 50
    restore_permission = (f"if [ -f {permission_marker} ]; then "
                          f"pm revoke {PACKAGE} android.permission.CAMERA >/dev/null 2>&1; fi")
    cleanup = f"am force-stop {PACKAGE}; {restore_permission}; am start -n {CLOCK} >/dev/null"
    adb("shell", "touch", state)
    adb("shell", f"setsid sh -c 'sleep {deadline}; "
        f"if [ -f {state} ]; then {cleanup}; rm -f {state} {permission_marker} {temp_xml}; fi' "
        "</dev/null >/dev/null 2>&1 &")
    adb("shell", f"test -f {state}")
    local_port = None
    health = collections.Counter()
    visible = collections.Counter()
    time_bases = collections.Counter()
    metrics = collections.defaultdict(list)
    diagnostics = None
    source_sequences = []
    allow_ids = {"permission_allow_button", "permission_allow_foreground_only_button"}
    permission_packages = {"com.android.packageinstaller", "com.google.android.packageinstaller",
                           "com.android.permissioncontroller", "com.google.android.permissioncontroller",
                           "com.amazon.packageinstaller"}
    def allow_control(view):
        resource = view.get("resource-id", "")
        if resource.split("/")[-1] in allow_ids:
            return True
        return (view.get("package") == "com.android.permissioncontroller"
                and resource == "com.android.permissioncontroller:id/niu_dialog_button_positive"
                and view.get("class") == "android.widget.Button"
                and view.get("text", "").strip().casefold() == "allow")

    def approve_camera_prompt(controls):
        # GuardianNode requests only CAMERA on the tested API 28/29 devices.
        message = next((n for n in controls if n.get("package") in permission_packages
                        and n.get("text", "").strip().casefold() ==
                        "allow guardiannode to take pictures and record video?"), None)
        if message is None:
            raise RuntimeError("The visible prompt could not be verified as camera access")
        button = next((n for n in controls if n.get("package") == message.get("package")
                       and allow_control(n)), None)
        if button is None:
            raise RuntimeError("Unrecognized permission UI. Camera approval was not entered.")
        adb("shell", "touch", permission_marker)
        tap(button)

    try:
        activity = PACKAGE + "/.SettingsActivity"
        adb("shell", "am", "start", "-W", "-n", activity)
        controls = views()
        # Fire OS may present a pending camera permission request immediately on launch.
        if any(allow_control(n) for n in controls):
            approve_camera_prompt(controls)
            # Closing a restored system prompt may return Fire OS to the clock.
            adb("shell", "am", "start", "-W", "-n", activity)
            controls = views()
        start = next((n for n in controls if n.get("package") == PACKAGE and
                      n.get("text", "").strip().casefold() == "start camera"), None)
        if start is None:
            raise RuntimeError("No visible GuardianNode Start button")
        tap(start)
        time.sleep(.5)
        focus = adb("shell", "dumpsys activity activities | grep -m1 mResumedActivity")
        if re.search(r"packageinstaller|permissioncontroller", focus):
            controls = views()
            approve_camera_prompt(controls)
        time.sleep(.8)
        if args.keep_source_visible:
            focus = adb("shell", "dumpsys activity activities | grep -m1 mResumedActivity")
            if activity not in focus:
                raise RuntimeError("GuardianNode did not remain in the foreground")
        else:
            adb("shell", "am", "start", "-W", "-n", CLOCK)
            if not has_clock():
                raise RuntimeError("Clock restoration after setup failed")
        local_port = adb("forward", "--no-rebind", "tcp:0", "tcp:18774")
        if not local_port.isdigit():
            raise RuntimeError("Expected a dynamically assigned loopback relay")
        token = adb("shell", "run-as", PACKAGE, "cat", "files/node-token")
        if not re.fullmatch(r"[\w-]{43}", token):
            raise RuntimeError("GuardianNode pairing secret unavailable")
        camera = Camera("attended-test", f"http://127.0.0.1:{local_port}/v1/frame", token, detector)
        if args.optical_still_seconds:
            show_optical_still(camera, args.optical_still_seconds)
        end = time.monotonic() + args.seconds
        due = time.monotonic()
        while time.monotonic() < end:
            row = camera.sample()
            health[row["health"]] += 1
            if row["time_basis"] is not None:
                time_bases[row["time_basis"]] += 1
            if row["freshness"] == "fresh" and row["health"] == "ok" and row["person_visible"] is not None:
                visible[str(row["person_visible"]).lower()] += 1
                source_sequences.append(row["sequence"])
            for k, v in row["timings_ms"].items():
                metrics[k].append(v)
            if row["age_upper_ms"] is not None:
                metrics["age_upper_from_" + str(row["time_basis"])].append(row["age_upper_ms"])
            due += 2
            time.sleep(max(0, min(due, end) - time.monotonic()))
        clock_during = has_clock()
        adb("shell", "am", "start", "-W", "-n", activity)
        try:
            status_views = views()
        except (ET.ParseError, RuntimeError):
            status_views = []
        for view in status_views:
            text = view.get("text", "")
            if view.get("package") == PACKAGE and text.startswith(("Active, front camera ", "Camera unavailable")):
                diagnostics = text
                break
    finally:
        # Leave the on-device timer armed if ADB cleanup fails.
        adb("shell", "am", "force-stop", PACKAGE)
        adb("shell", "am", "start", "-W", "-n", CLOCK)
        adb("shell", restore_permission)
        if local_port and local_port.isdigit():
            adb("forward", "--remove", "tcp:" + local_port)
        if not has_clock() or adb("shell", f"pidof {PACKAGE} || true"):
            raise RuntimeError("Clock or shutdown verification failed. Watchdog remains armed.")
        adb("shell", f"rm -f {state} {permission_marker} {temp_xml}")
    print(json.dumps({
        "requested_foreground": "GuardianNode" if args.keep_source_visible else "Day Clock",
        "clock_resumed_during_sampling": clock_during, "clock_restored": True,
        "capture_process_stopped": True, "health_counts": health, "fresh_person_counts": visible,
        "source_time_basis_counts": time_bases,
        "distinct_fresh_sequences": len(set(source_sequences)), "source_summary": diagnostics,
        "timings_ms": {k: {"median": round(statistics.median(v), 2),
                           "p95": round(sorted(v)[(95 * len(v) + 99) // 100 - 1], 2)}
                       for k, v in metrics.items()}
    }, sort_keys=True))


if __name__ == "__main__":
    main()
