"""No network or large downloads in the host suite."""
from hashlib import sha256
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / ".github/scripts/android-test-sdks.py"
SPEC = importlib.util.spec_from_file_location("android_test_sdks", SCRIPT)
sdk = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sdk)
BODY = b"image fixture"


class Images(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.folder / "android-all-instrumented-fixture.jar"
        self.open = self.enterContext(patch.object(sdk, "urlopen"))
        self.sleep = self.enterContext(patch.object(sdk.time, "sleep"))
        self.enterContext(patch("builtins.print"))

    def run_stage(self):
        return sdk.stage(self.folder, "fixture", len(BODY), sha256(BODY).hexdigest())

    def test_recheck_cache_and_recover_interrupted_download(self):
        self.target.write_bytes(b"x" * len(BODY))
        self.open.side_effect = [OSError(), io.BytesIO(BODY[:3]), io.BytesIO(BODY)]
        self.assertEqual(self.run_stage(), "verified download")
        self.assertEqual(self.target.read_bytes(), BODY)
        self.assertEqual(self.run_stage(), "verified cache")
        self.assertEqual(self.open.call_count, 3)
        self.assertEqual(self.sleep.call_count, 2)
        self.assertEqual(list(self.folder.iterdir()), [self.target])

    def test_wrong_bytes_do_not_overwrite_existing_file_or_retry(self):
        self.target.write_bytes(b"prior")
        for data in (b"x" * len(BODY), BODY + b"x"):
            self.open.return_value = io.BytesIO(data)
            with self.assertRaises(ValueError):
                self.run_stage()
            self.assertEqual(self.target.read_bytes(), b"prior")
            self.assertEqual(list(self.folder.iterdir()), [self.target])
        self.sleep.assert_not_called()

    def test_outage_has_a_bound_and_leaves_no_image(self):
        self.open.side_effect = OSError()
        with self.assertRaises(OSError):
            self.run_stage()
        self.assertEqual(self.open.call_count, 3)
        self.assertEqual(list(self.folder.iterdir()), [])
