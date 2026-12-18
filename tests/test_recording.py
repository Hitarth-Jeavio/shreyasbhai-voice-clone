import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from fastapi.testclient import TestClient

from app.mobile import phone
from app.recording import Recording


class AudioTest(unittest.TestCase):
    def test_private_stereo(self):
        r = Recording(5)
        for ch, rate, value in [(0, 16000, 1000), (1, 24000, -2000)]:
            r.add(
                ch,
                SimpleNamespace(
                    num_channels=1,
                    sample_rate=rate,
                    audio=np.full(rate, value, dtype="<i2").tobytes(),
                ),
            )
        with tempfile.TemporaryDirectory() as folder:
            p = r.save(Path(folder))
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
            with wave.open(str(p)) as f:
                self.assertEqual(f.getparams()[:4], (2, 2, 24000, 24000))
                samples = np.frombuffer(f.readframes(24000), dtype="<i2").reshape(-1, 2)
                np.testing.assert_allclose(samples.mean(axis=0), [1000, -2000], atol=1)

    def test_notice(self):
        for enabled in [True, False]:
            with TestClient(
                phone(
                    "x",
                    "y",
                    None,
                    None,
                    None,
                    record_audio=enabled,
                    transcript=True,
                    use_cloud=True,
                )
            ) as client:
                page = client.get("/").text
                self.assertNotIn("recorded locally", page)
                self.assertNotIn("AI voice clone", page)
                self.assertNotIn("OpenAI", page)
