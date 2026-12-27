"""A disposable set of five inert text files under a single writer."""
from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools.maintenance_files import Replacement, switch


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


class MaintenanceFilesTest(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.items = []
        for name in ("a", "b", "c", "nested/d", "nested/e"):
            target, backup, staged = [self.root / p / name for p in ("live", "old", "new")]
            for path in (target, backup, staged):
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes((name + ("2" if path == staged else "1")).encode())
            self.items.append(Replacement(target, backup, staged, digest(backup), digest(staged)))

    def check_files(self, new=False):
        for item in self.items:
            self.assertEqual(digest(item.backup), item.old_sha)
            self.assertEqual(digest(item.staged), item.new_sha)
            self.assertEqual(digest(item.target), item.new_sha if new else item.old_sha)
        self.assertEqual(sum(p.is_file() for p in self.root.rglob("*")), 15)

    def test_activate_once_and_restore_mixed_state_without_staged(self):
        switch(iter(self.items))
        self.check_files(new=True)
        with self.assertRaises(ValueError):
            switch(self.items)
        first = self.items[0]
        first.target.write_bytes(first.backup.read_bytes())
        with self.assertRaises(ValueError):
            switch(self.items)
        first.staged.unlink()
        self.items[-1].staged.write_bytes(b"corrupt")
        switch(self.items, restore=True)
        switch(self.items, restore=True)
        for item in self.items:
            self.assertEqual(digest(item.target), item.old_sha)

    def test_whole_batch_preflight_including_backup_and_digest_format(self):
        last = self.items[-1]
        with patch("tools.maintenance_files.os.replace") as move:
            for bad in (replace(last, old_sha="wrong"), replace(last, new_sha=last.new_sha.upper()),
                        replace(last, target=last.backup), replace(last, backup=self.root),
                        replace(last, staged=self.root / "missing")):
                with self.assertRaises((OSError, ValueError)):
                    switch(self.items[:-1] + [bad])
            for path in (last.backup, last.staged, last.target):
                original = path.read_bytes()
                path.write_bytes(b"unexpected")
                with self.assertRaises(ValueError):
                    switch(self.items)
                if path != last.staged:
                    with self.assertRaises(ValueError):
                        switch(self.items, restore=True)
                path.write_bytes(original)
            move.assert_not_called()
        self.check_files()

    def test_duplicate_and_hard_link_rejected(self):
        with self.assertRaises(ValueError):
            switch(self.items + [self.items[0]])
        alias = self.root / "also-old"
        alias.hardlink_to(self.items[0].target)
        with self.assertRaises(ValueError):
            switch(self.items)

    def test_symbolic_link_or_linked_parent_rejected(self):
        last = self.items[-1]
        for source in (last.target, last.target.parent):
            alias = self.root / ("link-" + source.name)
            try:
                alias.symlink_to(source, target_is_directory=source.is_dir())
            except OSError as exc:
                self.skipTest(f"symbolic links unavailable: {exc}")
            target = alias if source.is_file() else alias / last.target.name
            with self.assertRaises(ValueError):
                switch(self.items[:-1] + [replace(last, target=target)])

    def test_transient_windows_sharing_violation(self):
        original = os.replace
        failure = OSError("in use")
        failure.winerror = 32
        attempts = []

        def busy_once(src, dst):
            self.assertEqual(src.parent, dst.parent)
            attempts.append(dst)
            if len(attempts) == 1:
                raise failure
            original(src, dst)

        with patch("tools.maintenance_files.os.replace", busy_once):
            switch(self.items)
        self.assertEqual(len(attempts), 6)
        self.check_files(new=True)

    def test_failure_after_replace_reverts_even_the_last_attempt(self):
        original = os.replace
        failure = OSError("interrupted")

        def interrupt(src, dst):
            original(src, dst)
            if dst == self.items[3].target and digest(dst) == self.items[3].new_sha:
                raise failure

        with patch("tools.maintenance_files.os.replace", interrupt):
            with self.assertRaises(OSError) as caught:
                switch(self.items)
        self.assertIs(caught.exception, failure)
        self.check_files()

    def test_persistent_windows_busy_is_bounded_and_reverts_previous_files(self):
        original = os.replace
        failure = PermissionError("sharing violation")
        failure.winerror = 32

        def blocked(src, dst):
            if dst == self.items[-1].target:
                raise failure
            original(src, dst)

        with patch("tools.maintenance_files.os.replace", blocked), patch("time.sleep") as delay:
            with self.assertRaises(PermissionError):
                switch(self.items)
        self.assertEqual(delay.call_count, 5)
        self.check_files()

    def test_mid_batch_drift_reverts_other_files_only(self):
        original = os.replace
        first, second = self.items[:2]

        def change_next(src, dst):
            original(src, dst)
            if dst == first.target:
                second.target.write_bytes(b"outside edit")

        with patch("tools.maintenance_files.os.replace", change_next):
            with self.assertRaises(ValueError):
                switch(self.items)
        self.assertEqual(digest(first.target), first.old_sha)
        self.assertEqual(second.target.read_bytes(), b"outside edit")
