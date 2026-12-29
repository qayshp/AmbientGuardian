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

    def test_rate_limit_skips_the_origin_for_the_other_images_too(self):
        sources = list(sdk.ORIGINS)
        self.open.side_effect = [
            sdk.HTTPError("example", 429, "slow down", {}, None), io.BytesIO(BODY), io.BytesIO(BODY)
        ]
        for name in ("one", "two"):
            result = sdk.stage(self.folder, name, len(BODY), sha256(BODY).hexdigest(), sources=sources)
            self.assertEqual(result, "verified download")
        first, second = sdk.ORIGINS
        self.assertEqual(sources, [second])
        self.assertEqual([call.args[0].split("/maven2/")[0] for call in self.open.call_args_list],
                         [first, second, second])

    def test_two_throttled_sources_stop_preparation(self):
        self.open.side_effect = [
            sdk.HTTPError("one", 429, "slow down", {}, None),
            sdk.HTTPError("two", 503, "busy", {"Retry-After": "120"}, None),
        ]
        with self.assertRaises(sdk.HTTPError):
            self.run_stage()
        self.assertEqual(self.open.call_count, 2)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_outage_has_a_bound_and_leaves_no_image(self):
        self.open.side_effect = OSError()
        with self.assertRaises(OSError):
            self.run_stage()
        self.assertEqual(self.open.call_count, 3)
        self.assertEqual(list(self.folder.iterdir()), [])
