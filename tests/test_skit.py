import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.mobile import phone


class Stage(unittest.TestCase):
    def test_phone(self):
        with TestClient(phone("x", "y", Mock(), Mock(), Mock())) as c:
            html = c.get("/").text
            self.assertIn("<h1>Shreyasbhai</h1>", html)
            self.assertIn("<span>Ring</span>", html)
            self.assertIn("AI voice clone", html)
            self.assertNotIn("Local transcript on", html)
