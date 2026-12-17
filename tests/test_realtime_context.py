import json
import tempfile
import unittest
from unittest.mock import Mock

from app.live_debug import Trace
from app.realtime.context import aside, endpoint, instructions, report


class Conversation(unittest.IsolatedAsyncioTestCase):
    def test_direct_question(self):
        side = "Vidhi, please tie up your hair. Hey, stop it Hitarth, you are not helping. I have prepared my hair for... This session specially so I won't tie my hairs but "
        self.assertTrue(aside(side))
        self.assertFalse(aside(side + "Shreyasbhai, do you have any alternative for this?"))
        self.assertTrue(aside(side + "Shreyas, give me a minute."))
        self.assertTrue(aside("Vidhi, please tell Shreyas we are waiting."))
        self.assertTrue(aside("Vidhi, please wait. Shreyas, can you help? Hitarth, please check."))

    def test_context(self):
        from app.realtime.delivery import STYLE

        system = instructions(
            "persona",
            [{"role": "user", "content": "It's now near my mouth so can you check now? secret"}],
            style=STYLE,
        )
        self.assertIn("Indian colleague", system)
        self.assertNotIn("[WAIT]", system)
        self.assertIn("reported new position", system)
        self.assertNotIn("secret", system)

    def test_hybrid(self):
        self.assertTrue(endpoint("Do you have any alternative for this?", False, False))
        self.assertFalse(endpoint("Did you?", False, True))
        self.assertTrue(endpoint("Thank you. Thank you for being here.", False, False))
        self.assertFalse(endpoint("Checking...", True, False))

    def test_private_report(self):
        trace = Trace(Mock(dropped=0))
        t = trace.input()
        trace.finish(t, "sensitive data")
        with tempfile.TemporaryDirectory() as path:
            saved = report(trace, path)
            self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(saved.read_text())["outcomes"], ["other"])
