"""Create an unsigned, reproducible hub rehearsal ZIP. Never builds from a working tree."""
import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
MODEL = "hub/models/object_detection_nanodet_2022nov.onnx"
MODEL_HASH = "4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186"
MODULES = """activity core corrections dashboard detector events fixture guardianhub history
             leases managed morning nanodet night night_checks pairing passage report_store
             rooms route_review routine story supervisor viewer_auth week"""
FILES = frozenset({"hub/" + name + ".py" for name in MODULES.split()} | {
    "hub/requirements.txt", "hub/web/app.js", "hub/web/style.css", "hub/web/index.html",
    "hub/web/briefing.js", "hub/web/snapshot.js",
    MODEL, "hub/models/LICENSE", "hub/models/README.md",
    "tests/fixtures/README.md", "tests/fixtures/upright.jpg", "tests/fixtures/chelsea.jpg",
    "tests/fixtures/walk.jpg", "tests/fixtures/camera.jpg",
})
# Keep the reviewed runtime boundary explicit even when a new file appears in hub/.
OMIT = {"hub/README.md", "hub/activity-public.png", "hub/diagnostics-public.png",
        "hub/bench.py", "hub/coverage.py", "hub/episodes.py",
        # The optional phone viewer and its delivery service are separate components.
        "hub/tailnet_viewer.py", "hub/morning_notice.py", "hub/requirements-notices.txt",
        "hub/web/notices.js", "hub/web/push-worker.js", "hub/web/app.webmanifest", "hub/web/icon.png"}
MAX_BYTES = 16 * 1024 * 1024
INVENTORY = "bundle.json"


def _git_environment():
    # Select the repository using cwd, even if invoked from a Git hook. Pass
    # empty config values explicitly after Windows environment restoration.
    local = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
             "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH", "GIT_COMMON_DIR",
             "GIT_NAMESPACE", "GIT_PREFIX", "GIT_SHALLOW_FILE"}
    return {k: v for k, v in os.environ.items() if k.upper() not in local}


def _sources(repo, revision):
    def git(*args, data=None):
        return subprocess.run(["git", "--no-replace-objects", *args], cwd=repo, input=data,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30,
                              env=_git_environment(), check=True).stdout

    if not re.fullmatch("[a-f0-9]{40}", revision) or git("cat-file", "-t", revision) != b"commit\n":
        raise ValueError("Use a full Git commit ID")
    listing = git("ls-tree", "-r", "-l", "-z", "--full-tree", revision, "--",
                  "hub", "tests/fixtures")
    entries = {}
    total = 0
    for row in listing.rstrip(b"\0").split(b"\0"):
        meta, _, path = row.partition(b"\t")
        name = path.decode("utf8")
        if name not in FILES:
            if name.startswith("hub/") and name not in OMIT:
                raise ValueError("Review unexpected hub input before packaging")
            continue
        mode, kind, oid, length = meta.split()
        if mode != b"100644" or kind != b"blob" or not length.isdigit() or int(length) <= 0:
            raise ValueError("Expected a nonempty regular source file")
        total += int(length)
        if total > MAX_BYTES or name in entries:
            raise ValueError("Invalid payload size or duplicate")
        entries[name] = oid, int(length)
    if entries.keys() != FILES:
        raise ValueError("Missing required hub input")
    names = sorted(entries)
    blobs = io.BytesIO(git("cat-file", "--batch",
                           data=b"".join(entries[n][0] + b"\n" for n in names)))
    for name in names:
        oid, size = entries[name]
        if blobs.readline().split() != [oid, b"blob", str(size).encode()]:
            raise ValueError("Unexpected Git object")
        content = blobs.read(size)
        if len(content) != size or blobs.read(1) != b"\n":
            raise ValueError("Truncated Git object")
        if name == MODEL and sha256(content).hexdigest() != MODEL_HASH:
            raise ValueError("Unreviewed model")
        yield name, content
    if blobs.read(1):
        raise ValueError("Unexpected trailing data")


def _entry(name):
    entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    return entry


def build(revision, *, repo=ROOT):
    """Read raw blobs, bypassing worktree edits, Git export filters and line-ending rules."""
    target = io.BytesIO()
    inventory = {"format": 1, "component": "hub-rehearsal", "revision": revision, "files": []}
    with ZipFile(target, "w", allowZip64=False) as archive:
        for name, content in _sources(repo, revision):
            inventory["files"].append({"path": name, "size": len(content),
                                       "sha256": sha256(content).hexdigest()})
            archive.writestr(_entry(name), content)
        manifest = json.dumps(inventory, sort_keys=True, separators=(",", ":")) + "\n"
        archive.writestr(_entry(INVENTORY), manifest.encode("ascii"))
    return target.getvalue()


def save(revision, destination, *, repo=ROOT):
    if destination.suffix != ".zip":
        raise ValueError("Choose a new .zip file")
    payload = build(revision, repo=repo)
    with destination.open("xb") as stream:
        stream.write(payload)
    return sha256(payload).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", help="Full Git commit ID")
    parser.add_argument("destination", type=Path, help="New .zip in an existing scratch folder")
    args = parser.parse_args()
    try:
        digest = save(args.revision, args.destination)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.error(f"Could not build the unsigned package ({type(error).__name__})")
    print(f"unsigned hub-rehearsal {args.revision} sha256={digest}")


if __name__ == "__main__":
    main()
