"""Invented metadata. No live requests or changes to the pilot."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import hub_pull as client


SHA = "a" * 40
DATA = b"fixture-zip"


def sample():
    test = "Test GuardianHub with public photos, simulated camera failures and offline notices"
    package = ["Check isolated hub package", "Upload exact hub candidate",
               "Build and exercise Windows dashboard", "Upload Windows candidate"]
    jobs = [dict(name=name, labels=[label], status="completed", conclusion="success",
                 run_id=5, run_attempt=2, head_sha=SHA, runner_group_name="GitHub Actions",
                 steps=[dict(name=step, conclusion="success") for step in
                        (package if name.startswith("Build") else [test])])
            for name, label in client.JOBS.items()]
    run = dict(id=5, run_attempt=2, head_sha=SHA, workflow_id=436153988,
               path=".github/workflows/guardianhub.yml", head_branch="main", event="push",
               repository=dict(id=1477710310), head_repository=dict(id=1477710310),
               status="completed", conclusion="success")
    files = []
    for index, prefix in enumerate(("guardianhub", "guardianhub-win-x64"), 1):
        files.append(dict(id=index, name=f"{prefix}-{SHA}-2.zip", size_in_bytes=len(DATA),
                          digest="sha256:" + sha256(DATA).hexdigest(), expired=False,
                          expires_at="2100-01-01T00:00:00Z", workflow_run=dict(
                              id=5, head_branch="main", head_sha=SHA, repository_id=1477710310,
                              head_repository_id=1477710310)))
    return {
        "git/ref/heads/main": dict(ref="refs/heads/main", object=dict(type="commit", sha=SHA)),
        f"commits/{SHA}/pulls?per_page=100": [
            dict(number=1, merged_at="2026-07-20", merge_commit_sha=SHA,
                 base=dict(ref="main", repo=dict(id=1477710310)))],
        f"actions/workflows/436153988/runs?event=push&branch=main&head_sha={SHA}":
            dict(total_count=1, workflow_runs=[run]),
        "actions/runs/5/attempts/2/jobs?per_page=100": dict(total_count=3, jobs=jobs),
        "actions/runs/5/artifacts?per_page=100": dict(total_count=2, artifacts=files)}


class Discovery(unittest.TestCase):
    def setUp(self):
        self.data = sample()
        self.enterContext(patch.object(client, "api", side_effect=lambda path: self.data[path]))
        self.read = self.enterContext(patch.object(client, "read", return_value=b"public snapshot"))
        self.rebuild = self.enterContext(patch.object(client.hub_bundle, "from_source_archive", return_value=DATA))
        self.cache = Path(self.enterContext(TemporaryDirectory())).resolve()

    def command(self, *args, status=0):
        out = io.StringIO()
        with patch.object(sys, "argv", ["check-hub", *args]), redirect_stdout(out):
            self.assertEqual(client.main(), status, out.getvalue())
        value = json.loads(out.getvalue())
        self.assertIs(value["authorized"], False)
        return value

    def test_compare_requires_exact_baseline_for_every_selected_component(self):
        hub, viewer = ["--compare-hub", "b" * 64], ["--compare-viewer", "c" * 64]
        cache = ["--cache", str(self.cache)]
        for argv in (hub, [*hub, "--with-viewer", *viewer], [*cache, *viewer],
                     [*cache, *hub, *viewer], [*cache, "--with-viewer", *hub],
                     [*cache, "--with-viewer", *viewer], [*cache, "--compare-hub", "b" * 40],
                     [*cache, "--compare-hub", "X" * 64], [*cache, "--compare-hub", ""]):
            with self.subTest(argv=argv), patch.object(client, "discover") as discover:
                self.assertEqual(self.command(*argv, status=1),
                                 dict(state="held", reason="comparison-inputs", authorized=False))
                discover.assert_not_called()
        self.read.assert_not_called()
        self.assertEqual(list(self.cache.iterdir()), [])

    @patch.object(client.hub_bundle, "FILES", {"hub/component.py"})
    @patch.object(client.hub_bundle, "VIEWER_FILES", {"hub/component.py"})
    def test_compare_after_cache_verification_reports_exact_changed_components(self):
        self.paired_fixture()
        listing = self.data["actions/runs/5/artifacts?per_page=100"]["artifacts"]
        payloads = {}
        for viewer, index in ((False, 0), (True, 2)):
            data = client.hub_bundle._bundle(SHA, [("hub/component.py", bytes([index]))], viewer=viewer)
            payloads[viewer] = data
            listing[index].update(size_in_bytes=len(data), digest="sha256:" + sha256(data).hexdigest())
        self.rebuild.side_effect = lambda rev, raw, viewer=False: payloads[viewer]
        cache = ["--cache", str(self.cache)]
        args = [*cache, "--with-viewer"]
        first = self.command(*args)
        self.assertEqual(first["state"], "cached")
        self.assertNotIn("payload_comparison", first)
        h, v = first["inventory_sha256"], first["viewer_inventory_sha256"]
        self.assertNotEqual(h, v)
        for old_h, old_v, changed in ((h, v, []), ("b"*64, v, ["hub"]), (h, "c"*64, ["viewer"]),
                                      ("b"*64, "c"*64, ["hub", "viewer"])):
            result = self.command(*args, "--compare-hub", old_h, "--compare-viewer", old_v)
            self.assertEqual(result["state"], "already-cached")
            self.assertEqual(result["payload_comparison"],
                             dict(unchanged=not changed, changed_components=changed))
        single = self.command(*cache, "--compare-hub", h)
        self.assertEqual(single["payload_comparison"], dict(unchanged=True, changed_components=[]))
        self.assertNotIn("viewer_inventory_sha256", single)
        self.read.assert_called_once()
        offer = client.discover(with_viewer=True)
        (self.cache / client.filename(offer, viewer=True)).write_bytes(b"changed")
        self.assertEqual(self.command(*args, "--compare-hub", h, "--compare-viewer", v, status=1),
                         dict(state="held", reason="cache-conflict", authorized=False))

    def test_single_component_cache_hit_rechecks_current_offer_before_comparison(self):
        from dataclasses import replace
        offer = client.discover()
        client.cache(offer, self.cache)
        with patch.object(client, "discover", side_effect=[offer, replace(offer, run=6)]):
            result = self.command("--cache", str(self.cache), "--compare-hub", "b"*64, status=1)
        self.assertEqual(result, dict(state="held", reason="superseded", authorized=False))
        self.read.assert_called_once()

    def test_only_one_verified_zip_and_no_second_download(self):
        offer = client.discover()
        self.read.assert_not_called()
        self.assertEqual((offer.revision, offer.attempt, offer.artifact, offer.windows_artifact), (SHA, 2, 1, 2))
        self.assertEqual(client.cache(offer, self.cache), "cached")
        self.assertEqual(client.cache(offer, self.cache), "already-cached")
        self.read.assert_called_once_with("codeload.github.com", f"/qayshp/AmbientGuardian/zip/{SHA}",
                                          client.hub_bundle.MAX_SOURCE_BYTES)
        self.rebuild.assert_called_once_with(SHA, b"public snapshot")
        [file] = self.cache.iterdir()
        self.assertEqual(file.read_bytes(), DATA)
        file.write_bytes(b"other bytes")
        with self.assertRaisesRegex(client.Hold, "cache-conflict"):
            client.cache(offer, self.cache)
        self.assertEqual(file.read_bytes(), b"other bytes")

    def paired_fixture(self):
        self.data = sample()
        checks = self.data["actions/runs/5/attempts/2/jobs?per_page=100"]["jobs"]
        steps = next(j for j in checks if j["name"].startswith("Build"))["steps"]
        steps.extend(dict(name=name, conclusion="success") for name in
                     ("Export optional viewer", "Prepare viewer environment",
                      "Check isolated viewer against hub", "Upload viewer candidate"))
        listing = self.data["actions/runs/5/artifacts?per_page=100"]
        phone = dict(listing["artifacts"][0], id=3, name=f"guardianviewer-{SHA}-2.zip",
                     digest="sha256:" + sha256(b"viewer").hexdigest(), size_in_bytes=6)
        listing["artifacts"].append(phone)
        listing["total_count"] += 1
        self.rebuild.side_effect = lambda rev, raw, viewer=False: b"viewer" if viewer else DATA
        return phone, steps

    def test_viewer_is_optional_and_must_come_from_the_same_attempt(self):
        self.assertNotIsInstance(client.discover(), client.WithViewer)
        with self.assertRaisesRegex(client.Hold, "missing-step"):
            client.discover(with_viewer=True)
        for field, value in [("name", f"guardianviewer-{SHA}-1.zip"), ("id", 1), ("id", 2),
                             ("expired", True), ("size_in_bytes", 100_000_000)]:
            phone, _ = self.paired_fixture()
            phone[field] = value
            with self.subTest(field=field), self.assertRaises(client.Hold):
                client.discover(with_viewer=True)
        _, steps = self.paired_fixture()
        steps[-2]["conclusion"] = "skipped"
        with self.assertRaisesRegex(client.Hold, "missing-step"):
            client.discover(with_viewer=True)
        self.read.assert_not_called()

    def test_one_snapshot_supplies_two_matched_files_and_cache_hits_verify_both(self):
        self.paired_fixture()
        offer = client.discover(with_viewer=True)
        self.assertEqual(offer.viewer_artifact, 3)
        self.assertEqual(client.cache(offer, self.cache), "cached")
        self.assertEqual(client.cache(offer, self.cache), "already-cached")
        self.read.assert_called_once()
        self.assertEqual((self.cache / client.filename(offer)).read_bytes(), DATA)
        phone = self.cache / client.filename(offer, viewer=True)
        self.assertEqual(phone.read_bytes(), b"viewer")
        phone.write_bytes(b"edited")
        with self.assertRaisesRegex(client.Hold, "cache-conflict"):
            client.cache(offer, self.cache)
        self.assertEqual(phone.read_bytes(), b"edited")

    def test_partial_pair_can_resume_after_the_first_file_is_published(self):
        self.paired_fixture()
        offer = client.discover(with_viewer=True)
        hub = self.cache / client.filename(offer)
        phone = self.cache / client.filename(offer, viewer=True)
        import os
        link = os.link

        def interrupt(source, target):
            if target == phone:
                raise OSError("interrupted after the first file")
            link(source, target)

        with patch.object(client.os, "link", side_effect=interrupt), self.assertRaises(OSError):
            client.cache(offer, self.cache)
        self.assertEqual(list(self.cache.iterdir()), [hub])
        self.assertEqual(hub.read_bytes(), DATA)
        self.assertEqual(client.cache(offer, self.cache), "cached")
        self.assertEqual(phone.read_bytes(), b"viewer")
        self.assertEqual(self.read.call_count, 2)

    def test_viewer_write_race_keeps_both_the_existing_hub_and_other_writers_bytes(self):
        self.paired_fixture()
        self.assertEqual(client.cache(client.discover(), self.cache), "cached")
        offer = client.discover(with_viewer=True)
        phone = self.cache / client.filename(offer, viewer=True)

        def insert_conflict(rev, raw, viewer=False):
            if viewer:
                phone.write_bytes(b"preserve")
                return b"viewer"
            return DATA

        self.rebuild.side_effect = insert_conflict
        with self.assertRaises(FileExistsError):
            client.cache(offer, self.cache)
        self.assertEqual(phone.read_bytes(), b"preserve")
        self.assertEqual((self.cache / client.filename(offer)).read_bytes(), DATA)
        self.assertEqual(len(list(self.cache.iterdir())), 2)

    def test_wrong_viewer_or_change_during_fetch_publishes_neither_file(self):
        phone, _ = self.paired_fixture()
        offer = client.discover(with_viewer=True)
        self.rebuild.side_effect = lambda rev, raw, viewer=False: b"edited" if viewer else DATA
        with self.assertRaisesRegex(client.Hold, "viewer-digest-mismatch"):
            client.cache(offer, self.cache)
        self.assertFalse(list(self.cache.iterdir()))
        phone, _ = self.paired_fixture()
        phone["id"] += 1
        with self.assertRaisesRegex(client.Hold, "superseded"):
            client.cache(offer, self.cache)
        self.assertFalse(list(self.cache.iterdir()))

    def test_wrong_run_or_wrong_merge(self):
        for field, value in [("run_attempt", False), ("id", -1), ("head_sha", "b"*40),
                             ("event", "pull_request"), ("event", "workflow_dispatch"),
                             ("path", "another.yml"), ("head_branch", "other"), ("workflow_id", 3),
                             ("repository", {"id": 2}), ("head_repository", {"id": 1}),
                             ("status", "in_progress"), ("conclusion", "cancelled")]:
            self.data = sample()
            self.data[f"actions/workflows/436153988/runs?event=push&branch=main&head_sha={SHA}"]["workflow_runs"][0][field] = value
            with self.subTest(field=field), self.assertRaises(client.Hold):
                client.discover()
        self.data = sample()
        self.data[f"commits/{SHA}/pulls?per_page=100"][0]["merge_commit_sha"] = "b" * 40
        with self.assertRaisesRegex(client.Hold, "no-merge"):
            client.discover()

    def test_failed_partial_or_mismatched_test_jobs(self):
        key = "actions/runs/5/attempts/2/jobs?per_page=100"
        for field, value in [("status", "queued"), ("conclusion", "failure"), ("name", "dummy"),
                             ("labels", ["self-hosted"]), ("run_attempt", 1), ("runner_group_name", "other"),
                             ("steps", []), ("head_sha", "c"*40)]:
            self.data = sample()
            self.data[key]["jobs"][1][field] = value
            with self.subTest(field=field), self.assertRaises(client.Hold):
                client.discover()
        self.data = sample()
        self.data[key]["jobs"][2]["steps"][0]["conclusion"] = "skipped"
        with self.assertRaisesRegex(client.Hold, "missing-step"):
            client.discover()

    def test_artifact_identity_and_expiry(self):
        key = "actions/runs/5/artifacts?per_page=100"
        for field, value in [("name", "not-this-attempt"), ("id", 2), ("digest", "0"*64),
                             ("expired", True), ("expires_at", "2000-10-10T10:00:00Z"),
                             ("size_in_bytes", 100_000_000)]:
            self.data = sample()
            self.data[key]["artifacts"][0][field] = value
            with self.subTest(field=field), self.assertRaises(client.Hold):
                client.discover()
        self.data = sample()
        self.data[key]["artifacts"][0]["workflow_run"]["id"] = 2
        with self.assertRaisesRegex(client.Hold, "artifact-context"):
            client.discover()

    def test_wrong_bytes_or_new_run_during_transfer(self):
        offer = client.discover()
        self.rebuild.return_value = b"X"+DATA[1:]
        with self.assertRaisesRegex(client.Hold, "digest-mismatch"):
            client.cache(offer, self.cache)
        self.rebuild.return_value = DATA
        self.data["actions/runs/5/artifacts?per_page=100"]["artifacts"][0]["id"] = 202
        with self.assertRaisesRegex(client.Hold, "superseded"):
            client.cache(offer, self.cache)
        self.assertFalse(list(self.cache.iterdir()))

    def test_racing_writer_never_overwritten(self):
        offer = client.discover()
        target = self.cache / f"guardianhub-{SHA}-{offer.sha256}.zip"

        def other_writer(*_):
            target.write_bytes(b"preserve")
            return DATA

        self.rebuild.side_effect = other_writer
        with self.assertRaises(FileExistsError):
            client.cache(offer, self.cache)
        self.assertEqual(list(self.cache.iterdir()), [target])
        self.assertEqual(target.read_bytes(), b"preserve")


class Transport(unittest.TestCase):
    def test_bounded_fixed_origin_and_no_redirect(self):
        with patch.object(client, "HTTPSConnection") as conn:
            response = conn.return_value.getresponse.return_value
            response.status = 302
            with self.assertRaises(client.Hold):
                client.read(client.SOURCE, "/test", 20)
            response.status = 200
            response.getheader.side_effect = lambda header, default=None: default
            response.read1.side_effect = [b"123", b"45"]
            with self.assertRaisesRegex(client.Hold, "download-size"):
                client.read(client.API, "/test", 4)
            with self.assertRaisesRegex(client.Hold, "origin"):
                client.read("example.invalid", "/test", 1)
            self.assertEqual(conn.call_count, 2)
            self.assertEqual(conn.return_value.close.call_count, 2)

    def test_ambiguous_or_unavailable(self):
        with patch.object(client, "read", return_value=b'{"id":1,"id":2}'):
            with self.assertRaisesRegex(client.Hold, "ambiguous-json"):
                client.discover()
        with patch.object(client, "read", side_effect=TimeoutError), patch("sys.argv", ["hub_pull"]), \
                patch("builtins.print") as message:
            self.assertEqual(client.main(), 1)
            self.assertIn("held", message.call_args.args[0])


class Portable(unittest.TestCase):
    def test_checkout_free_checker(self):
        import subprocess
        import sys
        from zipfile import ZipFile
        from tools import build_pull_client

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            app = folder / "checker.pyz"
            digest = build_pull_client.build(app)
            with self.assertRaises(FileExistsError):
                build_pull_client.build(app)
            self.assertEqual(sha256(app.read_bytes()).hexdigest(), digest)
            with ZipFile(app) as zip_file:
                self.assertEqual(set(zip_file.namelist()), {"__main__.py", "tools/__init__.py",
                                 "experiments/__init__.py", "tools/hub_pull.py", "experiments/hub_bundle.py"})
            result = subprocess.run([sys.executable, "-I", "-B", app, "--help"],
                                    cwd=tmp, check=True, timeout=30, capture_output=True)
            self.assertIn(b"--cache", result.stdout)
            self.assertIn(b"--with-viewer", result.stdout)
            self.assertIn(b"--compare-viewer", result.stdout)
            self.assertIn(b"--compare-hub", result.stdout)

    @patch.object(client.hub_bundle, "FILES", {"hub/test.py"})
    def test_consistent_cache_digest_cannot_hide_a_mismatched_inventory(self):
        from dataclasses import replace
        with TemporaryDirectory() as tmp, patch.object(client, "api", side_effect=sample().__getitem__):
            folder = Path(tmp)
            candidate = client.discover()
            for members, rev, reason in [
                ([("hub/test.py", b"one"), ("hub/extra.py", b"two")], SHA, "inventory-format"),
                ([("hub/test.py", b"one")], "c"*40, "inventory-mismatch"),
            ]:
                data = client.hub_bundle._bundle(rev, members)
                offer = replace(candidate, size=len(data), sha256=sha256(data).hexdigest())
                (folder / client.filename(offer)).write_bytes(data)
                with self.assertRaisesRegex(client.Hold, reason):
                    client.inventory_digest(offer, folder)

    @patch.object(client.hub_bundle, "FILES", {"hub/test.py"})
    def test_content_digest_excludes_revision_but_includes_payload(self):
        from dataclasses import replace
        from experiments import hub_bundle

        with TemporaryDirectory() as tmp, patch.object(client, "api", side_effect=sample().__getitem__):
            folder = Path(tmp)
            candidate = client.discover()

            def identity(revision, body):
                data = hub_bundle._bundle(revision, [("hub/test.py", body)])
                offer = replace(candidate, revision=revision, size=len(data),
                                sha256=sha256(data).hexdigest())
                path = folder / f"guardianhub-{revision}-{offer.sha256}.zip"
                path.write_bytes(data)
                return client.inventory_digest(offer, folder)

            rev = "c" * 40
            self.assertEqual(identity(SHA, b"one"), identity(rev, b"one"))
            self.assertNotEqual(identity(SHA, b"one"), identity(rev, b"two"))


class Handoff(unittest.TestCase):
    """Exercise the boundary between cache, independent approval and local software.

    All inputs are invented. No downloaded module is imported or executed.
    """
    def test_cached_bytes_need_independent_approval_and_can_be_restored(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from experiments import hub_bundle, hub_stage
        from tools.maintenance_files import Replacement, switch
        import json

        requirements = b"fixture==1.0"
        asset = "hub/web/style.css"
        package = hub_bundle._bundle(SHA, [(hub_stage.REQUIREMENTS, requirements), (asset, b"new")])
        api = sample()
        api["actions/runs/5/artifacts?per_page=100"]["artifacts"][0].update(
            digest="sha256:" + sha256(package).hexdigest(), size_in_bytes=len(package))
        with (TemporaryDirectory() as scratch,
              patch.object(client, "api", side_effect=api.__getitem__),
              patch.object(client, "fetch", return_value=package)):
            folder = Path(scratch).resolve()
            offer = client.discover()
            client.cache(offer, folder)
            data = (folder / client.filename(offer)).read_bytes()
            live, previous = folder / "live.css", folder / "backup.css"
            for path in (live, previous):
                path.write_bytes(b"old")
            key = Ed25519PrivateKey.generate()
            expected = hub_stage.Expected(key.public_key(), "sample/repo", "lab-run", SHA, "lab",
                                          2, 4, sha256(requirements).hexdigest(),
                                          frozenset((asset, hub_stage.REQUIREMENTS)))
            claims = dict(format=1, component=hub_stage.COMPONENT, repository="sample/repo",
                          workflow="lab-run", revision=offer.revision, channel="lab", protocol=2,
                          requires_sha256=expected.requires_sha256, size=offer.size, sha256=offer.sha256,
                          expires=200, sequence=5)
            statement = json.dumps(claims, sort_keys=True).encode()
            signature = key.sign(statement)
            for observed, proof, at in [(data, b"", 100), (data, signature, 200),
                                        (data + b"changed", signature, 100)]:
                with self.assertRaises(hub_stage.Rejected):
                    with hub_stage.stage(expected, at, statement, proof, observed):
                        self.fail("invalid offer reached handoff")
            self.assertEqual(live.read_bytes(), b"old")
            with hub_stage.stage(expected, 100, statement, signature, data) as stage:
                change = Replacement(live, previous, stage / asset, sha256(b"old").hexdigest(),
                                     sha256(b"new").hexdigest())
                switch([change])
                self.assertEqual(live.read_bytes(), b"new")
            self.assertFalse(stage.exists())
            switch([change], restore=True)
            self.assertEqual(live.read_bytes(), b"old")
