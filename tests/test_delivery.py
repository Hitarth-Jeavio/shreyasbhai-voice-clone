import unittest
from unittest.mock import AsyncMock

import httpx

from app.mini import MODEL, Mini
from app.realtime import delivery
from app.realtime.stream import stream_plan
from app.state import stage_state


class MiniV3(unittest.IsolatedAsyncioTestCase):
    def test_speech(self):
        self.assertEqual(delivery.spoken("Haha, good one."), "Good one.")
        self.assertTrue(delivery.pause("Just wait for minute."))
        self.assertTrue(delivery.unfinished("Actually, could you..."))
        self.assertTrue(delivery.revision("Aapka mic", ""))
        self.assertTrue(delivery.revision("I'm Shreyas.", "Are you AI?"))
        self.assertFalse(delivery.revision("Yes, I'm AI.", "Are you AI?"))

    def test_scene(self):
        history = []

        def check(text, role="user"):
            history.append({"role": role, "content": text})
            return stage_state(history, mini_mode=True)[0]

        self.assertEqual(check("Check now?")["Hitarth"], "clear")
        check("Your turn.", "assistant")
        # A denied or planned move is not a fix.
        self.assertEqual(check("I have not moved my mic.")["Vidhi"], "muffled")
        check("Right.", "assistant")
        self.assertEqual(check("I am going to move the mic.")["Vidhi"], "muffled")
        check("Okay.", "assistant")
        # Stage plot: a completed adjustment clears Vidhi at once.
        self.assertEqual(check("I moved my mic.")["Vidhi"], "clear")

    async def test_timeout(self):
        def slow(request):
            self.assertIn(b"Indian colleague", request.content)
            raise httpx.ReadTimeout("slow")

        cloud = Mini("dummy", transport=httpx.MockTransport(slow))
        self.addAsyncCleanup(cloud.client.aclose)
        emit = AsyncMock()
        result = await stream_plan(
            MODEL,
            [{"role": "user", "content": "Hello?"}],
            cloud=cloud,
            trace=None,
            turn=None,
            observations=None,
            emit=emit,
        )
        self.assertEqual(result, (0, "timeout"))
        emit.assert_not_called()
