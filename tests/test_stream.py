import json
import logging
import unittest
from unittest.mock import AsyncMock, Mock

import httpx
from fastapi.testclient import TestClient

from app.codec_logs import CodecWarnings
from app.config import Config
from app.mini import MODEL, Mini
from app.mobile import phone
from app.realtime.stream import split_clause, stream_plan


def delta(text):
    return (
        "data: " + json.dumps({"type": "response.output_text.delta", "delta": text}) + "\n\n"
    ).encode()


DONE = b'data: {"type":"response.completed","response":{"status":"completed"}}\n\n'


class Lab(unittest.IsolatedAsyncioTestCase):
    def test_isolation(self):
        self.assertEqual(Config(300, 45, False).mini, False)
        for phase in (False, True):
            with TestClient(phone("x", "y", Mock(), Mock(), Mock(), use_cloud=phase)) as client:
                self.assertEqual(
                    "function createTrialProbe" in client.get("/call.js").text, bool(phase)
                )

    def test_warnings(self):
        f = CodecWarnings()

        def record(message):
            return logging.LogRecord("livekit", logging.WARNING, "", 0, message, (), None)

        duplicate = record("libwebrtc codec in use")
        self.assertTrue(f.filter(duplicate))
        self.assertFalse(f.filter(duplicate))
        for _ in range(2):
            self.assertTrue(f.filter(record("libwebrtc codec failed")))
            self.assertTrue(f.filter(record("libwebrtc disconnected")))

    def test_boundary(self):
        self.assertEqual(
            split_clause("Please say hi to Dr. Shah from all of us. Next")[0],
            "Please say hi to Dr. Shah from all of us.",
        )
        self.assertIsNone(split_clause("I think so.")[0])

    def test_short_sentences_join_the_next(self):
        # Qwen restarts intonation per unit, so a short opener waits for the next sentence.
        self.assertIsNone(split_clause("Okay, great. Now")[0])
        self.assertEqual(
            split_clause("Okay, great. Hitarth, you sound clear on Zoom now. Vidhi")[0],
            "Okay, great. Hitarth, you sound clear on Zoom now.",
        )

    async def call(self, transport, emit):
        cloud = Mini("dummy", transport=httpx.MockTransport(transport))
        self.addAsyncCleanup(cloud.client.aclose)
        return await stream_plan(
            MODEL,
            [{"role": "user", "content": "Help?"}],
            cloud=cloud,
            trace=None,
            turn=None,
            observations=None,
            emit=emit,
        )

    async def test_early_dispatch(self):
        emit = AsyncMock(return_value=True)

        class Stream(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield delta("Try moving the clip a little lower for me. N")
                emit.assert_awaited_once_with("Try moving the clip a little lower for me.")
                yield delta("ow speak again.")
                yield DONE

        def respond(req):
            payload = json.loads(req.content)
            self.assertTrue(payload["stream"])
            self.assertFalse(payload["store"])
            return httpx.Response(200, stream=Stream())

        self.assertEqual(await self.call(respond, emit), (2, "ok"))
        self.assertEqual(emit.await_args.args[0], "Now speak again.")

    async def test_late_rejection_does_not_repeat(self):
        emit = AsyncMock(return_value=True)
        respond = Mock(
            return_value=httpx.Response(
                200,
                content=delta("Try moving the clip a little lower for me. I'm the real Shreyas.")
                + DONE,
            )
        )
        self.assertEqual(await self.call(respond, emit), (1, "rejected clause"))
        respond.assert_called_once()
        emit.assert_awaited_once_with("Try moving the clip a little lower for me.")

    async def test_broken_stream(self):
        emit = AsyncMock(return_value=True)
        result = await self.call(
            lambda _: httpx.Response(200, content=delta("Incomplete thought")), emit
        )
        self.assertEqual(result, (0, "incomplete stream"))
        emit.assert_not_awaited()

    async def test_stale(self):
        emit = AsyncMock(return_value=False)
        result = await self.call(
            lambda _: httpx.Response(
                200, content=delta("Please move the clip a little lower for me. More.") + DONE
            ),
            emit,
        )
        self.assertEqual(result, (0, "stale"))
        emit.assert_awaited_once()
