"""Exercise only the emulator harness. No subprocess, Android SDK or device."""
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import patch


smoke = runpy.run_path(str(Path(__file__).resolve().parents[1] / ".github/scripts/android-smoke.py"))
PACKAGE = "com.qayshp.ambientguardian.clock"


def layout(bounds=None, *, field="camera_entry", rotation=0):
    fields = (field, "clock_date", "clock_daypart", "clock_time", "clock_weekday")
    return f'<hierarchy rotation="{rotation}">' + "".join(
        f'<node resource-id="{PACKAGE}:id/{name}" enabled="true" clickable="true" '
        f'bounds="{bounds}" text="2031"/>' for name in fields) + '</hierarchy>'


class ClockSmokeTest(unittest.TestCase):
    def check(self, pids):
        self.taps = []
        self.phases = []
        scenes = iter([layout("[1,1][1,1]"), layout("[2,2][8,8]"),
                       layout("[20,10][24,18]"), layout("[20,10][24,18]", rotation=1),
                       layout("[20,10][24,18]", rotation=1),
                       layout("[20,10][24,18]"), layout("[20,10][24,18]"),
                       layout(field="camera_start"), layout()])
        pids = iter(pids)
        self.bars = False
        self.reveal_pending = False
        self.hide_next = False
        self.quick = False

        def window_dump():
            focus = "NotificationShade" if self.quick else PACKAGE + "/.ClockActivity"
            visible = "true" if self.bars else "false"
            return (f"mCurrentFocus=Window{{1234567 u0 {focus}}}\n"
                    f"InsetsSource id=1 type=statusBars frame=[0,0][320,24] visible={visible}\n"
                    f"InsetsSource id=2 type=navigationBars frame=[0,592][320,640] visible={visible}\n")

        def run(cmd, **options):
            args = cmd[3:]
            output = ""
            if args[:3] == ["shell", "uiautomator", "dump"]:
                output = args[-1]
            elif args[:2] == ["exec-out", "cat"]:
                output = next(scenes)
            elif args[:2] == ["shell", "date"]:
                output = "2031"
            elif args[:3] == ["shell", "wm", "size"]:
                output = "Physical size: 320x640\n"
            elif args[:3] == ["shell", "input", "tap"]:
                self.taps.append(args[3:])
            elif args[:4] == ["shell", "input", "touchscreen", "swipe"]:
                if args[-1] == "500":
                    self.reveal_pending = True
                else:
                    self.bars = False
                    self.quick = True
            elif args[:3] == ["shell", "input", "keyevent"] and self.quick:
                self.quick = False
            elif args[:3] == ["shell", "dumpsys", "window"]:
                if self.reveal_pending:
                    self.bars = True
                    self.reveal_pending = False
                    self.hide_next = True
                elif self.hide_next:
                    self.bars = False
                    self.hide_next = False
                output = window_dump()
            elif args[:2] == ["shell", "dumpsys"]:
                output = "android.permission.CAMERA: granted=false"
            elif "instrument" in args:
                if "recovery" in args:
                    phase = args[args.index("recovery") + 1]
                    self.phases.append(phase)
                    output = (f"INSTRUMENTATION_RESULT: recovery={phase}\n"
                              f"INSTRUMENTATION_RESULT: clock_pid={next(pids)}\n")
                else:
                    output = "INSTRUMENTATION_RESULT: preview_rotations=0,90,180,270\n"
                output += "INSTRUMENTATION_CODE: -1"
            return SimpleNamespace(stdout=output)

        with (patch("subprocess.run", side_effect=run), patch("time.sleep"),
              patch("builtins.print"), patch("pathlib.Path.is_file", return_value=True)):
            smoke["check_clock"](["adb", "-s", "emulator-5554"])

    def test_wait_for_stable_geometry_then_tap_once(self):
        self.check([11, 12, 13, 14, 15, 16])
        self.assertEqual(self.phases, ["seed", "cancel", "interrupt", "reseed", "stop", "verify"])
        self.assertEqual(self.taps, [["22", "14"]])

    def test_reusing_a_process_in_any_later_phase_cannot_pass(self):
        for index in range(1, 6):
            pids = [11, 12, 13, 14, 15, 16]
            pids[index] = 11
            with self.subTest(index=index), self.assertRaisesRegex(RuntimeError, "Fresh process"):
                self.check(pids)

    def test_no_implicit_or_physical_target(self):
        with patch("subprocess.run", side_effect=AssertionError("unexpected command")):
            for args in (["adb"], ["adb", "-s", "physical"]):
                with self.assertRaisesRegex(RuntimeError, "explicit CI emulator"):
                    smoke["check_clock"](args)
