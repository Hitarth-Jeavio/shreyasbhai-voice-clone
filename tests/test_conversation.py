import unittest

from app.planning import conversation_messages
from app.state import Observations


def user(text):
    return {"role": "user", "content": text}


class Conversation(unittest.IsolatedAsyncioTestCase):
    def test_outbound(self):
        prompt = conversation_messages(
            [user("Hello")], observations=Observations(greeting="interrupted")
        )[0]["content"]
        self.assertIn("calling Hitarth and Vidhi", prompt)
        self.assertIn("interrupted", prompt)

    def test_preserve_reports_without_reinterpreting(self):
        h = [
            user("Your phone voice is fine."),
            user("Zoom still can't hear us."),
            user("I registered, can you check now?"),
        ]
        m = conversation_messages(h)
        self.assertEqual(m[1:], h)
        self.assertNotIn("adjustment", m[0]["content"])
        self.assertNotIn("registered", m[0]["content"])

    def test_memory_beyond_window(self):
        first = [
            user("Vidhi here. I adjusted my mic."),
            user("I won't tie my hair."),
            user("Zoom says both are clear now."),
        ]
        m = conversation_messages(first + [user("Okay.")] * 21 + [user("Back to the sound.")])
        self.assertLessEqual(len(m), 21)
        self.assertEqual(m[1:4], first)
        self.assertNotIn("tie my hair", m[0]["content"])
        self.assertNotIn(
            "earlier_introduction", conversation_messages([user("Okay.")])[0]["content"]
        )
