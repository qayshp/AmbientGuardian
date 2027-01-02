"""Source-archive reconstruction with no network or household data."""
from hashlib import sha256
import io
import json
import shutil
import subprocess
import unittest
from unittest.mock import patch
import warnings
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from experiments import hub_bundle as pkg


REV = "a" * 40
PREFIX = "AmbientGuardian-" + REV + "/"
MODEL = b"test model"


def fixture(*, extra=(), skip=None, mode=None, prefix=PREFIX, comment=REV, model=MODEL):
    """Small Git-style ZIP. A zero external attribute means an ordinary Git blob."""
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.comment = comment.encode()

        def add(name, data, system, attr):
            info = ZipInfo(prefix + name)
            info.filename = prefix + name  # Keep raw backslashes in malformed Windows examples.
            info.create_system = system
            if data:
                info.compress_type = ZIP_DEFLATED
            z.writestr(info, data)
            # ZipFile substitutes local defaults when writing a zero mode.
            info.external_attr = attr

        for path in ("", "hub/", "hub/web/", "hub/models/", "tests/", "tests/fixtures/", "android/"):
            add(path, b"", 0, 0x10)
        add("android/gradlew", b"excluded", 3, 0o100755 << 16)
        for path in sorted(pkg.FILES | {"hub/README.md", "tests/fixtures/extra.png"}, reverse=True):
            if path != skip:
                data = model if path == pkg.MODEL else path.encode()
                add(path, data, *(mode if mode and path == "hub/core.py" else (0, 0)))
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", "Duplicate name:", UserWarning)
            for path in extra:
                add(path, b"excluded", 0, 0)
    return buf.getvalue()


class GitArchiveTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git") and (pkg.ROOT / ".git").exists(), "requires a Git checkout")
    def test_same_commit_same_bytes(self):
        def git(*args):
            return subprocess.check_output(
                ["git", "-c", "core.autocrlf=false", *args], cwd=pkg.ROOT,
                timeout=30, env=pkg._git_environment())

        rev = git("rev-parse", "HEAD").strip().decode()
        raw = git("archive", "--format=zip", f"--prefix=AmbientGuardian-{rev}/", rev)
        self.assertEqual(pkg.from_source_archive(rev, raw), pkg.build(rev))
        self.assertEqual(pkg.from_source_archive(rev, raw, viewer=True), pkg.build(rev, viewer=True))


class SourceArchiveTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(pkg, "MODEL_HASH", sha256(MODEL).hexdigest()))

    def test_reads_only_selected_files_in_order_without_git(self):
        opened = []
        original = ZipFile.open

        def observe(z, item, *args, **kwargs):
            if z.mode == "r":
                opened.append(item.filename)
            return original(z, item, *args, **kwargs)

        raw = fixture()
        with patch.object(ZipFile, "open", observe), patch.object(pkg, "_sources", side_effect=AssertionError):
            result = pkg.from_source_archive(REV, raw)
        self.assertEqual(opened, [PREFIX + name for name in sorted(pkg.FILES)])
        with ZipFile(io.BytesIO(result)) as z:
            self.assertEqual(z.namelist(), sorted(pkg.FILES) + [pkg.INVENTORY])
            self.assertEqual(json.loads(z.read(pkg.INVENTORY))["revision"], REV)

    def test_companion_accepts_only_its_reviewed_inputs(self):
        raw = fixture(extra=pkg.VIEWER_ONLY)
        with ZipFile(io.BytesIO(pkg.from_source_archive(REV, raw, viewer=True))) as z:
            self.assertEqual(z.namelist(), sorted(pkg.VIEWER_FILES) + [pkg.INVENTORY])
            self.assertEqual(json.loads(z.read(pkg.INVENTORY))["component"], "viewer-rehearsal")
        for source in (fixture(), fixture(extra=pkg.VIEWER_ONLY, skip="hub/web/index.html"),
                       fixture(extra=pkg.VIEWER_ONLY - {"hub/camera_notice.py"}),
                       fixture(extra=pkg.VIEWER_ONLY | {"hub/local.json"})):
            with self.assertRaises(ValueError):
                pkg.from_source_archive(REV, source, viewer=True)

    def test_revision_and_archive_identity(self):
        raw = fixture()
        for rev in (None, "main", "HEAD", REV.upper(), REV[:9], "b" * 40):
            with self.subTest(rev=rev), self.assertRaises(ValueError):
                pkg.from_source_archive(rev, raw)
        for bad in (None, b"", raw[:-1], raw + b"extra", fixture(comment="b" * 40),
                    fixture(prefix="other/"), fixture(prefix=PREFIX + "/")):
            with self.assertRaises(ValueError):
                pkg.from_source_archive(REV, bad)

    def test_reject_unsafe_paths_and_incomplete_or_unreviewed_files(self):
        for name in ("hub/core.py", "HUB/core.py", "hub/CORE.py", "hub/private.json",
                     "../elsewhere", "/etc", r"tests\fixtures\example", "tests/./bad",
                     "tests/a.", "tests/COM1.txt", "tests/x:y", "tests//bad"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                pkg.from_source_archive(REV, fixture(extra=[name]))
        for bad in (fixture(skip="hub/dashboard.py"), fixture(model=b"other"),
                    fixture(mode=(3, 0o100755 << 16)), fixture(mode=(3, 0o120777 << 16)),
                    fixture(mode=(0, 0x10))):
            with self.assertRaises(ValueError):
                pkg.from_source_archive(REV, bad)

    def test_preflight_rejects_oversize_before_reading_payload(self):
        raw = fixture()
        for key in ("MAX_SOURCE_BYTES", "MAX_BYTES"):
            with (patch.object(pkg, key, 10), patch.object(ZipFile, "open", side_effect=AssertionError),
                  self.assertRaises(ValueError)):
                pkg.from_source_archive(REV, raw)

    def test_reject_corrupted_selected_member(self):
        raw = fixture()
        with ZipFile(io.BytesIO(raw)) as archive:
            item = archive.getinfo(PREFIX + "hub/core.py")
        data = bytearray(raw)
        payload_start = item.header_offset + 30 + len(item.filename)
        data[payload_start + item.compress_size // 2] ^= 1
        with self.assertRaises(ValueError):
            pkg.from_source_archive(REV, bytes(data))
