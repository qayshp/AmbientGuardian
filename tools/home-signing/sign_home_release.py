#!/usr/bin/env python3
"""Validate and sign an approved GuardianClock Home release APK outside Gradle.

The helper reads the dedicated key from AG_HOME_* environment variables and
signs only an unsigned APK that matches the approved digest and identity.
Passwords are passed to tools by environment variable name, never by value on
the command line. Standard tool reports and errors can include the keystore
path, key alias and public certificate fingerprints; they do not include
passwords.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

VARIABLES = (
    "AG_HOME_KEYSTORE",
    "AG_HOME_KEY_ALIAS",
    "AG_HOME_STORE_PASSWORD",
    "AG_HOME_KEY_PASSWORD",
    "AG_HOME_CERT_SHA256",
)
EXPECTED_PACKAGE = "com.qayshp.ambientguardian.clock.home"
EXPECTED_MIN_SDK = 28
EXPECTED_TARGET_SDK = 35
EXPECTED_PERMISSIONS = frozenset(
    {
        "android.permission.CAMERA",
        "android.permission.FOREGROUND_SERVICE",
        "android.permission.FOREGROUND_SERVICE_CAMERA",
        "android.permission.INTERNET",
        "android.permission.POST_NOTIFICATIONS",
        "android.permission.RECEIVE_BOOT_COMPLETED",
        "com.facebook.portal.permission.SMART_CAMERA_CONTROL",
        "com.facebook.portal.permission.SMART_CAMERA_METADATA",
    }
)
BUILD_TOOLS_VERSION = "35.0.0"
REPO_ROOT = Path(__file__).resolve().parents[2]
KEY_CHECK_SOURCE = Path(__file__).resolve().with_name("HomeKeyCheck.java")


class SigningError(Exception):
    """A failed precondition or signing check that must stop the step."""


def normalize_sha256(value: str, label: str) -> str:
    cleaned = re.sub(r"(?i)^sha-?256:\s*", "", value.strip())
    cleaned = re.sub(r"[\s:]", "", cleaned).lower()
    if not re.fullmatch(r"[0-9a-f]{64}", cleaned):
        raise SigningError(f"{label} must be 64 hex characters (a SHA-256 value).")
    return cleaned


def missing_credentials(environ) -> list[str]:
    return [name for name in VARIABLES if not environ.get(name)]


def parse_version_code(value: str) -> int:
    if not re.fullmatch(r"[0-9]+", value or ""):
        raise SigningError(
            "--expected-version-code must be an integer between 1 and 2100000000, "
            f"got '{value or ''}'"
        )
    code = int(value)
    if code < 1 or code > 2100000000:
        raise SigningError(
            f"--expected-version-code must be between 1 and 2100000000, got '{value}'"
        )
    return code


def check_version_name(value: str) -> str:
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value or ""):
        raise SigningError(
            "--expected-version-name must have three numeric parts such as 1.2.3, "
            f"got '{value or ''}'"
        )
    return value


def parse_badging(text: str) -> dict:
    package_match = re.search(
        r"^package: name='([^']+)' versionCode='([^']*)' versionName='([^']*)'",
        text,
        re.M,
    )
    if not package_match:
        raise SigningError("Could not read the package and version from the APK manifest.")
    min_sdk = re.search(r"^(?:minSdkVersion|sdkVersion):'([0-9]+)'$", text, re.M)
    target_sdk = re.search(r"^targetSdkVersion:'([0-9]+)'$", text, re.M)
    if not min_sdk or not target_sdk:
        raise SigningError("Could not read the SDK levels from the APK manifest.")
    return {
        "package": package_match.group(1),
        "version_code": package_match.group(2),
        "version_name": package_match.group(3),
        "min_sdk": int(min_sdk.group(1)),
        "target_sdk": int(target_sdk.group(1)),
        "permissions": frozenset(
            re.findall(r"^uses-permission: name='([^']+)'", text, re.M)
        ),
        "debuggable": bool(re.search(r"^application-debuggable\b", text, re.M)),
    }


def parse_signer_fingerprints(text: str) -> list[str]:
    fingerprints = []
    for match in re.findall(
        r"^Signer #\d+ certificate SHA-256 digest:\s*([0-9a-fA-F:]+)\s*$", text, re.M
    ):
        fingerprints.append(normalize_sha256(match, "Signer certificate fingerprint"))
    return fingerprints


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run_command(args, environ):
    try:
        return subprocess.run(
            args,
            env=dict(environ),
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise SigningError(
            f"Could not run {Path(args[0]).name}: {error.strerror or error}."
        ) from error


def find_java(environ) -> str:
    candidates = []
    java_home = environ.get("JAVA_HOME")
    if java_home:
        candidates.append(
            Path(java_home) / "bin" / ("java.exe" if os.name == "nt" else "java")
        )
    found = shutil.which("java")
    if found:
        candidates.append(Path(found))
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise SigningError("JDK 17 is required: set JAVA_HOME or put java on PATH.")


def resolve_build_tools(explicit, environ) -> Path:
    if explicit:
        build_tools = Path(explicit).expanduser()
    else:
        android_home = environ.get("ANDROID_HOME") or environ.get("ANDROID_SDK_ROOT")
        if not android_home:
            raise SigningError(
                "Set ANDROID_HOME or pass --build-tools with Android Build Tools 35.0.0."
            )
        build_tools = (
            Path(android_home).expanduser() / "build-tools" / BUILD_TOOLS_VERSION
        )
    if not build_tools.is_dir():
        raise SigningError(
            f"Android Build Tools {BUILD_TOOLS_VERSION} not found at {build_tools}."
        )
    return build_tools


def build_tool(build_tools: Path, name: str) -> str:
    names = [name + ".exe", name + ".bat", name] if os.name == "nt" else [name]
    for candidate_name in names:
        candidate = build_tools / candidate_name
        if candidate.is_file():
            return str(candidate)
    raise SigningError(f"Missing {name} in {build_tools}.")


def validate_keystore_path(raw: str) -> Path:
    keystore = Path(raw).expanduser()
    if not keystore.is_file():
        raise SigningError(
            "AG_HOME_KEYSTORE must point to an existing keystore file outside the repository."
        )
    resolved = keystore.resolve()
    if resolved.is_relative_to(REPO_ROOT):
        raise SigningError("AG_HOME_KEYSTORE must be stored outside the repository.")
    debug_keystore = (Path.home() / ".android" / "debug.keystore").resolve()
    if resolved == debug_keystore or resolved.name.lower() == "debug.keystore":
        raise SigningError(
            "AG_HOME_KEYSTORE must be a dedicated Home keystore, not the Android debug keystore."
        )
    return resolved


def validate_home_key(java: str, environ) -> None:
    if not KEY_CHECK_SOURCE.is_file():
        raise SigningError(f"Missing key validator: {KEY_CHECK_SOURCE.name}.")
    result = run_command([java, str(KEY_CHECK_SOURCE)], environ)
    if result.returncode != 0:
        detail = result.stderr.strip()
        prefix = "error: "
        if detail.startswith(prefix):
            raise SigningError(detail[len(prefix):].splitlines()[0])
        raise SigningError("Could not validate the Home signing key.")


def inspect_apk(
    apk: Path,
    aapt2: str,
    environ,
    *,
    expected_digest: str | None,
    expected_code: int,
    expected_name: str,
) -> tuple[dict, str]:
    digest = sha256_file(apk)
    if expected_digest is not None and digest != expected_digest:
        raise SigningError("The input APK SHA-256 does not match --expected-sha256.")
    result = run_command([aapt2, "dump", "badging", str(apk)], environ)
    if result.returncode != 0:
        raise SigningError("aapt2 could not read the APK manifest.")
    info = parse_badging(result.stdout)
    if info["package"] != EXPECTED_PACKAGE:
        raise SigningError(
            f"The APK package must be {EXPECTED_PACKAGE}, got {info['package']}."
        )
    if info["version_code"] != str(expected_code) or info["version_name"] != expected_name:
        raise SigningError(
            "The APK version does not match the approved version "
            f"{expected_code} / {expected_name}."
        )
    if info["min_sdk"] != EXPECTED_MIN_SDK or info["target_sdk"] != EXPECTED_TARGET_SDK:
        raise SigningError(
            f"The APK must support API {EXPECTED_MIN_SDK} and target API {EXPECTED_TARGET_SDK}."
        )
    if info["debuggable"]:
        raise SigningError("The APK must not have a debuggable flag.")
    unexpected = sorted(info["permissions"] - EXPECTED_PERMISSIONS)
    missing = sorted(EXPECTED_PERMISSIONS - info["permissions"])
    if unexpected or missing:
        details = []
        if unexpected:
            details.append("unexpected: " + ", ".join(unexpected))
        if missing:
            details.append("missing: " + ", ".join(missing))
        raise SigningError(
            "The APK permission set differs from the approved Home set ("
            + "; ".join(details)
            + ")."
        )
    return info, digest


def signature_entries(names) -> list[str]:
    return [
        name
        for name in names
        if re.fullmatch(r"META-INF/[^/]+\.(SF|RSA|DSA|EC)", name, re.I)
    ]


def ensure_unsigned(apksigner: str, apk: Path, environ) -> None:
    try:
        with zipfile.ZipFile(apk) as archive:
            signature_files = signature_entries(archive.namelist())
    except (OSError, zipfile.BadZipFile) as error:
        raise SigningError("Could not read the input APK as a ZIP archive.") from error
    result = run_command(
        [apksigner, "verify", "--min-sdk-version", "28", str(apk)], environ
    )
    if signature_files or result.returncode == 0:
        raise SigningError(
            "The input APK is already signed; sign the unsigned release output instead."
        )


def build_sign_command(apksigner, keystore, alias, input_apk, output_apk):
    return [
        str(apksigner),
        "sign",
        "--ks",
        str(keystore),
        "--ks-key-alias",
        alias,
        "--ks-pass",
        "env:AG_HOME_STORE_PASSWORD",
        "--key-pass",
        "env:AG_HOME_KEY_PASSWORD",
        "--min-sdk-version",
        "28",
        "--out",
        str(output_apk),
        str(input_apk),
    ]


def sign_release(args, environ) -> None:
    missing = missing_credentials(environ)
    if missing:
        raise SigningError(
            "Home signing requires all five AG_HOME_* variables; missing or empty: "
            + ", ".join(missing)
        )
    expected_fingerprint = normalize_sha256(
        environ["AG_HOME_CERT_SHA256"], "AG_HOME_CERT_SHA256"
    )
    keystore = validate_keystore_path(environ["AG_HOME_KEYSTORE"])
    java = find_java(environ)
    validate_home_key(java, environ)
    if args.check_key:
        print(
            "Home signing key checks passed; certificate SHA-256: "
            + expected_fingerprint
        )
        return
    for name in (
        "input_apk",
        "output_apk",
        "expected_sha256",
        "expected_version_code",
        "expected_version_name",
    ):
        if getattr(args, name) is None:
            raise SigningError(
                "Signing requires --input, --output, --expected-sha256, "
                "--expected-version-code and --expected-version-name."
            )
    expected_digest = normalize_sha256(args.expected_sha256, "--expected-sha256")
    expected_code = parse_version_code(args.expected_version_code)
    expected_name = check_version_name(args.expected_version_name)
    input_apk = Path(args.input_apk)
    output_apk = Path(args.output_apk)
    if not input_apk.is_file():
        raise SigningError(f"Input APK not found: {input_apk}")
    if output_apk.resolve() == input_apk.resolve():
        raise SigningError("Output path must differ from the input APK.")
    if output_apk.exists():
        raise SigningError(
            "Output path already exists; remove it or choose a new path."
        )
    if not output_apk.parent.is_dir():
        raise SigningError(f"Output directory not found: {output_apk.parent}")
    build_tools = resolve_build_tools(args.build_tools, environ)
    aapt2 = build_tool(build_tools, "aapt2")
    apksigner = build_tool(build_tools, "apksigner")
    _, input_digest = inspect_apk(
        input_apk,
        aapt2,
        environ,
        expected_digest=expected_digest,
        expected_code=expected_code,
        expected_name=expected_name,
    )
    ensure_unsigned(apksigner, input_apk, environ)
    handle, temp_name = tempfile.mkstemp(
        prefix=output_apk.name + ".", suffix=".partial", dir=output_apk.parent
    )
    os.close(handle)
    temp_out = Path(temp_name)
    try:
        temp_out.unlink()
        sign_result = run_command(
            build_sign_command(
                apksigner,
                keystore,
                environ["AG_HOME_KEY_ALIAS"],
                input_apk,
                temp_out,
            ),
            environ,
        )
        if sign_result.returncode != 0:
            detail = (sign_result.stderr or sign_result.stdout).strip()
            message = "apksigner sign failed; no signed output was written."
            if detail:
                message += "\n" + detail
            raise SigningError(message)
        verify_result = run_command(
            [
                apksigner,
                "verify",
                "--min-sdk-version",
                "28",
                "--verbose",
                "--print-certs",
                str(temp_out),
            ],
            environ,
        )
        if verify_result.returncode != 0:
            raise SigningError(
                "The signed APK did not pass apksigner verification for API 28 onward."
            )
        fingerprints = parse_signer_fingerprints(verify_result.stdout)
        if len(fingerprints) != 1 or fingerprints[0] != expected_fingerprint:
            raise SigningError(
                "The signed APK signer does not match AG_HOME_CERT_SHA256."
            )
        _, signed_digest = inspect_apk(
            temp_out,
            aapt2,
            environ,
            expected_digest=None,
            expected_code=expected_code,
            expected_name=expected_name,
        )
        os.replace(temp_out, output_apk)
    finally:
        if temp_out.exists():
            temp_out.unlink()
    print(f"Signed output: {output_apk}")
    print(f"Input SHA-256: {input_digest}")
    print(f"Signed SHA-256: {signed_digest}")
    print(f"Package: {EXPECTED_PACKAGE}")
    print(f"Version: {expected_code} / {expected_name}")
    print(f"Signer SHA-256: {expected_fingerprint}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="Set all five AG_HOME_* variables in a private shell before running.",
    )
    parser.add_argument(
        "--check-key",
        action="store_true",
        help="validate the key and credentials only; do not sign",
    )
    parser.add_argument("--input", dest="input_apk", help="unsigned APK to sign")
    parser.add_argument(
        "--output", dest="output_apk", help="new path for the signed APK"
    )
    parser.add_argument(
        "--expected-sha256", help="approved SHA-256 of the unsigned input APK"
    )
    parser.add_argument(
        "--expected-version-code", help="approved positive integer versionCode"
    )
    parser.add_argument(
        "--expected-version-name", help="approved three-part versionName"
    )
    parser.add_argument(
        "--build-tools",
        help="Android Build Tools 35.0.0 directory (default: $ANDROID_HOME/build-tools/35.0.0)",
    )
    return parser


def main(argv=None, environ=None) -> int:
    environ = os.environ if environ is None else environ
    args = build_parser().parse_args(argv)
    try:
        sign_release(args, environ)
    except SigningError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
