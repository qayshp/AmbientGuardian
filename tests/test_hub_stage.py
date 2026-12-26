"""Disposable Ed25519 authorities and invented, inert packages for #35."""
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
from unittest import TestCase
from unittest.mock import patch
import warnings
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from experiments import hub_stage as lab


def encoded(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")


FILES = {"hub/requirements.txt": b"sample==1\n", "hub/web/index.html": b"example"}
REVISION = "a" * 40


def bundle(files=FILES, *, inventory=None, extra=(), link=False, compressed=False):
    rows = [dict(path=p, size=len(b), sha256=sha256(b).hexdigest()) for p, b in sorted(files.items())]
    doc = dict(component="hub-rehearsal", format=1, files=rows, revision=REVISION)
    data = BytesIO()
    with ZipFile(data, "w") as out:
        for p, b in [*sorted(files.items()), *extra, ("bundle.json", inventory or encoded(doc))]:
            info = ZipInfo(p)
            info.create_system = 3
            info.external_attr = (0o120777 if link else 0o100644) << 16
            if compressed:
                info.compress_type = ZIP_DEFLATED
            out.writestr(info, b)
    return data.getvalue()


class StageTest(TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.zip = bundle()
        self.expect = lab.Expected(self.key.public_key(), "sample/repo", "test-only", REVISION,
                                   "lab", 2, 4, sha256(FILES[lab.REQUIREMENTS]).hexdigest(),
                                   frozenset(FILES))

    def signed(self, package, **changes):
        doc = dict(format=1, component="hub-rehearsal", protocol=2, sequence=5, expires=200,
                   channel="lab", revision=REVISION, repository="sample/repo", workflow="test-only",
                   size=len(package), sha256=sha256(package).hexdigest(),
                   requires_sha256=self.expect.requires_sha256)
        doc.update(changes)
        raw = encoded(doc)
        return raw, self.key.sign(raw), package

    def rejected(self, args, reason, *, expected=None, time=100):
        with self.assertRaises(lab.Rejected) as caught:
            with lab.stage(expected or self.expect, time, *args):
                self.fail("rejected input reached the staging directory")
        self.assertEqual(str(caught.exception), reason)

    def test_rehearsal_never_executes_and_releases_temp_on_exit_or_interruption(self):
        args = self.signed(self.zip)
        with lab.stage(self.expect, 199, *args) as folder:
            self.assertEqual({p.relative_to(folder).as_posix(): p.read_bytes()
                              for p in folder.rglob("*") if p.is_file()}, FILES)
        self.assertFalse(folder.exists())
        with self.assertRaises(InterruptedError):
            with lab.stage(self.expect, 100, *args) as temp:
                raise InterruptedError
        self.assertFalse(temp.exists())
        touched = []
        original = lab.Path.open

        def interrupt(path, *a, **kw):
            if a == ("xb",):
                if touched:
                    raise InterruptedError
                touched.append(path)
            return original(path, *a, **kw)
        with patch.object(lab.Path, "open", interrupt), self.assertRaises(InterruptedError):
            with lab.stage(self.expect, 100, *args):
                self.fail("partial stage")
        self.assertFalse(touched[0].exists())

    def test_wrong_signer_tampered_statement_or_package_and_bad_signature(self):
        raw, sig, data = self.signed(self.zip)
        wrong = Ed25519PrivateKey.generate().public_key()
        self.rejected((raw, sig, data), "signature", expected=replace(self.expect, signer=wrong))
        self.rejected((raw + b" ", sig, data), "signature")
        self.rejected((raw, sig[:-1], data), "signature")
        self.rejected((raw, sig, data[:-1] + bytes([data[-1] ^ 1])), "statement_mismatch")
        self.rejected((raw, sig, b"x" * (lab.MAX_PACKAGE + 1)), "package_size")

    def test_signature_alone_never_overrides_independent_policy(self):
        for name, value in dict(protocol=1, format=True, revision="1" * 40, component="another",
                                repository="untrusted", workflow="other", channel="stable",
                                requires_sha256="2" * 64, unexpected="field", size=1).items():
            with self.subTest(name=name):
                self.rejected(self.signed(self.zip, **{name: value}), "statement_mismatch")
        for seq in (True, 4, 0):
            self.rejected(self.signed(self.zip, sequence=seq), "sequence")
        self.rejected(self.signed(self.zip), "expired", time=200)
        self.rejected(self.signed(self.zip), "sequence", expected=replace(self.expect, highest_attempt=5))

    def test_bad_metadata_and_inventory(self):
        for raw, reason in [(b'{"a":1,"a":2}', "duplicate_field"), (b"no", "invalid_metadata"),
                            (b" " * (lab.MAX_JSON + 1), "metadata_size")]:
            self.rejected((raw, self.key.sign(raw), self.zip), reason)
        self.rejected(self.signed(b"wrong"), "archive")
        self.rejected(self.signed(bundle(inventory=b"{}")), "inventory_header")
        inventory = dict(component="hub-rehearsal", format=1, revision=REVISION, files=[])
        self.rejected(self.signed(bundle(inventory=encoded(inventory))), "inventory_contents")
        changed = {**FILES, lab.REQUIREMENTS: b"unreviewed\n"}
        self.rejected(self.signed(bundle(changed)), "requirements")

    def test_only_expected_regular_members_are_admitted(self):
        self.rejected(self.signed(bundle(link=True)), "member_type")
        self.rejected(self.signed(bundle(compressed=True)), "member_type")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            for name in ("../x", "hub/../x", "hub/aux.txt", "hub/a:b", "hub/f.", "hub/x\\y",
                         "hub/requirements.txt", "/absolute", "hub/unlisted.py"):
                with self.subTest(name=name):
                    self.rejected(self.signed(bundle(extra=[(name, b"x")])), "member_set")
        for name in ("../x", "hub/../x", "hub/NUL", "hub/a:b", "hub/f.", "hub/x\\y", "/absolute",
                     "hub/REQUIREMENTS.TXT"):
            with self.subTest(name=name):
                self.rejected(self.signed(self.zip), "invalid_expectation",
                              expected=replace(self.expect, paths=self.expect.paths | {name}))
