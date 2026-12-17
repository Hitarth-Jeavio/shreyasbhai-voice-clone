import unittest
from time import monotonic

import numpy as np

from app.dialogue import clean, yield_floor
from app.mic import measure
from app.state import Observations


def user(text):
    return {"role": "user", "content": text}


class Quality(unittest.IsolatedAsyncioTestCase):
    def test_levels(self):
        tone = np.sin(np.arange(8000) * 2 * np.pi * 200 / 16000).astype(np.float32)
        self.assertEqual(measure(tone * 0.002), "low")
        self.assertEqual(measure(np.r_[tone * 0.15, np.zeros(6000)]), "usable")
        self.assertEqual(measure(np.clip(tone * 1.5, -1, 1)), "peaks")
        self.assertIsNone(measure(tone[:100]))
        self.assertIsNone(measure(tone * 0))

    def test_spoken_timing(self):
        self.assertEqual(clean("Okay; try once more."), "Okay. try once more.")
        self.assertEqual(clean("[laughs] Nice one!"), "Nice one!")
        self.assertEqual(clean("Testing: one, two."), "Testing, one, two.")
        self.assertEqual(clean("Meet at 2:30."), "Meet at 2:30.")

    def test_listening(self):
        for text in (
            "Just a minute.",
            "Hey Vidhi, please move that.",
            "Okay, uh...",
            "Ok, attendees can you comment on the sound?",
            "Please be quiet.",
            "Hey Vidhi, can you ask Shreyas for help?",
            "Shreyas, give us a minute.",
        ):
            self.assertTrue(yield_floor(text), text)
        for text in (
            "Shreyasbhai, what now?",
            "Vidhi here. How's my level?",
            "I'm adjusting it, can you check?",
        ):
            self.assertFalse(yield_floor(text), text)

    def test_freshness(self):
        self.assertNotIn("recent_phone_input", Observations(monotonic() - 5, "low").snapshot())
        self.assertNotIn("recent_phone_input", Observations(level="low").snapshot())


class Handout(unittest.TestCase):
    def test_exports_match_runtime(self):
        from pathlib import Path

        from app.skit import PERSONA
        from scripts.export_prompts import render

        exact = Path("docs/PROMPTS.md").read_text()
        review = Path("docs/PROMPTS-REVIEW.md").read_text()
        self.assertEqual(exact, render())
        self.assertIn(PERSONA, exact)
        self.assertEqual(review, render(True))
        for word in ("hitarth", "vidhi", "shreyas", "/users/", "sk-", "transcripts/"):
            self.assertNotIn(word, review.lower())


class Prompt(unittest.TestCase):
    def test_level_and_limits_reach_prompt(self):
        from time import monotonic

        from app.mic import READINGS
        from app.planning import conversation_messages
        from app.state import Observations

        prompt = conversation_messages(
            [{"role": "user", "content": "Check now?"}],
            observations=Observations(monotonic(), "usable"),
            mini_mode=True,
        )[0]["content"]
        self.assertIn(READINGS["usable"], prompt)
        self.assertIn("No camera", prompt)
