"""Check a matching, locally built hub and optional viewer without sending a notice."""
import argparse
from hashlib import sha256
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from experiments import hub_bundle as pkg


# A clean interpreter uses the viewer environment and only the exported files.
# Tests themselves are trusted checkout inputs. Never ship them in the viewer.
CHECKS = ("test_morning_notice", "test_camera_notice", "test_tailnet_viewer")
SMOKE = """
from pathlib import Path
import json
import sys
import unittest

def loopback_only(event, args):
    if event in ("socket.connect", "socket.bind") and args[1][0] != "127.0.0.1":
        raise AssertionError("Only disposable IPv4 loopback is allowed")
    if event == "socket.getaddrinfo" and args[0] != "127.0.0.1":
        raise AssertionError("No external lookup")

sys.addaudithook(loopback_only)
sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "hub")]
import tailnet_viewer
import morning_notice
import camera_notice
from zoneinfo import ZoneInfo

ZoneInfo(morning_notice.ZONE)
files = tailnet_viewer.assets()
manifest = json.loads(files["/app.webmanifest"])
if (manifest["start_url"] != "/#overnight"
        or not all(files[icon["src"]] for icon in manifest["icons"])
        or not all(files[p] for p in ("/notices.js", "/push-worker.js", "/numbers.js"))
        or b"data-tailnet-viewer" not in files["/"]):
    raise ValueError("Incomplete phone assets")

suite = unittest.TestSuite()
for name in sys.argv[1:]:
    checks = unittest.defaultTestLoader.loadTestsFromName(name)
    if not checks.countTestCases():
        raise SystemExit("Missing tests for " + name)
    suite.addTests(checks)
result = unittest.TextTestRunner().run(suite)
if not result.wasSuccessful() or result.skipped:
    raise SystemExit("Viewer checks failed or were skipped")
"""


def check(revision, hub, viewer):
    """Only execute exact exports of the reviewed revision from this local checkout."""
    base, companion = hub.read_bytes(), viewer.read_bytes()
    if base != pkg.build(revision) or companion != pkg.build(revision, viewer=True):
        raise ValueError("Expected two local exports of the same commit")
    with TemporaryDirectory() as tmp:
        with ZipFile(io.BytesIO(base)) as core, ZipFile(io.BytesIO(companion)) as phone:
            for name in pkg.VIEWER_FILES:
                data = phone.read(name)
                if name in pkg.FILES and data != core.read(name):
                    raise ValueError("Dashboard and viewer disagree on a shared asset")
                target = Path(tmp, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        for name in CHECKS:
            test = name + ".py"
            Path(tmp, test).write_bytes((pkg.ROOT / "tests" / test).read_bytes())
        subprocess.run([sys.executable, "-I", "-B", "-c", SMOKE, *CHECKS], cwd=tmp, timeout=90, check=True)
    return sha256(companion).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("hub", type=Path)
    parser.add_argument("viewer", type=Path)
    args = parser.parse_args()
    print("Verified companion", args.revision, check(args.revision, args.hub, args.viewer))
