"""Parse startup examples in memory. Never register a task, load a job or read a profile."""
from pathlib import PurePosixPath as Mac, PureWindowsPath as Win
import plistlib
import unittest
import xml.etree.ElementTree as ET

from tools.dashboard_startup import macos, windows

SID = "S-1-5-21-123-456-789-1003"  # synthetic
PY = Win(r"C:\Night & Day\venv\Scripts\pythonw.exe")
ROOT = Win(r"C:\Read only\Clock & Ω")
HOME = Win(r"D:\Private data\Night & Ω")
VENV = Mac("/Users/example/My venv/bin/python")
SOURCE = Mac("/Users/example/Clock & Ω")
DATA = Mac("/Users/example/Private data/Clock & Ω")


class StartupExamplesTest(unittest.TestCase):
    def test_one_minute_interactive_logon_watches_only(self):
        raw = windows(PY, ROOT, HOME, SID)
        self.assertTrue(raw.isascii())
        task = ET.fromstring(raw)
        ns = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"
        for node in task.iter():
            self.assertTrue(node.tag.startswith(ns))
            node.tag = node.tag.removeprefix(ns)
        self.assertEqual([x.tag for x in task.find("Triggers")], ["LogonTrigger"])
        trigger, = task.find("Triggers")
        self.assertEqual(trigger.findtext("UserId"), SID)
        self.assertEqual(trigger.findtext("Repetition/Interval"), "PT1M")
        self.assertIsNone(trigger.find("Repetition/Duration"))
        user, = task.find("Principals")
        self.assertEqual(user.findtext("UserId"), SID)
        self.assertEqual(user.findtext("LogonType"), "InteractiveToken")
        self.assertEqual(user.findtext("RunLevel"), "LeastPrivilege")
        self.assertEqual(user.get("id"), task.find("Actions").get("Context"))
        self.assertEqual(task.findtext("Settings/ExecutionTimeLimit"), "PT0S")
        self.assertEqual(task.findtext("Settings/MultipleInstancesPolicy"), "IgnoreNew")
        self.assertEqual(task.findtext("Settings/WakeToRun"), "false")
        action, = task.find("Actions")
        self.assertEqual(action.tag, "Exec")
        self.assertEqual(action.findtext("Command"), str(PY))
        self.assertEqual(action.findtext("WorkingDirectory"), str(ROOT))
        self.assertEqual(action.findtext("Arguments"),
                         f'-B -E -s -m hub.supervisor --home "{HOME}" watch')

    def test_per_user_launch_agent_uses_literal_arguments_and_private_umask(self):
        data = DATA / "night's $sample"
        self.assertEqual(plistlib.loads(macos(VENV, SOURCE, data)), {
            "Label": "com.qayshp.ambientguardian.dashboard",
            "ProgramArguments": [str(VENV), "-B", "-E", "-s", "-m", "hub.supervisor",
                                 "--home", str(data), "watch"],
            "WorkingDirectory": str(SOURCE),
            "RunAtLoad": True,
            "StartInterval": 60,
            "Umask": 63,
        })

    def test_no_service_account_shell_or_scheduler_substitution(self):
        for sid in (None, "", "SYSTEM", "S-1-5-18", "S-1-5-32-544", SID + "\n"):
            with self.subTest(sid=sid), self.assertRaises(ValueError):
                windows(PY, ROOT, HOME, sid)
        with self.assertRaises(ValueError):
            windows(PY.with_name("cmd.exe"), ROOT, HOME, SID)
        for path in (Win("//example/share/user"), Win("C:local"), Win("C:/"),
                     HOME / "%TEMP%", HOME / "$(Arg0)", HOME / 'x" enable',
                     HOME / "file:stream", HOME / "name.", HOME / ".." / "tmp"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                windows(PY, ROOT, path, SID)

    def test_keep_code_separate_and_paths_absolute(self):
        for path in (Mac("~/.private"), Mac("/"), DATA / ".." / "nested", DATA / "a\nb",
                     SOURCE, SOURCE / "private", SOURCE.parent, VENV.parent, HOME):
            with self.subTest(path=path), self.assertRaises(ValueError):
                macos(VENV, SOURCE, path)
        with self.assertRaises(ValueError):
            macos(Mac("python"), SOURCE, DATA)
        with self.assertRaises(ValueError):
            windows(PY, Win("relative"), HOME, SID)
