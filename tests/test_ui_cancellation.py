"""UI subprocess isolation, bounded runtime, and cancellation tests."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from ui.cancellable import _deadline_seconds, run_cancellable_analysis

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "ui" / "analysis_worker.py"


class TestUICancellation(unittest.TestCase):
    def test_worker_offline_demo_is_standalone_and_no_live_calls(self):
        with tempfile.TemporaryDirectory() as folder:
            request, response, progress = (Path(folder) / name for name in
                                           ("request.json", "response.json", "progress.json"))
            request.write_text(json.dumps({
                "symbols": ["QQQ"], "live": False, "days": 125,
                "prompt": "Explain the RSI for QQQ", "start_date": None, "end_date": None,
            }), encoding="utf-8")
            completed = subprocess.run([sys.executable, str(WORKER), str(request), str(response), str(progress)],
                                       cwd=ROOT, capture_output=True, text=True, timeout=20)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            out = json.loads(response.read_text(encoding="utf-8"))
            self.assertTrue(out["ok"])
            self.assertEqual(out["result"]["report"]["mode"], "OFFLINE_SCRIPTED_SYNTHETIC")
            self.assertTrue(progress.exists())
            self.assertEqual(json.loads(progress.read_text())["event"], "finish_symbol")

    def test_worker_reports_bad_request_without_running_agents(self):
        with tempfile.TemporaryDirectory() as folder:
            request, response, progress = (Path(folder) / name for name in
                                           ("request.json", "response.json", "progress.json"))
            request.write_text('{"unknown": 1}', encoding="utf-8")
            completed = subprocess.run([sys.executable, str(WORKER), str(request), str(response), str(progress)],
                                       cwd=ROOT, capture_output=True, text=True, timeout=20)
            self.assertEqual(completed.returncode, 1)
            out = json.loads(response.read_text(encoding="utf-8"))
            self.assertFalse(out["ok"])
            self.assertIn("Unexpected UI request fields", out["error"])

    def test_timeout_is_bounded(self):
        with patch.dict(os.environ, {"UI_ANALYSIS_TIMEOUT_SECONDS": "999999"}):
            self.assertEqual(_deadline_seconds(1), 600)
        with patch.dict(os.environ, {"UI_ANALYSIS_TIMEOUT_SECONDS": "bad"}):
            self.assertEqual(_deadline_seconds(1), 240)
        with patch.dict(os.environ, {"UI_ANALYSIS_TIMEOUT_SECONDS": "1"}):
            self.assertEqual(_deadline_seconds(1), 30)

    def test_streamlit_interrupt_terminates_child(self):
        class RerunRequested(Exception):
            pass

        class FakeSlot:
            def caption(self, *_args, **_kwargs):
                raise RerunRequested("Streamlit rerun/stop")
            def empty(self):
                pass

        class FakeStreamlit:
            def empty(self):
                return FakeSlot()

        class FakeProcess:
            terminated = False
            def poll(self):
                return None if not self.terminated else -15
            def terminate(self):
                self.terminated = True
            def wait(self, timeout=0):
                return -15

        fake = FakeProcess()
        with patch("ui.cancellable.subprocess.Popen", return_value=fake):
            with self.assertRaises(RerunRequested):
                run_cancellable_analysis(FakeStreamlit(), ["QQQ"], live=False, days=125,
                                         prompt="Test question", start_date=None, end_date=None)
        self.assertTrue(fake.terminated)


if __name__ == "__main__":
    unittest.main()
