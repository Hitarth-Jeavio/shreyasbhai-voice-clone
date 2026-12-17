"""Exercise a real, roomless AgentSession with no microphone or API traffic."""

import asyncio
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import numpy as np
from livekit import rtc
from livekit.agents import StopResponse, io

from app.agent import Call, Shreyas, Whisper, load_vad, make_session
from app.call_recording import LiveRecording
from app.config import Config
from app.mini import MODEL, Mini


class Sink(io.AudioOutput):
    def __init__(self):
        super().__init__(label="test", capabilities=io.AudioOutputCapabilities(pause=False))
        self.samples = 0
        self.pending = 0

    async def capture_frame(self, frame):
        await super().capture_frame(frame)
        self.samples += frame.samples_per_channel
        self.pending += frame.samples_per_channel

    def flush(self):
        super().flush()
        if self.pending:
            self.on_playback_finished(playback_position=self.pending / 24000, interrupted=False)
            self.pending = 0

    def clear_buffer(self):
        if self.pending:
            self.on_playback_finished(playback_position=0, interrupted=True)
            self.pending = 0


class Session(unittest.IsolatedAsyncioTestCase):
    async def test_stt_and_floor(self):
        call = Call(
            Config(300, 45, False, model=MODEL, mini=True), Mock(), Mock(), {}, SimpleNamespace()
        )
        self.addCleanup(call.worker.close)
        adapter = Whisper(call)
        with patch(
            "app.agent.recognize", return_value=("Give me a minute.", False, "usable")
        ):
            result = await adapter.recognize(rtc.AudioFrame.create(16000, 1, 1600))
        self.assertEqual(result.alternatives[0].text, "Give me a minute.")
        agent = Shreyas(call)
        with self.assertRaises(StopResponse):
            await agent.on_user_turn_completed(
                None, SimpleNamespace(text_content=result.alternatives[0].text)
            )
        self.assertFalse(call.end.is_set())
        with self.assertRaises(StopResponse):
            await agent.on_user_turn_completed(None, SimpleNamespace(text_content="Hang up"))
        self.assertTrue(call.end.is_set())

    async def test_session(self):
        def respond(req):
            self.assertIn(b"Good morning!", req.content)
            return httpx.Response(
                200,
                content=b'data: {"type":"response.output_text.delta","delta":"Good morning everyone."}\n\ndata: {"type":"response.completed","response":{"status":"completed"}}\n\n',
            )

        cloud = Mini("unused", transport=httpx.MockTransport(respond))
        self.addAsyncCleanup(cloud.client.aclose)
        call = Call(
            Config(300, 45, False, model=MODEL, mini=True, record_audio=True),
            cloud,
            Mock(),
            {"Good morning everyone.": b"\x00\x10" * 4800},
            SimpleNamespace(),
        )
        self.addCleanup(call.worker.close)
        session = make_session(call, load_vad())
        self.addAsyncCleanup(session.aclose)
        call.bind(session)
        output = Sink()
        session.output.audio = output
        async with asyncio.timeout(5):
            await session.start(agent=Shreyas(call), record=False)
            call.recording.attach(session.output.audio)
            await session.generate_reply(user_input="Good morning!")
        self.assertEqual(output.samples, 4800)

        self.assertEqual(len(call.recording.wav.tracks[1]), 9600)

    async def test_stereo_interrupted(self):
        rec = LiveRecording(5)
        rec.microphone(
            rtc.AudioFrame(
                data=b"\x00\x10" * 16000,
                sample_rate=16000,
                num_channels=1,
                samples_per_channel=16000,
            )
        )
        rec.queue(b"\x00\xf0" * 24000)
        rec.finished(SimpleNamespace(playback_position=0.5, interrupted=True))
        self.assertFalse(rec.pending)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertIn("Saved", rec.finish(folder))
            p = next(folder.glob("livekit-v2-*.wav"))
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
            with wave.open(str(p)) as f:
                self.assertEqual(f.getparams()[:4], (2, 2, 24000, 24000))
                samples = np.frombuffer(f.readframes(24000), dtype="<i2").reshape(-1, 2)
                self.assertGreater(samples[:, 0].mean(), 4000)
                self.assertTrue((samples[:12000, 1] == -4096).all())
                self.assertFalse(samples[12000:, 1].any())


class HangUp(unittest.IsolatedAsyncioTestCase):
    async def run_reply(self, final):
        line = "Both of you sound clear now, all the best for the session, bye!"

        def respond(req):
            body = '{"type":"response.output_text.delta","delta":"' + line + '"}'
            done = '{"type":"response.completed","response":{"status":"completed"}}'
            return httpx.Response(200, content=f"data: {body}\n\ndata: {done}\n\n".encode())

        cloud = Mini("unused", transport=httpx.MockTransport(respond))
        self.addAsyncCleanup(cloud.client.aclose)
        call = Call(
            Config(300, 45, False, model=MODEL, mini=True),
            cloud,
            Mock(),
            {line: b"\x00\x10" * 4800},
            SimpleNamespace(),
        )
        self.addCleanup(call.worker.close)
        session = make_session(call, load_vad())
        self.addAsyncCleanup(session.aclose)
        call.bind(session)
        session.output.audio = Sink()
        with (
            patch("app.agent.wrap_up", return_value=final),
            patch("app.agent.HANG_UP_DELAY", 0.01),
        ):
            async with asyncio.timeout(5):
                await session.start(agent=Shreyas(call), record=False)
                await session.generate_reply(user_input="I moved the mic closer.")
                await asyncio.sleep(0.2)
        return call

    async def test_goodbye_after_both_clear_ends_call(self):
        call = await self.run_reply(True)
        self.assertTrue(call.closing)
        self.assertTrue(call.end.is_set())

    async def test_ordinary_reply_keeps_call_open(self):
        call = await self.run_reply(False)
        self.assertFalse(call.end.is_set())
