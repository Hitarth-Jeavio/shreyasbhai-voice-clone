import asyncio
import json
import tempfile
import unittest
from collections import deque
from pathlib import Path
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx

from app.config import config
from app.live_debug import Turn
from app.mini import MODEL, Mini
from app.realtime.delivery import (
    FILLER_DELAY,
    FILLER_DELAY_AFTER,
    FILLERS,
    pick_filler,
    strip_filler,
)
from app.realtime.stream import stream_plan
from app.runtime import SpeechWorker
from app.speech import speech, warm
from scripts.latency_report import load, report, unexplained


class Filler(unittest.TestCase):
    def test_random_never_repeats_recent_and_skips_odd_turns(self):
        text = "Okay I moved the mic closer now"
        recent = deque(maxlen=3)
        seen = set()
        for _ in range(60):
            pick = pick_filler(text, recent)
            self.assertNotIn(pick, recent)
            recent.append(pick)
            seen.add(pick)
        self.assertEqual(seen, set(FILLERS))
        for odd in ("Hello?", "Is it Shreyas really", "Are you an AI here", "ok bye then goodbye"):
            self.assertEqual(pick_filler(odd, []), "")

    def test_only_cached_clips_are_chosen(self):
        text = "Okay I moved the mic closer now"
        self.assertEqual(pick_filler(text, [], {FILLERS[2]: b"x"}), FILLERS[2])
        self.assertEqual(pick_filler(text, [], {}), "")
        self.assertEqual(pick_filler(text, [FILLERS[2]], {FILLERS[2]: b"x"}), "")

    def test_strip_only_leading_filler(self):
        self.assertEqual(strip_filler(FILLERS[1] + " That sounds clearer."), "That sounds clearer.")
        self.assertEqual(strip_filler("That sounds clearer."), "That sounds clearer.")

    def test_config_switch(self):
        self.assertTrue(config({}).filler)
        self.assertFalse(config({"VT_FILLER": "0"}).filler)

    def test_filler_fits_take_checker_pace(self):
        for line in FILLERS:
            self.assertTrue(2 <= len(line.split()) <= 3)

    def test_slow_turns_get_the_later_cover(self):
        self.assertLess(FILLER_DELAY, FILLER_DELAY_AFTER)


class Wiring(unittest.IsolatedAsyncioTestCase):
    async def test_warm_renders_fillers_only_when_enabled(self):
        cloud = SimpleNamespace(generate=AsyncMock(return_value="Unrelated response"))
        voice = Mock()
        voice.render.return_value = b"\x01\x02" * 480
        for enabled in (True, False):
            cfg = SimpleNamespace(model=MODEL, whisper="stub", filler=enabled)
            with patch("app.speech.recognize", return_value=("", False, None)):
                _, cache = await warm(cfg, voice, cloud)
            self.assertEqual(all(f in cache for f in FILLERS), enabled)

    async def test_usage_and_acknowledgement(self):
        seen = {}

        def respond(req):
            seen["instructions"] = json.loads(req.content)["instructions"]
            body = (
                b'data: {"type":"response.output_text.delta","delta":"Sounds clearer now."}\n\n'
                b'data: {"type":"response.completed","response":{"status":"completed","usage":'
                b'{"input_tokens":1100,"input_tokens_details":{"cached_tokens":1024}}}}\n\n'
            )
            return httpx.Response(200, content=body)

        cloud = Mini("dummy", transport=httpx.MockTransport(respond))
        self.addAsyncCleanup(cloud.client.aclose)
        turn = Turn(1)
        sent, status = await stream_plan(
            MODEL,
            [{"role": "user", "content": "I moved it closer"}],
            cloud=cloud,
            trace=None,
            turn=turn,
            observations=None,
            emit=AsyncMock(return_value=True),
            acknowledge=True,
        )
        self.assertEqual((sent, status), (1, "ok"))
        self.assertEqual(turn.info, {"input_tokens": 1100, "cached_tokens": 1024})
        self.assertIn("may already have been said", seen["instructions"])

    async def test_speech_measures_wait_and_content(self):
        worker = SpeechWorker(lambda line: b"\x01\x02" * 480)
        self.addCleanup(worker.close)
        turn = Turn(1)
        turn.end = monotonic() - 1.0
        trace = SimpleNamespace(output_bytes=0, log=Mock())
        for line in (FILLERS[0], "Sounds clearer now."):
            [f async for f in speech(worker, line, trace, turn, None)]
            if line == FILLERS[0]:
                self.assertNotIn("silence→content", turn.values)
        self.assertGreaterEqual(turn.values["silence→content"], 1000)
        self.assertIn("TTS-wait", turn.values)


class Report(unittest.TestCase):
    def test_unexplained_and_outliers(self):
        fast = {"STT": 200, "first-unit": 800, "TTS": 350, "silence→output": 1360}
        slow = {"STT": 200, "first-unit": 600, "TTS": 370, "silence→output": 6700}
        self.assertEqual(unexplained(fast), 10)
        self.assertEqual(unexplained(slow), 5530)
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "livekit-v2-a.json").write_text(
                json.dumps(
                    {
                        "turns_ms": [fast, fast, slow],
                        "turns_info": [{"input_tokens": 1100, "cached_tokens": 0}, {}, {}],
                    }
                )
            )
            text = report(load(folder))
        self.assertIn("3 turns", text)
        self.assertIn("slow turn livekit-v2-a.json: unexplained 5530 ms", text)
        self.assertIn("cached in 0 of 1", text)

    def test_turn_info_default(self):
        self.assertEqual(Turn(1).info, {})


if __name__ == "__main__":
    unittest.main()


class Cover(unittest.IsolatedAsyncioTestCase):
    async def run_reply(self, model_delay, filled_last=False):
        from livekit.agents import APIConnectOptions, llm

        from app.agent import MiniModel

        call = SimpleNamespace(
            cfg=SimpleNamespace(filler=True),
            trace=None,
            transcript=None,
            obs=None,
            cloud=None,
            recent=deque(maxlen=3),
            filled_last=filled_last,
            closing=False,
            worker=SimpleNamespace(cache={f: b"x" for f in FILLERS}),
            log=lambda *a: None,
            note=lambda *a: None,
        )
        ctx = llm.ChatContext()
        ctx.add_message(role="user", content="Okay I moved the mic closer now")

        async def fake_plan(*args, emit, **kwargs):
            await asyncio.sleep(model_delay)
            await emit("Yes, that sounds clearer.")
            return 1, "ok"

        with (
            patch("app.agent.stream_plan", fake_plan),
            patch("app.agent.FILLER_DELAY", 0.05),
            patch("app.agent.FILLER_DELAY_AFTER", 0.3),
        ):
            stream = MiniModel(call).chat(chat_ctx=ctx, conn_options=APIConnectOptions(max_retry=0))
            async with asyncio.timeout(3):
                lines = [c.delta.content.strip() async for c in stream]
        return call, lines

    async def test_slow_model_gets_one_filler_first(self):
        call, lines = await self.run_reply(0.15)
        self.assertEqual(len(lines), 2)
        self.assertIn(lines[0], FILLERS)
        self.assertEqual(lines[1], "Yes, that sounds clearer.")
        self.assertEqual(list(call.recent), [lines[0]])
        self.assertTrue(call.filled_last)

    async def test_fast_model_gets_none(self):
        call, lines = await self.run_reply(0.0)
        self.assertEqual(lines, ["Yes, that sounds clearer."])
        self.assertFalse(call.filled_last)

    async def test_back_to_back_waits_longer(self):
        _, lines = await self.run_reply(0.15, filled_last=True)
        self.assertEqual(lines, ["Yes, that sounds clearer."])
