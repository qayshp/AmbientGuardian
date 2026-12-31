"""Create an unsigned, reproducible hub rehearsal ZIP. Never builds from a working tree."""
import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_STORED
import zlib


ROOT = Path(__file__).resolve().parents[1]
MODEL = "hub/models/object_detection_nanodet_2022nov.onnx"
MODEL_HASH = "4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186"
MODULES = """activity core corrections dashboard detector events fixture guardianhub history
             leases managed morning nanodet night night_checks nightly_numbers direction trip_history outing_reviews outings pairing passage report_store
             retention rooms route_review routine still_review story supervisor viewer_auth week"""
FILES = frozenset({"hub/" + name + ".py" for name in MODULES.split()} | {
    "hub/requirements.txt", "hub/web/app.js", "hub/web/style.css", "hub/web/index.html",
    "hub/web/briefing.js", "hub/web/snapshot.js", "hub/web/numbers.js",
    MODEL, "hub/models/LICENSE", "hub/models/README.md",
    "tests/fixtures/README.md", "tests/fixtures/upright.jpg", "tests/fixtures/chelsea.jpg",
    "tests/fixtures/walk.jpg", "tests/fixtures/camera.jpg",
})
# Keep the reviewed runtime boundary explicit even when a new file appears in hub/.
# The companion runs from a separate directory with its own dependencies.
VIEWER_ONLY = frozenset({
    "hub/tailnet_viewer.py", "hub/morning_notice.py", "hub/camera_notice.py", "hub/requirements-notices.txt",
    "hub/web/notices.js", "hub/web/push-worker.js", "hub/web/app.webmanifest", "hub/web/icon.png",
})
VIEWER_FILES = VIEWER_ONLY | {name for name in FILES if name.startswith("hub/web/")}
OMIT = VIEWER_ONLY | {"hub/README.md", "hub/activity-public.png", "hub/diagnostics-public.png",
                      "hub/bench.py", "hub/coverage.py", "hub/episodes.py"}
MAX_BYTES = 16 * 1024 * 1024
MAX_SOURCE_BYTES = 32 * 1024 * 1024
INVENTORY = "bundle.json"


def _git_environment():
    # Select the repository using cwd, even if invoked from a Git hook. Pass
    # empty config values explicitly after Windows environment restoration.
    local = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
             "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH", "GIT_COMMON_DIR",
             "GIT_NAMESPACE", "GIT_PREFIX", "GIT_SHALLOW_FILE"}
    return {k: v for k, v in os.environ.items() if k.upper() not in local}


def _sources(repo, revision, wanted):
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
        if name not in wanted:
            if name.startswith("hub/") and name not in FILES and name not in OMIT:
                raise ValueError("Review unexpected hub input before packaging")
            continue
        mode, kind, oid, length = meta.split()
        if mode != b"100644" or kind != b"blob" or not length.isdigit() or int(length) <= 0:
            raise ValueError("Expected a nonempty regular source file")
        total += int(length)
        if total > MAX_BYTES or name in entries:
            raise ValueError("Invalid payload size or duplicate")
        entries[name] = oid, int(length)
    if entries.keys() != wanted:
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
        yield name, content
    if blobs.read(1):
        raise ValueError("Unexpected trailing data")


def _entry(name):
    entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    return entry


def build(revision, *, repo=ROOT, viewer=False):
    """Read raw blobs, bypassing worktree edits, Git export filters and line-ending rules."""
    wanted = VIEWER_FILES if viewer else FILES
    return _bundle(revision, _sources(repo, revision, wanted), viewer=viewer)


def _bundle(revision, sources, *, viewer=False):
    target = io.BytesIO()
    component = "viewer-rehearsal" if viewer else "hub-rehearsal"
    inventory = {"format": 1, "component": component, "revision": revision, "files": []}
    with ZipFile(target, "w", allowZip64=False) as archive:
        for name, content in sources:
            digest = sha256(content).hexdigest()
            if name == MODEL and digest != MODEL_HASH:
                raise ValueError("Unreviewed model")
            inventory["files"].append({"path": name, "size": len(content), "sha256": digest})
            archive.writestr(_entry(name), content)
        manifest = json.dumps(inventory, sort_keys=True, separators=(",", ":")) + "\n"
        archive.writestr(_entry(INVENTORY), manifest.encode("ascii"))
    return target.getvalue()


def _member_name(item, prefix, directories):
    path = item.filename
    if item.orig_filename != path or not path.startswith(prefix) or len(path) > 240:
        raise ValueError("Unexpected source path")
    if path == prefix:
        return ""
    name = path[len(prefix):].removesuffix("/")
    if name.rpartition("/")[0] not in directories:
        raise ValueError("Missing parent directory")
    for part in name.split("/"):
        if (not re.fullmatch(r"[A-Za-z0-9_.-]+", part) or part.endswith(".")
                or re.fullmatch(r"(?i:aux|con|prn|nul|com[0-9]|lpt[0-9])", part.split(".")[0])):
            raise ValueError("Invalid source path")
    return name


def _source_members(archive, revision, wanted):
    """Accept the repository's Git archive layout, including its Android wrapper."""
    prefix = f"AmbientGuardian-{revision}/"
    seen, directories, selected = set(), set(), {}
    expanded = 0
    for item in archive.infolist():
        expanded += item.file_size
        if (expanded > 64 * 1024 * 1024 or item.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                or item.flag_bits & ~8 or item.comment
                or (item.extra and not re.fullmatch(rb"UT\x05\x00\x01.{4}", item.extra, re.S))):
            raise ValueError("Unexpected source member")
        name = _member_name(item, prefix, directories)
        if name.lower() in seen:
            raise ValueError("Duplicate source path")
        seen.add(name.lower())
        # Git writes DOS attributes for ordinary files and directories and
        # Unix mode bits for executable files and links. Fail on mode changes.
        mode = item.create_system, item.external_attr
        if item.is_dir():
            if mode != (0, 0x10) or item.file_size or item.compress_size:
                raise ValueError("Invalid source directory")
            directories.add(name)
            continue
        expected = (3, 0o100755 << 16) if name == "android/gradlew" else (0, 0)
        if not name or mode != expected:
            raise ValueError("Unexpected source file mode")
        if name in wanted:
            selected[name] = item
        elif name.startswith("hub/") and name not in FILES and name not in OMIT:
            raise ValueError("Review unexpected hub input before packaging")
    if selected.keys() != wanted or sum(m.file_size for m in selected.values()) > MAX_BYTES:
        raise ValueError("Missing or oversized hub input")
    for name, item in sorted(selected.items()):
        with archive.open(item) as stream:
            content = stream.read(item.file_size + 1)
        if not content or len(content) != item.file_size:
            raise ValueError("Invalid source contents")
        yield name, content


def from_source_archive(revision: str, raw: bytes, *, viewer=False) -> bytes:
    """Reconstruct the unsigned candidate in memory. Independently compare its digest.

    Neither a commit name nor a ZIP comment authenticates the input. No source
    files are extracted to disk or executed, and no Git installation is required.
    """
    if (type(revision) is not str or not re.fullmatch("[a-f0-9]{40}", revision)
            or type(raw) is not bytes or not 62 <= len(raw) <= MAX_SOURCE_BYTES):
        raise ValueError("Invalid revision or source archive size")
    # Check Git's 22-byte end record and 40-byte commit comment before
    # letting ZipFile allocate one object per entry. No multipart or ZIP64.
    end = len(raw) - 62
    magic, disk, start, count, total, size, offset, length = struct.unpack_from("<4s4H2IH", raw, end)
    if (magic != b"PK\x05\x06" or disk or start or count != total or total > 4096
            or size > 1024 * 1024 or offset + size != end or length != 40
            or raw[end - 20:end - 16] == b"PK\x06\x07" or raw[-40:] != revision.encode("ascii")):
        raise ValueError("Invalid Git archive directory")
    try:
        with ZipFile(io.BytesIO(raw)) as archive:
            if len(archive.infolist()) != total:
                raise ValueError("Source entry count mismatch")
            wanted = VIEWER_FILES if viewer else FILES
            return _bundle(revision, _source_members(archive, revision, wanted), viewer=viewer)
    except (BadZipFile, OSError, RuntimeError, EOFError, struct.error, zlib.error) as exc:
        raise ValueError("Invalid Git source archive") from exc


def save(revision, destination, *, repo=ROOT, viewer=False):
    if destination.suffix != ".zip":
        raise ValueError("Choose a new .zip file")
    payload = build(revision, repo=repo, viewer=viewer)
    with destination.open("xb") as stream:
        stream.write(payload)
    return sha256(payload).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", help="Full Git commit ID")
    parser.add_argument("destination", type=Path, help="New .zip in an existing scratch folder")
    parser.add_argument("--viewer", action="store_true", help="Export only the optional viewer and shared assets")
    args = parser.parse_args()
    try:
        digest = save(args.revision, args.destination, viewer=args.viewer)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.error(f"Could not build the unsigned package ({type(error).__name__})")
    component = "viewer" if args.viewer else "hub"
    print(f"unsigned {component}-rehearsal {args.revision} sha256={digest}")


if __name__ == "__main__":
    main()
