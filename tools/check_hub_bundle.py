"""Smoke-test our own freshly built CI ZIP in isolation. Never run downloaded input."""
import argparse
from hashlib import sha256
import io
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from experiments import hub_bundle


def check(revision, path):
    content = path.read_bytes()
    if content != hub_bundle.build(revision):
        raise ValueError("Not the expected export of this checkout")
    with TemporaryDirectory() as tmp:
        with ZipFile(io.BytesIO(content)) as archive:
            for name in hub_bundle.FILES:
                target = Path(tmp, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(name))
        # Use a fresh interpreter without the repository, user site or PYTHONPATH.
        subprocess.run([sys.executable, "-I", "-B", "-c", """
import sys
sys.path.insert(0, ".")
from hub.dashboard import ASSETS, WEB
from hub.fixture import FIXTURES
from hub.nanodet import NanoDetDetector
if not all((WEB / name).is_file() for name, _ in ASSETS.values()):
    raise ValueError("incomplete dashboard")
detector = NanoDetDetector()
for photo, want in [("upright", True), ("chelsea", False)]:
    if bool(detector.analyze((FIXTURES / (photo + ".jpg")).read_bytes())[0]) != want:
        raise ValueError("unexpected photo result")
"""], cwd=tmp, timeout=90, check=True)
    return sha256(content).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    digest = check(args.revision, args.bundle)
    print("Verified package", args.revision, digest)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            print(f"Hub candidate `{args.revision}` passed isolated import, assets and photo checks. "
                  f"SHA-256 `{digest}`. No installation authority.", file=summary)
