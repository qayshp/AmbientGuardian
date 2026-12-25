"""Check the unsigned GuardianClock Home release build and version inputs in CI."""
import os
import re
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
GRADLEW = ROOT / "android" / "gradlew"
RELEASE_APK = ROOT / "android/clock/build/outputs/apk/release/clock-release-unsigned.apk"
DEBUG_APK = ROOT / "android/clock/build/outputs/apk/debug/clock-debug.apk"
BUILD_TOOLS = Path(os.environ["ANDROID_HOME"]) / "build-tools" / "35.0.0"
AAPT2 = BUILD_TOOLS / "aapt2"
APKSIGNER = BUILD_TOOLS / "apksigner"
PLACEHOLDERS = {
    "AG_HOME_KEYSTORE": "/nonexistent/guardianclock-home.p12",
    "AG_HOME_KEY_ALIAS": "placeholder",
    "AG_HOME_STORE_PASSWORD": "placeholder",
    "AG_HOME_KEY_PASSWORD": "placeholder",
    "AG_HOME_CERT_SHA256": "not-a-fingerprint",
}
HOME_PACKAGE = "com.qayshp.ambientguardian.clock.home"
DEBUG_PACKAGE = "com.qayshp.ambientguardian.clock"


def gradle(*args, expect_success=True):
    env = dict(os.environ, **PLACEHOLDERS)
    result = subprocess.run(
        [str(GRADLEW), "-p", "android", *args, "--console=plain"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if expect_success and result.returncode != 0:
        sys.stderr.write(result.stdout[-4000:] + result.stderr[-4000:])
        raise SystemExit(f"Gradle command failed: {' '.join(args)}")
    if not expect_success and result.returncode == 0:
        raise SystemExit(f"Gradle command unexpectedly succeeded: {' '.join(args)}")
    return result


def badging(apk):
    result = subprocess.run(
        [str(AAPT2), "dump", "badging", str(apk)],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def expect_badging(apk, package, label, version_code, version_name, debuggable):
    info = badging(apk)
    patterns = [
        rf"^package: name='{re.escape(package)}' versionCode='{version_code}' "
        rf"versionName='{re.escape(version_name)}'",
        rf"^application-label:'{re.escape(label)}'$",
        r"^minSdkVersion:'28'$",
        r"^targetSdkVersion:'35'$",
    ]
    for pattern in patterns:
        if not re.search(pattern, info, re.M):
            raise SystemExit(f"{apk.name} does not match {pattern}")
    has_flag = bool(re.search(r"^application-debuggable$", info, re.M))
    if has_flag != debuggable:
        raise SystemExit(
            f"{apk.name} debuggable flag is {has_flag}, expected {debuggable}"
        )


def check_unsigned(apk):
    result = subprocess.run(
        [str(APKSIGNER), "verify", "--min-sdk-version", "28", str(apk)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        raise SystemExit(f"{apk.name} must be unsigned")
    with ZipFile(apk) as archive:
        signed = [
            name
            for name in archive.namelist()
            if re.fullmatch(r"META-INF/[^/]+\.(SF|RSA|DSA|EC)", name, re.I)
        ]
    if signed:
        raise SystemExit(f"{apk.name} contains signature files: {', '.join(signed)}")


def main():
    gradle(":clock:testDebugUnitTest", ":clock:assembleRelease", "--rerun-tasks")
    expect_badging(
        RELEASE_APK, HOME_PACKAGE, "GuardianClock Home", "1", "0.1.0", False
    )
    check_unsigned(RELEASE_APK)
    expect_badging(DEBUG_APK, DEBUG_PACKAGE, "GuardianClock", "1", "0.1", True)
    gradle(
        ":clock:assembleRelease",
        "-PhomeVersionCode=7",
        "-PhomeVersionName=1.2.3",
    )
    expect_badging(
        RELEASE_APK, HOME_PACKAGE, "GuardianClock Home", "7", "1.2.3", False
    )
    for prop in ("-PhomeVersionCode=", "-PhomeVersionName="):
        gradle(":clock:assembleRelease", prop, expect_success=False)
    gradle(
        ":clock:assembleRelease",
        "-PhomeVersionCode=",
        "-PhomeVersionName=",
        expect_success=False,
    )
    gradle(":clock:assembleRelease", "-PhomeVersionCode=0", expect_success=False)
    gradle(":clock:assembleRelease", "-PhomeVersionName=1.2", expect_success=False)
    print(
        "GuardianClock Home unsigned release identity, version inputs and "
        "placeholder isolation passed."
    )


if __name__ == "__main__":
    main()
