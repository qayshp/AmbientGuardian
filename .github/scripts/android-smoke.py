"""Run camera-free regression checks against the debug lab on a CI emulator."""
import json
import os
import re
import subprocess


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
    subprocess.run([*adb, "install", "android/app/build/outputs/apk/debug/app-debug.apk"],
                   check=True, timeout=90)
    for fixture, person in (("upright.jpg", True), ("chelsea.jpg", False)):
        report = summary(adb, "LabRunner", "-e", "mode", "local", "-e", "backend", "nanodet",
                         "-e", "fixture", fixture, "-e", "seconds", "3", "-e", "interval_ms", "1000",
                         "-e", "max_age_ms", "20000")
        stats = report["local-fixture"]
        if (stats["processed"] < 1 or stats["visible"] != (stats["processed"] if person else 0)
                or any(stats[k] for k in ("insufficient", "unavailable", "stale", "duplicate"))):
            raise RuntimeError(f"Unexpected Android inference for {fixture}")
    encoder = summary(adb, "EncoderRunner")
    for key in ("padded_crop_and_nv21_chroma_order", "orientation_and_unmirrored_quadrants"):
        if encoder[key] != "pass":
            raise RuntimeError(f"Synthetic encoder check failed: {key}")


if __name__ == "__main__":
    main()
