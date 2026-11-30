"""System tests for failing model loads and forcibly interrupted benchmark segments."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from hub.guardianhub import main
from hub.nanodet import NanoDetDetector


class FailureTests(unittest.TestCase):
    def test_model_digest_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp)/"bad-model.onnx"
            model.write_bytes(b"intentionally corrupt fixture")
            output = io.StringIO()
            with patch.object(NanoDetDetector,"model_file",model), patch.object(sys,"argv",[
                    "guardianhub","--demo","--count","1","--backend","nanodet","--json"
            ]), contextlib.redirect_stdout(output):
                main()
            rows = [json.loads(line) for line in output.getvalue().splitlines()]
            self.assertEqual(len(rows),2)
            self.assertTrue(all(r["health"] == "model_unavailable" for r in rows))
            self.assertTrue(all(r["person_visible"] is None and r["jpeg_bytes"] == 0 for r in rows))

    def test_hard_stop_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"checkpoint.json"
            base = [sys.executable,"-m","hub.bench","--interval","0.5","--checkpoint",str(path)]
            proc = subprocess.Popen(base+["--seconds","90"], stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic()+30
                while not path.is_file() and time.monotonic() < deadline:
                    if proc.poll() is not None:
                        self.fail("first benchmark exited before creating its checkpoint")
                    time.sleep(.05)
                self.assertTrue(path.is_file())
                first = json.loads(path.read_text())
            finally:
                proc.kill()
                proc.wait(timeout=15)
            subprocess.run(base+["--seconds","1.5"],check=True,stdout=subprocess.DEVNULL,timeout=30)
            resumed = json.loads(path.read_text())
            self.assertEqual(resumed["segments"],2)
            self.assertGreater(resumed["samples"],first["samples"])
            self.assertGreaterEqual(resumed["active_seconds"],1.5)
