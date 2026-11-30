"""Public-fixture integration, stale/error semantics, and bounded pull regressions."""
import contextlib
import io
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from hub.bench import run
from hub.core import Camera, parse_source
from hub.detector import HogDetector
from hub.fixture import fixture_node, FIXTURES


class ObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hog = HogDetector()

    def test_startup_stationary_empty_and_known_miss(self):
        with fixture_node(("walk","walk","chelsea","camera","walk")) as (url,token):
            cam = Camera("fixture",url,token,self.hog)
            rows = [cam.sample() for _ in range(5)]
        self.assertEqual([r["person_visible"] for r in rows],[True,True,False,False,True])
        self.assertEqual([r["sequence"] for r in rows],list(range(1,6)))
        self.assertTrue(all(r["freshness"] == "fresh" and r["confidence"] is None for r in rows))

    def test_frozen_one_source_does_not_contaminate_other(self):
        with fixture_node(mode="frozen") as a, fixture_node() as b:
            frozen = Camera("a",*a,self.hog)
            healthy = Camera("b",*b,self.hog)
            self.assertIs(frozen.sample()["person_visible"],True)
            self.assertIs(healthy.sample()["person_visible"],True)
            self.assertIsNone(frozen.sample()["person_visible"])
            self.assertEqual(frozen.sample()["freshness"],"stale")
            self.assertIs(healthy.sample()["person_visible"],True)

    def test_stale_error_auth_refusal_outage(self):
        for mode,expected,token_override in (("stale","stale_frame",None),
                                              ("unavailable","camera_unavailable",None),
                                              ("normal","source_unreachable","bad-token")):
            with self.subTest(mode=mode), fixture_node(mode=mode) as (url,token):
                result = Camera("a",url,token_override or token,self.hog).sample()
                self.assertEqual(result["health"],expected)
                self.assertIsNone(result["person_visible"])

    def test_restart_and_reconnect(self):
        with fixture_node() as (url,token):
            cam = Camera("a",url,token,self.hog)
            first = cam.sample()
        self.assertEqual(cam.sample()["health"],"source_unreachable")
        with fixture_node() as (url,token):
            cam.parts = parse_source(url)
            cam.token = token
            restarted = cam.sample()
        self.assertIs(restarted["person_visible"],True)
        self.assertEqual(first["sequence"],restarted["sequence"])
        self.assertNotEqual(first["session"],restarted["session"])

    def test_decode_quality_missing_model_and_slow_result(self):
        data = (FIXTURES/"walk.jpg").read_bytes()
        _, covered = cv2.imencode(".jpg",np.zeros((160,160),dtype=np.uint8))
        for image, error in ((b"XX","invalid_jpeg"),(bytes(covered),"low_contrast")):
            with patch("hub.core.pull",return_value=(("a",1,0,0,"fixture-production"),image)):
                cam = Camera("a","http://127.0.0.1/v1/frame","x",self.hog)
                result = cam.sample()
                self.assertEqual(result["error"],error)
                self.assertIsNone(result["person_visible"])
        class Slow:
            name = "test"
            def analyze(self, _):
                time.sleep(.025)
                return True,1.,{}
        with patch("hub.core.pull",return_value=(("a",1,0,0,"fixture-production"),data)):
            cam = Camera("a","http://127.0.0.1/v1/frame","x",Slow(),max_age_ms=10)
            self.assertEqual(cam.sample()["error"],"expired_during_processing")
        cam = Camera("a","http://127.0.0.1/v1/frame","x",None,backend="missing")
        self.assertEqual(cam.sample()["health"],"model_unavailable")
        self.assertIsNone(cam.sample()["person_visible"])

    def test_network_policy(self):
        for url in ("http://example.invalid/","http://name:password@127.0.0.1/","ftp://127.0.0.1/",
                    "https://example.invalid/?token=x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                parse_source(url)

    def test_checkpoint_resume(self):
        import json
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            path = Path(tmp)/"progress.json"
            run(path,.25,.15,["walk"])
            first = json.loads(path.read_text())
            run(path,.65,.15,["walk"])
            next_segment = json.loads(path.read_text())
            self.assertEqual(next_segment["segments"],2)
            self.assertGreater(next_segment["samples"],first["samples"])
            self.assertGreaterEqual(next_segment["active_seconds"],.65)
            with self.assertRaises(ValueError):
                run(path,1,.2,["walk"])
