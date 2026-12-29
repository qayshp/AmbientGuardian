"""Run camera-free regression checks against the debug lab on a CI emulator."""
import json
import os
import re
import subprocess
import time
import xml.etree.ElementTree as ET


def check_m0_upgrade(adb):
    """Check that both lab APKs can be installed in sequence on the CI emulator."""
    package = "com.qayshp.ambientguardian.m0test"
    pair = "android/m0test/build/test-pair"

    def command(*args):
        return subprocess.run([*adb, *args], check=True, capture_output=True,
                              text=True, timeout=60).stdout

    for version in (1, 2):
        command("install", "-r", f"{pair}/m0test-{version}.apk")
        info = command("shell", "dumpsys", "package", package)
        if not re.search(rf"\bversionCode={version}\b", info):
            raise RuntimeError(f"Expected M0 version {version} after emulator installation")
        if version == 1:
            command("shell", "run-as", package, "touch", "m0-retention-check")
        else:
            command("shell", "run-as", package, "ls", "m0-retention-check")
    print("M0 emulator ADB upgrade preserved private data. Device installer UI remains untested.", flush=True)


def ready_entry(entry, rotation):
    if entry is None or entry.get("enabled") != "true" or entry.get("clickable") != "true":
        return None
    bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", entry.get("bounds", ""))
    if bounds:
        left, top, right, bottom = map(int, bounds.groups())
        if left < right and top < bottom:
            return left, top, right, bottom, rotation
    return None


def check_clock(adb):
    if len(adb) != 3 or adb[:2] != ["adb", "-s"] or not re.fullmatch(r"emulator-\d+", adb[2]):
        raise RuntimeError("Clock process checks require an explicit CI emulator")
    package = "com.qayshp.ambientguardian.clock"

    def command(*args):
        return subprocess.run([*adb, *args], check=True, capture_output=True,
                              text=True, timeout=30).stdout

    def screen_with(view):
        deadline = time.monotonic() + 25
        last_target, seen = None, set()
        while time.monotonic() < deadline:
            path = "/data/local/tmp/guardian-clock-ui.xml"
            result = command("shell", "uiautomator", "dump", path)
            if path in result:
                tree = ET.fromstring(command("exec-out", "cat", path))
                nodes = {node.get("resource-id").split("/")[-1]: node
                         for node in tree.iter("node")
                         if node.get("resource-id", "").startswith(package + ":id/")}
                seen.update(nodes)
                if view != "camera_entry" and view in nodes:
                    return nodes
                # Require two consistent layouts before the single tap. Repeating
                # the tap on a changed screen might hit the Start control.
                target = ready_entry(nodes.get(view), tree.get("rotation")) if view == "camera_entry" else None
                if target and target == last_target:
                    return nodes, target
                last_target = target
            else:
                last_target = None
            time.sleep(0.3)
        raise RuntimeError(f"GuardianClock did not show a ready {view}. Clock view IDs seen {sorted(seen)}")

    command("install", "android/clock/build/outputs/apk/debug/clock-debug.apk")
    command("shell", "am", "start", "-W", "-n", package + "/.ClockActivity")
    clock, (left, top, right, bottom, _) = screen_with("camera_entry")
    for field in ("clock_time", "clock_date", "clock_weekday", "clock_daypart"):
        if not clock[field].get("text", "").strip():
            raise RuntimeError(f"GuardianClock field is blank: {field}")
    current_year = command("shell", "date", "+%Y").strip()
    if current_year not in clock["clock_date"].get("text"):
        raise RuntimeError("Clock date does not contain the emulator's current year")
    command("shell", "input", "tap", str((left + right) // 2), str((top + bottom) // 2))
    screen_with("camera_start")
    command("shell", "input", "keyevent", "BACK")
    screen_with("clock_time")
    permissions = command("shell", "dumpsys", "package", package)
    if "android.permission.CAMERA: granted=false" not in permissions:
        raise RuntimeError("Opening camera controls should leave camera permission ungranted")
    command("shell", "am", "force-stop", package)
    command("install", "android/clock/build/outputs/apk/androidTest/debug/clock-debug-androidTest.apk")
    preview_result = command("shell", "am", "instrument", "-w", "-r",
                             package + ".test/" + package + ".PreviewRotationRunner")
    print(preview_result, flush=True)
    if ("INSTRUMENTATION_RESULT: preview_rotations=0,90,180,270" not in preview_result.splitlines()
            or "INSTRUMENTATION_CODE: -1" not in preview_result.splitlines()):
        raise RuntimeError("Full-frame preview did not pass the synthetic rotation checks")
    processes = set()
    for phase in ("seed", "cancel", "interrupt", "reseed", "stop", "verify"):
        command("shell", "am", "force-stop", package)
        lines = command("shell", "am", "instrument", "-w", "-r", "-e", "recovery", phase,
                        package + ".test/" + package + ".PreviewRotationRunner").splitlines()
        pids = [match[1] for line in lines
                if (match := re.fullmatch(r"INSTRUMENTATION_RESULT: clock_pid=([1-9][0-9]*)", line))]
        if (f"INSTRUMENTATION_RESULT: recovery={phase}" not in lines
                or "INSTRUMENTATION_CODE: -1" not in lines or len(pids) != 1 or pids[0] in processes):
            print(lines, flush=True)
            raise RuntimeError(f"Fresh process recovery check failed in {phase}")
        processes.add(pids[0])
    print("Six distinct emulator processes, camera denied. The cancelled action left both parts. "
          "The interrupted clear left only the preference. A delivered Stop cleared both.", flush=True)
    print("GuardianClock showed the current year, time, weekday and daypart, "
          "and returned from camera controls with camera permission ungranted.", flush=True)


def summary(adb, runner, *options):
    output = subprocess.run(
        [*adb, "shell", "am", "instrument", "-w", "-r", *options,
         "com.qayshp.ambientguardian.lab/." + runner],
        check=True, capture_output=True, text=True, timeout=90,
    ).stdout
    print(output, flush=True)
    prefix = "INSTRUMENTATION_RESULT: summary="
    lines = output.splitlines()
    if "INSTRUMENTATION_CODE: -1" not in lines:
        raise RuntimeError(f"{runner} did not finish successfully")
    summaries = [line[len(prefix):] for line in lines if line.startswith(prefix)]
    if len(summaries) != 1:
        raise RuntimeError(f"{runner} returned {len(summaries)} summaries")
    return json.loads(summaries[0])


def main():
    serial = os.environ.get("ANDROID_SERIAL", "")
    if not re.fullmatch(r"emulator-\d+", serial):
        raise RuntimeError("Expected the CI emulator serial")
    adb = ["adb", "-s", serial]
    check_m0_upgrade(adb)
    check_clock(adb)
    subprocess.run([*adb, "install", "android/app/build/outputs/apk/debug/app-debug.apk"],
                   check=True, timeout=90)
    rows = []
    for fixture, person in (("upright.jpg", True), ("chelsea.jpg", False)):
        report = summary(adb, "LabRunner", "-e", "mode", "local", "-e", "backend", "nanodet",
                         "-e", "fixture", fixture, "-e", "seconds", "3", "-e", "interval_ms", "1000",
                         "-e", "max_age_ms", "20000")
        stats = report["local-fixture"]
        if (stats["processed"] < 1 or stats["visible"] != (stats["processed"] if person else 0)
                or any(stats[k] for k in ("insufficient", "unavailable", "stale", "duplicate"))):
            raise RuntimeError(f"Unexpected Android inference for {fixture}")
        rows.append(f"| {fixture} | {'Person' if person else 'Cat only'} | "
                    f"{stats['visible']} / {stats['processed']} |")
    encoder = summary(adb, "EncoderRunner")
    for key in ("padded_crop_and_nv21_chroma_order", "orientation_and_unmirrored_quadrants"):
        if encoder[key] != "pass":
            raise RuntimeError(f"Synthetic encoder check failed: {key}")
    if encoder["android_memory_image"]["orientation_and_unmirrored_quadrants"] != "pass":
        raise RuntimeError("Android ImageReader chart did not pass the orientation check")

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as output:
            print("### Android NanoDet on bundled photos\n", file=output)
            print("| Photo | Contents | Person detections / processed frames |", file=output)
            print("| --- | --- | --- |", file=output)
            print(*rows, sep="\n", file=output)
            print("\nThe synthetic chart passed the cropped-plane, NV21 chroma, "
                  "JPEG rotation and unmirrored-quadrant checks. "
                  "The Android ImageReader chart also passed all four rotations.", file=output)


if __name__ == "__main__":
    main()
