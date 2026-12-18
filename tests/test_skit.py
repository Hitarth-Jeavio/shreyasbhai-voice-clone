import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.mobile import phone


class Stage(unittest.TestCase):
    def test_phone(self):
        with TestClient(phone("x", "y", Mock(), Mock(), Mock())) as c:
            html = c.get("/").text
            self.assertIn("<h1>Shreyas</h1>", html)
            self.assertIn("<title>Shreyas</title>", html)
            self.assertIn("<span>Ring</span>", html)
            self.assertIn("<span>Speaker</span>", html)
            # Nothing but the caller name and the phone controls faces the audience.
            for hidden in (
                "AI voice clone",
                "IT support",
                "Local transcript",
                "recorded locally",
                "Shreyasbhai",
                "Stage ready",
                "OpenAI",
            ):
                self.assertNotIn(hidden, html)
