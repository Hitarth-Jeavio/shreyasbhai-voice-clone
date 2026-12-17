import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.config import config
from app.mobile import phone
from app.transcript import Transcript


class Rehearsal(unittest.TestCase):
    def test_opt_in(self):
        self.assertFalse(config({}).transcript)
        self.assertTrue(config({"VT_TRANSCRIPT": "1"}).transcript)
        with TestClient(phone("x", "y", Mock(), Mock(), Mock(), transcript=True)) as c:
            self.assertIn("Local transcript on", c.get("/").text)
            self.assertEqual(c.get("/transcripts").status_code, 404)

    def test_local_notes(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("app.transcript.monotonic", side_effect=[0, 0, 0, 1, 1.1, 1.5, 2, 3]),
        ):
            t = Transcript(Path(tmp))
            t.note("Shared mic", "How about\nnow?")
            t.note("Cue", "switch")
            t.note("Shreyasbhai", "Much clearer.")
            t.note("Interruption signal")
            t.close()
            self.assertEqual(t.path.stat().st_mode & 0o777, 0o600)
            text = t.path.read_text()
            self.assertIn("Shared mic  How about now?", text)
            self.assertIn("Shreyasbhai (+0.50s)  Much clearer.", text)
            self.assertIn("Interruption signal", text)
            self.assertIn("Call ended", text)
