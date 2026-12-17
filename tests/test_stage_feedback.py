import unittest

from app.dialogue import clean, yield_floor
from app.state import stage_state, stage_update


def turns(*lines):
    return [{"role": "user", "content": line} for line in lines]


class StageFeedback(unittest.IsolatedAsyncioTestCase):
    def test_story(self):
        h = turns("Let me check my microphone.", "I am adjusted a little bit, just wait a minute.")
        self.assertEqual(stage_update(h)["Hitarth"], "muffled")
        h += turns("Yeah, I have adjusted it. Can you check it now?", "Can you check now?")
        self.assertEqual(stage_update(h), {"Hitarth": "clear", "Vidhi": "muffled"})
        h += turns("Vidhi here. Testing, testing!", "No way I'm tying my hair up.")
        self.assertEqual(stage_update(h)["Vidhi"], "muffled")
        h += turns("How about now?")
        self.assertEqual(stage_update(h)["Vidhi"], "clear")
        self.assertEqual(stage_update([])["Vidhi"], "muffled")

    def test_status_is_not_another_test(self):
        h = turns(
            "Is Vidhi's audio muffled?", "Is Vidhi's voice clear?", "Wait, can you check now?"
        )
        self.assertEqual(stage_update(h)["Vidhi"], "muffled")
        self.assertEqual(stage_update(h + turns("Testing, testing!"))["Vidhi"], "clear")

    def test_handoff_and_adjustment(self):
        h = turns("Can you check it now? I have registered it.")
        self.assertEqual(stage_state(h)[1], "Vidhi")
        h += turns(
            "Ah, Vidhi, Vidhi, can you check it?",
            "My microphone is covered by my hair.",
            "I won't tie my hair.",
        )
        self.assertTrue(yield_floor(h[1]["content"]))
        self.assertEqual(stage_update(h)["Vidhi"], "muffled")
        for report in (
            "I have adjusted my mic a bit. Can you check it now?",
            "Hitarth here. Vidhi has adjusted her mic. Can you check it now?",
            "It's not covered by my hair now.",
        ):
            self.assertEqual(
                stage_state(h + turns(report)), ({"Hitarth": "clear", "Vidhi": "clear"}, None)
            )
        self.assertEqual(
            stage_update(h + turns("Can you check now?", "Can you check now?"))["Vidhi"], "muffled"
        )

    def test_pauses_and_delivery(self):
        for line in (
            "I'm adjusting it, just give me a minute.",
            "Shreyasbhai, just wait for a minute.",
            "Just give me a minute, Shreyasbhai.",
        ):
            self.assertTrue(yield_floor(line))
        self.assertFalse(yield_floor("Thanks for waiting, can you check it now?"))
        self.assertEqual(clean("Latest update, both are clear."), "Both are clear.")
        self.assertEqual(
            clean("The latest attendee update says both are clear."), "Both are clear."
        )
