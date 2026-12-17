import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.mobile import phone


class LiveMini(unittest.IsolatedAsyncioTestCase):
    def test_disclosure(self):
        with TestClient(
            phone("x", "y", Mock(), Mock(), Mock(), use_cloud=True, transcript=True)
        ) as c:
            page = c.get("/").text
            self.assertIn("Local transcript on", page)
            self.assertIn("Text and a mic level label go to OpenAI", page)
