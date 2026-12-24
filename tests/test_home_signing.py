import importlib.util
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
