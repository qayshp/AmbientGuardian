"""Dry-run regressions for attended camera setup on Fire OS and Portal."""
import importlib.util
from itertools import product
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / "tools/device-live-trial.py"
spec = importlib.util.spec_from_file_location("device_live_trial", path)
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)


class ReachedStart(Exception):
    pass


class ReachedRelay(Exception):
    pass


class AttendedTests(unittest.TestCase):
    def run_setup(self, label, calls, fail_touch=False, dumps=None, post_prompt=False, portal=False):
        focus = trial.CLOCK
        trees = iter(dumps) if dumps is not None else None
        def fake_run(argv, **kwargs):
            nonlocal focus
            self.assertEqual(argv[:3], ["mock-adb", "-s", "fixture"])
            command = tuple(argv[3:])
            calls.append(command)
            text = ""
            status = 0
            if command == ("shell", "getprop", "ro.build.version.sdk"):
                text = "29" if portal else "28"
            elif "mResumedActivity" in command[-1]:
                text = focus
            elif command[:3] == ("shell", "am", "start"):
                focus = command[-1]
            elif command[:2] == ("shell", "touch") and fail_touch:
                status = 1
            elif "uiautomator dump" in command[-1]:
                text = next(trees) if trees is not None else (f'<tree><node package="other" text="{label}" bounds="[0,0][8,8]"/>'
                        f'<node package="{trial.PACKAGE}" text="{label}" bounds="[30,40][50,60]"/></tree>')
            elif command[:3] == ("shell", "input", "tap"):
                if trees is None:
                    raise ReachedStart
                permission_ui = "com.android.permissioncontroller" if portal else "com.amazon.packageinstaller"
                focus = permission_ui if command[-2:] == ("40","50") and post_prompt else trial.PACKAGE
            elif command[0] == "forward":
                raise ReachedRelay
            return SimpleNamespace(stdout=text.encode(), returncode=status)

        args = ["trial", "--adb", "mock-adb", "--serial", "fixture", "--attended-camera-approved"]
        with patch.object(trial.sys, "argv", args), patch.object(trial.subprocess, "run", fake_run), \
                patch.object(trial, "NanoDetDetector", return_value=object()), patch.object(trial.time, "sleep"):
            trial.main()

    def test_fire_button_and_separate_watchdog_commands(self):
        for label in ("Start camera", " START CAMERA ", "sTaRt CaMeRa"):
            with self.subTest(label=label):
                calls = []
                with self.assertRaises(ReachedStart):
                    self.run_setup(label, calls)
                touch = next(i for i, cmd in enumerate(calls) if cmd[:2] == ("shell", "touch"))
                _, _, marker = calls[touch]
                self.assertTrue(marker.startswith("/data/local/tmp/guardian-guard-"))
                shell, arm = calls[touch + 1]
                self.assertEqual(shell, "shell")
                self.assertTrue(arm.startswith("setsid sh -c "))
                self.assertIn(f"if [ -f {marker} ]", arm)
                self.assertIn(f"am force-stop {trial.PACKAGE}", arm)
                self.assertEqual(calls[touch + 2], ("shell", f"test -f {marker}"))
                self.assertEqual(calls[touch + 3][-1], trial.PACKAGE + "/.SettingsActivity")
                self.assertEqual([c for c in calls if c[:3] == ("shell","input","tap")],
                                 [("shell","input","tap","40","50")])

    def test_failed_marker_stops_before_watchdog_and_start(self):
        calls = []
        with self.assertRaisesRegex(RuntimeError, "ADB operation failed"):
            self.run_setup("START CAMERA", calls, fail_touch=True)
        self.assertEqual(calls[-1][:2], ("shell","touch"))
        self.assertFalse(any("setsid" in cmd[-1] or cmd[:3] == ("shell","am","start") for cmd in calls))

    def test_prompt_before_and_after_start_with_transient_empty_dump(self):
        start = (f'<tree><node package="{trial.PACKAGE}" text="START CAMERA" '
                 'bounds="[30,40][50,60]"/></tree>')
        def prompt(requester, button_id, button_package):
            return (f'<tree><node package="com.amazon.packageinstaller" '
                    f'text="Allow {requester} to take pictures and record video?"/>'
                    f'<node package="{button_package}" text="Allow" '
                    f'resource-id="android:id/{button_id}" bounds="[60,70][80,90]"/></tree>')

        installer = "com.amazon.packageinstaller"
        cases = [
            ("GuardianNode", installer),
            ("Other App", installer),
            ("GuardianNode Reader", installer),
            ("GuardianNode", "com.android.permissioncontroller"),
        ]
        ids = ("permission_allow_button", "permission_allow_foreground_only_button")
        for order, button_id, (requester, button_package) in product(("pre", "post"), ids, cases):
            with self.subTest(order=order, requester=requester, button=button_id, owner=button_package):
                calls = []
                authorized = requester == "GuardianNode" and button_package == installer
                # The first UI dump returns no XML. A later dump must supply visible controls.
                dialog = prompt(requester, button_id, button_package)
                dumps = ["", dialog, start] if order == "pre" else ["", start, dialog]
                expected_error = ReachedRelay if authorized else RuntimeError
                with self.assertRaises(expected_error) as raised:
                    self.run_setup(None, calls, dumps=dumps, post_prompt=order == "post")
                taps = [cmd[-2:] for cmd in calls if cmd[:3] == ("shell","input","tap")]
                start_tap, allow_tap = ("40","50"), ("70","80")
                if authorized:
                    self.assertEqual(taps, [allow_tap,start_tap] if order == "pre" else [start_tap,allow_tap])
                    self.assertEqual(sum("uiautomator dump" in cmd[-1] for cmd in calls),3)
                    allow = calls.index(("shell","input","tap",*allow_tap))
                    self.assertEqual(calls[allow-1][:2],("shell","touch"))
                    self.assertTrue(calls[allow-1][-1].endswith("-restore-permission"))
                else:
                    reason = "Unrecognized permission UI" if button_package != installer else "could not be verified"
                    self.assertIn(reason, str(raised.exception))
                    self.assertEqual(taps, [] if order == "pre" else [start_tap])
                    self.assertFalse(any(cmd[:2] == ("shell","touch") and
                                         cmd[-1].endswith("-restore-permission") for cmd in calls))
                self.assertIn(("shell", "am", "force-stop", trial.PACKAGE), calls)
                self.assertIn(("shell", "am", "start", "-W", "-n", trial.CLOCK), calls)

    def test_three_empty_dumps_stop_without_tap(self):
        calls = []
        with self.assertRaisesRegex(RuntimeError, "accessibility tree was unavailable"):
            self.run_setup(None, calls, dumps=["", "", ""])
        self.assertEqual(sum("uiautomator dump" in cmd[-1] for cmd in calls),3)
        self.assertFalse(any(cmd[:3] == ("shell","input","tap") for cmd in calls))

    def test_portal_positive_button_before_and_after_start(self):
        system = "com.android.permissioncontroller"
        resource = system + ":id/niu_dialog_button_positive"
        start = (f'<tree><node package="{trial.PACKAGE}" text="Start camera" '
                 'bounds="[30,40][50,60]"/></tree>')
        cases = {
            "valid": ("Allow", system, "android.widget.Button", resource, system),
            "wrong_label": ("Deny", system, "android.widget.Button", resource, system),
            "wrong_button_owner": ("Allow", "other", "android.widget.Button", resource, system),
            "wrong_class": ("Allow", system, "android.widget.TextView", resource, system),
            "wrong_id_prefix": ("Allow", system, "android.widget.Button",
                                "other:id/niu_dialog_button_positive", system),
            "different_message_owner": ("Allow", system, "android.widget.Button", resource,
                                        "com.android.packageinstaller"),
        }
        for order, case in product(("pre", "post"), cases):
            with self.subTest(order=order, case=case):
                label, owner, widget, button_id, message_owner = cases[case]
                dialog = (f'<tree><node package="{message_owner}" '
                          'text="Allow GuardianNode to take pictures and record video?"/>'
                          f'<node package="{owner}" resource-id="{button_id}" class="{widget}" '
                          f'text="{label}" bounds="[60,70][80,90]"/></tree>')
                calls = []
                dumps = [dialog, start] if order == "pre" else [start, dialog]
                with self.assertRaises(ReachedRelay if case == "valid" else RuntimeError):
                    self.run_setup(None, calls, dumps=dumps, post_prompt=order == "post", portal=True)
                taps = [cmd[-2:] for cmd in calls if cmd[:3] == ("shell", "input", "tap")]
                start_tap, allow_tap = ("40", "50"), ("70", "80")
                if case == "valid":
                    self.assertEqual(taps, [allow_tap, start_tap] if order == "pre" else [start_tap, allow_tap])
                else:
                    self.assertEqual(taps, [] if order == "pre" else [start_tap])
                armed = any(cmd[:2] == ("shell", "touch") and cmd[-1].endswith("-restore-permission")
                            for cmd in calls)
                self.assertEqual(armed, case == "valid")
