import unittest

from app.dialogue import clean, correction, names, unsupported_recall
from app.skit import GREETING
from app.state import Observations, context_view


def caller(text):
    return {"role": "user", "content": text}


class Persona(unittest.TestCase):
    def test_name(self):
        self.assertIn("Shreyas from IT", GREETING)
        self.assertNotIn("AI", GREETING)
        self.assertNotIn("assistant", GREETING.lower())
        self.assertEqual(clean("Shreyas: I'm Shreyasbhai."), "I'm Shreyas.")
        self.assertEqual(names("Hey Shreyasbhai"), "Hey Shreyasbhai")

    def test_uncertainty_and_handoff(self):
        turns = [caller("Over to Vidhi."), caller("Testing.")]
        info, _ = context_view(turns, Observations())
        self.assertIn('"possible_handoff_to": "Vidhi"', info)
        self.assertIn('"speaker": "unknown"', info)
        turns[-1] = caller("It's Hitarth.")
        self.assertIn('"self_identified": "Hitarth"', context_view(turns, Observations())[0])
        self.assertNotIn("self_identified", context_view(turns, Observations(uncertain=True))[0])

    def test_no_forced_topic(self):
        self.assertEqual(names("Two hares near the microphone."), "Two hares near the microphone.")
        self.assertNotIn(
            "hair", context_view([caller("Vidhi here. What's for lunch?")], Observations())[0]
        )
        self.assertEqual(clean("*chuckles* That was *really* close…"), "That was really close...")

    def test_zoom_requires_evidence(self):
        history = [caller("Zoom is clear."), caller("Actually Zoom is still muffled.")]
        self.assertTrue(correction("Zoom is clear.", history))
        self.assertFalse(correction("Zoom is clear.", history[:1]))
        self.assertFalse(correction("If Zoom is clear, that works.", history))
        self.assertFalse(correction("I can see why that's frustrating.", history))

    def test_no_unsolicited_assistant_intro(self):
        for line in (
            "As an AI assistant, I can't check.",
            "I'm your virtual assistant.",
            "I'm here to assist you.",
            "I'm an AI playing Shreyas.",
        ):
            self.assertTrue(correction(line, [caller("Should I move the mic?")]))
        for query in ("Are you AI?", "Is this the real Shreyas?", "Whose voice is that?"):
            self.assertFalse(correction("I'm an AI playing Shreyas.", [caller(query)]))
        self.assertFalse(
            correction("AI agents can take calls.", [caller("What's today's talk about?")])
        )

    def test_persona_independent_of_test_recording(self):
        from app.dialogue import IDENTITY, ROLE
        from app.skit import SYSTEM

        for prompt in (SYSTEM, IDENTITY, ROLE):
            for phrase in (
                "Hitarth's voice",
                "Hitarth's authorized voice",
                "AI playing",
                "AI performance",
            ):
                self.assertNotIn(phrase, prompt)

    def test_identity(self):
        for line in ("I'm the real Shreyas.", "I'm not an AI.", "I'm a human."):
            self.assertTrue(correction(line, []))
        self.assertFalse(correction("I'm an AI playing Shreyas.", []))

    def test_actual_topic_is_allowed(self):
        self.assertFalse(
            unsupported_recall(
                "You mentioned intonation models.", [caller("Let's talk about intonation models.")]
            )
        )
