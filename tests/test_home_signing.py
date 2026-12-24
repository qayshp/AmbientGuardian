import hashlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "tools"
    / "home-signing"
    / "sign_home_release.py"
)
SPEC = importlib.util.spec_from_file_location("sign_home_release", SCRIPT)
home_signing = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(home_signing)

BADGING = """package: name='com.qayshp.ambientguardian.clock.home' versionCode='7' versionName='1.2.3' platformBuildVersionName='15' compileSdkVersion='35'
minSdkVersion:'28'
targetSdkVersion:'35'
uses-permission: name='android.permission.CAMERA'
uses-permission: name='android.permission.INTERNET'
uses-permission: name='android.permission.FOREGROUND_SERVICE'
uses-permission: name='android.permission.FOREGROUND_SERVICE_CAMERA'
uses-permission: name='android.permission.POST_NOTIFICATIONS'
uses-permission: name='com.facebook.portal.permission.SMART_CAMERA_CONTROL'
uses-permission: name='com.facebook.portal.permission.SMART_CAMERA_METADATA'
uses-permission: name='android.permission.RECEIVE_BOOT_COMPLETED'
application-label:'GuardianClock Home'
application: label='GuardianClock Home' icon='res/ft.xml'
"""

VERIFY_OUTPUT = """Verifies
Verified using v2 scheme (APK Signature Scheme v2): true
Number of signers: 1
Signer #1 certificate DN: CN=Test Home
Signer #1 certificate SHA-256 digest: 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
"""


class HomeSigningTests(unittest.TestCase):
    def test_normalize_sha256_accepts_keytool_format(self):
        fingerprint = ":".join(["AB"] * 32)
        self.assertEqual(
            home_signing.normalize_sha256("SHA256: " + fingerprint, "label"),
            "ab" * 32,
        )

    def test_normalize_sha256_rejects_bad_values(self):
        for value in ("", "abc", "zz" * 32, "00" * 31):
            with self.subTest(value=value):
                with self.assertRaises(home_signing.SigningError):
                    home_signing.normalize_sha256(value, "label")

    def test_missing_credentials_lists_missing_names_in_order(self):
        self.assertEqual(
            home_signing.missing_credentials({}), list(home_signing.VARIABLES)
        )
        values = {name: "value" for name in home_signing.VARIABLES}
        self.assertEqual(home_signing.missing_credentials(values), [])
        values["AG_HOME_KEY_PASSWORD"] = ""
        self.assertEqual(
            home_signing.missing_credentials(values), ["AG_HOME_KEY_PASSWORD"]
        )

    def test_parse_badging_reads_identity_permissions_and_debug_flag(self):
        info = home_signing.parse_badging(BADGING)
        self.assertEqual(
            info["package"], "com.qayshp.ambientguardian.clock.home"
        )
        self.assertEqual(info["version_code"], "7")
        self.assertEqual(info["version_name"], "1.2.3")
        self.assertEqual(info["min_sdk"], 28)
        self.assertEqual(info["target_sdk"], 35)
        self.assertFalse(info["debuggable"])
        self.assertEqual(info["permissions"], home_signing.EXPECTED_PERMISSIONS)
        debug_info = home_signing.parse_badging(
            BADGING + "application-debuggable\n"
        )
        self.assertTrue(debug_info["debuggable"])

    def test_parse_badging_rejects_missing_package_line(self):
        with self.assertRaises(home_signing.SigningError):
            home_signing.parse_badging("minSdkVersion:'28'\n")

    def test_parse_signer_fingerprints(self):
        self.assertEqual(
            home_signing.parse_signer_fingerprints(VERIFY_OUTPUT),
            ["0123456789abcdef" * 4],
        )
        self.assertEqual(home_signing.parse_signer_fingerprints("Verifies\n"), [])

    def test_version_inputs(self):
        self.assertEqual(home_signing.parse_version_code("7"), 7)
        self.assertEqual(home_signing.check_version_name("1.2.3"), "1.2.3")
        for value in ("", "0", "2100000001", "abc", "+7"):
            with self.subTest(value=value):
                with self.assertRaises(home_signing.SigningError):
                    home_signing.parse_version_code(value)
        for value in ("", "1.2", "v1.2.3", "1.2.3.4"):
            with self.subTest(value=value):
                with self.assertRaises(home_signing.SigningError):
                    home_signing.check_version_name(value)

    def test_sign_command_uses_environment_names_not_password_values(self):
        command = home_signing.build_sign_command(
            "/tools/apksigner",
            "/keys/home.p12",
            "guardianclock-home",
            "/build/unsigned.apk",
            "/build/signed.apk",
        )
        joined = " ".join(command)
        self.assertIn("env:AG_HOME_STORE_PASSWORD", command)
        self.assertIn("env:AG_HOME_KEY_PASSWORD", command)
        self.assertNotIn("store-secret", joined)
        self.assertNotIn("key-secret", joined)
        self.assertEqual(command[-1], "/build/unsigned.apk")

    def test_signature_entries_detects_v1_signature_files(self):
        names = [
            "AndroidManifest.xml",
            "META-INF/MANIFEST.MF",
            "META-INF/CERT.SF",
            "META-INF/CERT.RSA",
            "META-INF/services/example.Service",
        ]
        self.assertEqual(
            home_signing.signature_entries(names),
            ["META-INF/CERT.SF", "META-INF/CERT.RSA"],
        )

    def test_main_stops_when_credentials_are_missing(self):
        stderr = io.StringIO()
        with mock.patch("sys.stderr", stderr):
            code = home_signing.main(["--check-key"], environ={})
        self.assertEqual(code, 1)
        self.assertIn("missing or empty", stderr.getvalue())

    def test_inspect_apk_checks_approved_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            apk = Path(directory) / "clock-release-unsigned.apk"
            apk.write_bytes(b"unsigned apk")
            digest = hashlib.sha256(b"unsigned apk").hexdigest()
            result = SimpleNamespace(returncode=0, stdout=BADGING, stderr="")
            with mock.patch.object(home_signing, "run_command", return_value=result):
                info, actual = home_signing.inspect_apk(
                    apk,
                    "aapt2",
                    {},
                    expected_digest=digest,
                    expected_code=7,
                    expected_name="1.2.3",
                )
            self.assertEqual(actual, digest)
            self.assertEqual(
                info["package"], "com.qayshp.ambientguardian.clock.home"
            )

    def test_inspect_apk_rejects_changed_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            apk = Path(directory) / "clock-release-unsigned.apk"
            apk.write_bytes(b"unsigned apk")
            digest = hashlib.sha256(b"unsigned apk").hexdigest()
            base = {
                "expected_digest": digest,
                "expected_code": 7,
                "expected_name": "1.2.3",
            }
            cases = [
                ({"expected_digest": "0" * 64}, "does not match --expected-sha256"),
                ({"expected_code": 8}, "does not match the approved version"),
                ({"expected_name": "1.2.4"}, "does not match the approved version"),
            ]
            result = SimpleNamespace(returncode=0, stdout=BADGING, stderr="")
            for overrides, message in cases:
                kwargs = dict(base, **overrides)
                with self.subTest(overrides=overrides):
                    with mock.patch.object(
                        home_signing, "run_command", return_value=result
                    ):
                        with self.assertRaisesRegex(home_signing.SigningError, message):
                            home_signing.inspect_apk(apk, "aapt2", {}, **kwargs)
            debuggable = SimpleNamespace(
                returncode=0, stdout=BADGING + "application-debuggable\n", stderr=""
            )
            with mock.patch.object(
                home_signing, "run_command", return_value=debuggable
            ):
                with self.assertRaisesRegex(
                    home_signing.SigningError, "must not have a debuggable flag"
                ):
                    home_signing.inspect_apk(apk, "aapt2", {}, **base)
            missing_permission = SimpleNamespace(
                returncode=0,
                stdout=BADGING.replace(
                    "uses-permission: name='android.permission.CAMERA'\n", ""
                ),
                stderr="",
            )
            with mock.patch.object(
                home_signing, "run_command", return_value=missing_permission
            ):
                with self.assertRaisesRegex(
                    home_signing.SigningError, "missing: android.permission.CAMERA"
                ):
                    home_signing.inspect_apk(apk, "aapt2", {}, **base)


if __name__ == "__main__":
    unittest.main()
