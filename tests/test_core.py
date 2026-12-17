"""Offline checks using actual LiveKit RTC frames and synthetic PCM."""

import asyncio
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx
import numpy as np
from livekit import rtc

from app.dialogue import NAMES
from app.mini import MODEL, Mini
from app.realtime.delivery import RECOVERY
from app.realtime.stream import stream_plan
from app.runtime import SpeechWorker
from app.skit import GREETING, OPENING_BACKUP
from app.speech import recognize, samples_from, speech, warm


class Core(unittest.IsolatedAsyncioTestCase):
    def test_audio(self):
        f = rtc.AudioFrame(
            data=b"\0\x80\0\0", sample_rate=16000, num_channels=1, samples_per_channel=2
        )
        np.testing.assert_equal(samples_from([f, f]), [-1.0, 0.0, -1.0, 0.0])
        with self.assertRaises(ValueError):
            samples_from(rtc.AudioFrame.create(24000, 1, 480))

    def test_whisper_filter(self):
        whisper = Mock()
        with patch.dict(sys.modules, {"mlx_whisper": whisper}):
            a = np.zeros(16000, dtype=np.float32)
            whisper.transcribe.return_value = {"segments": [{"text": NAMES}]}
            self.assertEqual(recognize(a, "stub")[0], "")
            whisper.transcribe.return_value = {
                "segments": [{"text": "Hello"}, {"text": "noise", "no_speech_prob": 0.95}]
            }
            self.assertEqual(recognize(a, "stub")[:2], ("Hello", True))

    async def test_warm(self):
        cloud = SimpleNamespace(generate=AsyncMock(return_value="Unrelated response"))
        voice = Mock()
        voice.render.return_value = b"\x01\x02" * 480
        with patch("app.speech.recognize", return_value=("", False, None)):
            opening, cache = await warm(SimpleNamespace(model=MODEL, whisper="stub"), voice, cloud)
        self.assertEqual(opening, GREETING + " " + OPENING_BACKUP)
        self.assertTrue(cache[opening] and cache[RECOVERY])
        # Unrecognized takes are retried, then the best scored take is kept.
        self.assertEqual(voice.render.call_count, 9)

    async def test_cancel_then_new_speech(self):
        worker = SpeechWorker(
            lambda line: b"\x01\x02" * 48000 if line == "old" else b"\x03\x04" * 480
        )
        self.addCleanup(worker.close)
        old = speech(worker, "old", None, None, None)
        await anext(old)
        await old.aclose()
        async with asyncio.timeout(2):
            fresh = [frame async for frame in speech(worker, "new", None, None, None)]
        self.assertEqual(len(fresh), 1)
        self.assertEqual(bytes(fresh[0].data), b"\x03\x04" * 480)
        self.assertEqual(fresh[0].sample_rate, 24000)

    async def test_mini_to_rtc(self):
        def respond(req):
            self.assertIn(MODEL.encode(), req.content)
            return httpx.Response(
                200,
                content=b'data: {"type":"response.output_text.delta","delta":"Good morning everyone."}\n\ndata: {"type":"response.completed","response":{"status":"completed"}}\n\n',
            )

        cloud = Mini("unused", transport=httpx.MockTransport(respond))
        self.addAsyncCleanup(cloud.client.aclose)
        worker = SpeechWorker(lambda _: bytes(1920))
        self.addCleanup(worker.close)
        frames = []

        async def emit(line):
            self.assertEqual(line, "Good morning everyone.")
            frames.extend([frame async for frame in speech(worker, line, None, None, None)])
            return True

        outcome = await stream_plan(
            MODEL,
            [{"role": "user", "content": "Good morning!"}],
            cloud=cloud,
            observations=None,
            trace=None,
            turn=None,
            emit=emit,
        )
        self.assertEqual(outcome, (1, "ok"))
        self.assertEqual(len(frames), 2)
