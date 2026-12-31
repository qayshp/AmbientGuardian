"""Build the public runtime at a named commit, never a user's local files."""
import ast
from hashlib import sha256
import io
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from experiments import hub_bundle as pkg


@unittest.skipUnless(shutil.which("git"), "the offline bundle experiment needs Git")
class BundleTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.repo = self.root / "src"
        self.repo.mkdir()
        self.git("init", "-q")
        for name in sorted(pkg.FILES):
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if name == pkg.MODEL:
                target.write_bytes((pkg.ROOT / name).read_bytes())
            else:
                target.write_bytes(("sample " + name + "\n").encode())
        (self.repo / "tests/fixtures/extra.jpg").write_bytes(b"unlisted example")
        self.git("add", "-f", "--", "hub", "tests/fixtures")
        self.revision = self.commit()

    def git(self, *args, repo=None):
        return subprocess.check_output(
            ["git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=missing-hooks",
             "-c", "commit.gpgsign=false", "-c", "user.name=Test",
             "-c", "user.email=test@example.invalid", *args], cwd=repo or self.repo,
            env=pkg._git_environment(), stderr=subprocess.PIPE, timeout=30).strip().decode()

    def commit(self):
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    @unittest.skipUnless((pkg.ROOT / ".git").exists(), "requires a Git checkout")
    def test_checked_in_runtime_includes_dashboard_imports_and_assets(self):
        # The generated fixture above can pass even if the package omits a new runtime file.
        from hub.dashboard import ASSETS
        revision = self.git("rev-parse", "HEAD", repo=pkg.ROOT)
        with ZipFile(io.BytesIO(pkg.build(revision))) as archive:
            paths = set(archive.namelist())
            self.assertTrue(paths.isdisjoint(pkg.OMIT))
            self.assertEqual({name for name in paths if name.startswith("hub/web/")},
                             {"hub/web/" + name for name, _ in ASSETS.values()})
            for name in sorted(paths):
                if not name.endswith(".py"):
                    continue
                for node in ast.walk(ast.parse(archive.read(name), filename=name)):
                    if isinstance(node, ast.ImportFrom) and node.module:
                        module = "hub." + node.module if node.level else node.module
                        if module.startswith("hub."):
                            self.assertIn(module.replace(".", "/") + ".py", paths, name)

    @unittest.skipUnless((pkg.ROOT / ".git").exists(), "requires a Git checkout")
    def test_viewer_has_only_its_own_runtime_and_byte_identical_shared_web_files(self):
        from hub.tailnet_viewer import STATIC
        from tools.check_viewer_bundle import check

        rev = self.git("rev-parse", "HEAD", repo=pkg.ROOT)
        hub = pkg.build(rev)
        viewer = pkg.build(rev, viewer=True)
        with ZipFile(io.BytesIO(viewer)) as phone, ZipFile(io.BytesIO(hub)) as core:
            expected = {"hub/tailnet_viewer.py", "hub/morning_notice.py", "hub/camera_notice.py",
                        "hub/requirements-notices.txt", pkg.INVENTORY} | {
                "hub/web/" + filename for filename, _ in STATIC.values()}
            self.assertEqual(set(phone.namelist()), expected)
            inventory = json.loads(phone.read(pkg.INVENTORY))
            self.assertEqual(inventory["component"], "viewer-rehearsal")
            self.assertEqual(inventory["revision"], rev)
            for name in pkg.VIEWER_FILES & pkg.FILES:
                self.assertTrue(name.startswith("hub/web/"))
                self.assertEqual(phone.read(name), core.read(name))
        a, b = self.root / "base.zip", self.root / "phone.zip"
        a.write_bytes(hub)
        b.write_bytes(viewer + b"modified")
        with patch("tools.check_viewer_bundle.subprocess.run", side_effect=AssertionError("no execution")), \
                patch.object(pkg, "build", side_effect=[hub, viewer]), self.assertRaises(ValueError):
            check(rev, a, b)

    def test_viewer_needs_all_inputs_from_the_commit_and_no_local_settings(self):
        with self.assertRaises(ValueError):
            pkg.build(self.revision, repo=self.repo, viewer=True)
        for name in pkg.VIEWER_ONLY:
            (self.repo / name).write_bytes(name.encode())
        self.git("add", "-f", "--", "hub")
        rev = self.commit()
        original = pkg.build(rev, repo=self.repo, viewer=True)
        (self.repo / "hub/tailnet_viewer.py").write_bytes(b"edited")
        (self.repo / "hub/policy.json").write_bytes(b"invented")
        self.assertEqual(pkg.build(rev, repo=self.repo, viewer=True), original)
        self.git("add", "-f", "--", "hub/policy.json")
        with self.assertRaisesRegex(ValueError, "unexpected hub input"):
            pkg.build(self.commit(), repo=self.repo, viewer=True)

    def test_byte_identical_with_different_local_edits_staging_and_directories(self):
        other = self.root / "another folder"
        self.git("clone", "-q", "--no-local", str(self.repo), str(other))
        first = pkg.build(self.revision, repo=other)
        (self.repo / "hub/core.py").write_text("local edit")
        (self.repo / "hub/web/settings.json").write_text("unlisted")
        (self.repo / "hub/viewer.key").write_text("invented")
        self.git("add", "-f", "hub/core.py", "hub/viewer.key")
        with patch.dict("os.environ", GIT_DIR=str(self.root / "irrelevant.git")):
            self.assertEqual(pkg.build(self.revision, repo=self.repo), first)
        with ZipFile(io.BytesIO(first)) as z:
            self.assertEqual(z.namelist(), sorted(pkg.FILES) + [pkg.INVENTORY])
            inventory = json.loads(z.read(pkg.INVENTORY))
            self.assertEqual(inventory["revision"], self.revision)
            self.assertEqual(z.read("hub/core.py"), b"sample hub/core.py\n")
            self.assertEqual(inventory["files"], [
                {"path": n, "size": len(z.read(n)), "sha256": sha256(z.read(n)).hexdigest()}
                for n in sorted(pkg.FILES)])
        with self.assertRaisesRegex(ValueError, "unexpected"):
            pkg.build(self.commit(), repo=self.repo)

    def test_ref_tree_and_missing_asset_cannot_build(self):
        with self.assertRaises(ValueError):
            pkg.build("HEAD", repo=self.repo)
        with self.assertRaises(ValueError):
            pkg.build(self.git("rev-parse", "HEAD^{tree}"), repo=self.repo)
        self.git("rm", "-q", "hub/web/app.js")
        with self.assertRaisesRegex(ValueError, "Missing"):
            pkg.build(self.commit(), repo=self.repo)

    def test_reject_symlink_in_git_even_on_windows(self):
        oid = self.git("rev-parse", "HEAD:hub/core.py")
        self.git("update-index", "--cacheinfo", "120000," + oid + ",hub/core.py")
        with self.assertRaisesRegex(ValueError, "regular"):
            pkg.build(self.commit(), repo=self.repo)

    def test_public_weights_are_pinned_and_output_is_exclusive(self):
        path = self.root / "test.zip"
        expected = pkg.save(self.revision, path, repo=self.repo)
        self.assertEqual(sha256(path.read_bytes()).hexdigest(), expected)
        with self.assertRaises(FileExistsError):
            pkg.save(self.revision, path, repo=self.repo)
        (self.repo / pkg.MODEL).write_bytes(b"unexpected graph")
        self.git("add", pkg.MODEL)
        wrong = self.root / "wrong.zip"
        with self.assertRaisesRegex(ValueError, "model"):
            pkg.save(self.commit(), wrong, repo=self.repo)
        self.assertFalse(wrong.exists())
