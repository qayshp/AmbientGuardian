"""Print a per-user watcher example. No registration, profile access or enablement."""
import argparse
from pathlib import Path, PurePosixPath, PureWindowsPath
import plistlib
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

LABEL = "com.qayshp.ambientguardian.dashboard"
NAMESPACE = "http://schemas.microsoft.com/windows/2004/02/mit/task"


def _arguments(python, root, home, kind):
    paths = (python, root, home)
    for path in paths:
        if (not isinstance(path, kind) or not path.is_absolute() or not path.name
                or ".." in path.parts or any(ord(ch) < 32 for ch in str(path))):
            raise ValueError("Use absolute local paths without traversal or control characters.")
        if kind is PureWindowsPath and (
                not re.fullmatch("[A-Za-z]:", path.drive) or "$(" in str(path)
                or any(ch in str(path)[2:] for ch in '%"<>|*?:')
                or any(part.endswith((" ", ".")) for part in path.parts)):
            raise ValueError("Use local drive paths without expansion, aliases or reserved characters.")
    if home.is_relative_to(root) or root.is_relative_to(home) or python.is_relative_to(home):
        raise ValueError("Keep private state separate from code and the interpreter.")
    return [str(python), "-B", "-E", "-s", "-m", "hub.supervisor", "--home", str(home), "watch"]


def windows(python, root, home, sid):
    """Render for the operator's interactive sign-in, never a boot or service task."""
    argv = _arguments(python, root, home, PureWindowsPath)
    if python.name.lower() != "pythonw.exe" or not re.fullmatch(
            r"S-1-(?:5-21|12-1)(?:-[0-9]{1,10}){4}", sid or ""):
        raise ValueError("Use pythonw.exe and the current Windows user SID.")
    task = ET.Element("Task", version="1.2", xmlns=NAMESPACE)
    login = ET.SubElement(ET.SubElement(task, "Triggers"), "LogonTrigger")
    ET.SubElement(ET.SubElement(login, "Repetition"), "Interval").text = "PT1M"
    ET.SubElement(login, "UserId").text = sid
    account = ET.SubElement(ET.SubElement(task, "Principals"), "Principal", id="Operator")
    ET.SubElement(account, "UserId").text = sid
    ET.SubElement(account, "LogonType").text = "InteractiveToken"
    ET.SubElement(account, "RunLevel").text = "LeastPrivilege"
    settings = ET.SubElement(task, "Settings")
    ET.SubElement(settings, "MultipleInstancesPolicy").text = "IgnoreNew"
    ET.SubElement(settings, "DisallowStartIfOnBatteries").text = "false"
    ET.SubElement(settings, "StopIfGoingOnBatteries").text = "false"
    ET.SubElement(settings, "WakeToRun").text = "false"
    ET.SubElement(settings, "ExecutionTimeLimit").text = "PT0S"
    action = ET.SubElement(ET.SubElement(task, "Actions", Context="Operator"), "Exec")
    ET.SubElement(action, "Command").text = argv[0]
    ET.SubElement(action, "Arguments").text = subprocess.list2cmdline(argv[1:])
    ET.SubElement(action, "WorkingDirectory").text = str(root)
    ET.indent(task)
    # A PowerShell pipeline can otherwise corrupt non-ASCII paths.
    return ET.tostring(task, encoding="ascii", xml_declaration=False)


def macos(python, root, home):
    """A per-user LaunchAgent, with no credentials, redirects or KeepAlive loop."""
    argv = _arguments(python, root, home, PurePosixPath)
    return plistlib.dumps(dict(Label=LABEL, ProgramArguments=argv, WorkingDirectory=str(root),
                              RunAtLoad=True, StartInterval=60, Umask=0o077))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--windows-sid", help="Current user's SID (Windows only)")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    python = Path(sys.executable)  # Preserve the venv path, even for symlinked Python.
    if sys.prefix == sys.base_prefix:
        parser.error("Use the reviewed host virtual environment.")
    try:
        if sys.platform == "win32":
            windowless = python.with_name("pythonw.exe")
            if not windowless.is_file():
                parser.error("Missing pythonw.exe in the host virtual environment.")
            data = windows(windowless, root, args.home, args.windows_sid)
        elif sys.platform == "darwin" and args.windows_sid is None:
            data = macos(python, root, args.home)
        else:
            parser.error("Render on Windows with --windows-sid or on macOS without it.")
    except ValueError as e:
        parser.error(str(e))
    sys.stdout.buffer.write(data)


if __name__ == "__main__":
    main()
