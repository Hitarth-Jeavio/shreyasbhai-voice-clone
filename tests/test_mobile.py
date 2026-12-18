import asyncio
import threading
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.mobile import Invite, RoomKeys, operator, phone

ORIGIN = "https://demo.example.ts.net:8443"
SIGNAL = "wss://demo.example.ts.net:9443"
URL = "wss://demo.example.ts.net:8443/call"


class Mobile(unittest.TestCase):
    def setUp(self):
        self.invite = Invite()
        self.keys = Mock()
        self.keys.token.side_effect = lambda room, who: who + "-only"
        self.audible = threading.Event()
        self.stopped = threading.Event()

        async def agent(room, token, ready):
            try:
                await ready.wait()
                self.audible.set()
                await asyncio.Event().wait()
            finally:
                self.stopped.set()

        self.agent = agent
        self.client = TestClient(phone(ORIGIN, SIGNAL, self.keys, self.invite, agent))
        self.addCleanup(self.client.close)

    def connect(self):
        return self.client.websocket_connect(URL, headers={"origin": ORIGIN})

    def test_reject_wrong_origin(self):
        with (
            self.assertRaises(WebSocketDisconnect),
            self.client.websocket_connect(URL, headers={"origin": "https://other.test"}),
        ):
            self.fail()
        self.keys.token.assert_not_called()

    def test_mobile_assets_only(self):
        for route in ("/", "/call.css", "/call.js"):
            r = self.client.get(route)
            self.assertEqual(r.status_code, 200)
            self.assertNotIn(self.invite.code, r.text)
        for route in ("/invite", "/.env", "/opening.wav", "/preview", "/live", "/ready"):
            self.assertEqual(self.client.get(route).status_code, 404)

    def test_ring_recording_is_optional(self):
        r = self.client.get("/ring.mp3")
        self.assertEqual((r.status_code, r.headers["content-type"]), (200, "audio/mpeg"))
        self.assertEqual(r.content, Path("app/web/ring.mp3").read_bytes())
        self.assertIn("media-src 'self'", r.headers["content-security-policy"])
        with patch("pathlib.Path.is_file", return_value=False):
            self.assertEqual(self.client.get("/ring.mp3").status_code, 404)

    def test_reject_bad_or_expired(self):
        for code in ("bad", "😀", self.invite.code):
            if code == self.invite.code:
                self.invite.expires = 0
            with self.connect() as ws:
                ws.send_text(code)
                self.assertEqual(ws.receive()["code"], 1008)
        self.keys.token.assert_not_called()

    def test_caller_disconnect_before_join(self):
        previous = self.invite.code
        with self.connect() as ws:
            ws.send_text(previous)
            self.assertEqual(ws.receive_json(), {"token": "presenter-only", "url": SIGNAL})
            ws.send_text("cancel")
            self.assertEqual(ws.receive()["code"], 1008)
        self.assertFalse(self.invite.busy)
        self.assertFalse(self.invite.claim(previous))

    def test_desktop_answer_on_this_mac(self):
        """The host Mac answers over loopback with the local LiveKit URL; the phone path is unchanged."""
        with self.client.websocket_connect(
            "ws://127.0.0.1:7861/call", headers={"origin": "http://127.0.0.1:7861"}
        ) as ws:
            ws.send_text(self.invite.code)
            self.assertEqual(
                ws.receive_json(), {"token": "presenter-only", "url": "ws://127.0.0.1:7880"}
            )
            ws.send_text("cancel")
            self.assertEqual(ws.receive()["code"], 1008)
        desktop = self.client.get("/", headers={"host": "127.0.0.1:7861"})
        self.assertIn('class="phone desktop"', desktop.text)
        self.assertIn("ws://127.0.0.1:7880", desktop.headers["content-security-policy"])
        handset = self.client.get("/")
        self.assertNotIn("desktop", handset.text)
        self.assertNotIn("ws://127.0.0.1", handset.headers["content-security-policy"])
        # A look-alike loopback origin on another port is still refused.
        with (
            self.assertRaises(WebSocketDisconnect),
            self.client.websocket_connect(URL, headers={"origin": "http://127.0.0.1:9999"}),
        ):
            self.fail()

    def test_call_lifecycle(self):
        previous = self.invite.code
        with self.connect() as ws:
            ws.send_text(previous)
            ws.receive_json()
            self.assertTrue(self.invite.busy)
            with self.connect() as other:
                other.send_text(previous)
                self.assertEqual(other.receive()["code"], 1008)
            self.assertTrue(self.invite.busy)
            ws.send_text("joined")
            self.assertFalse(self.audible.is_set())
            ws.send_text("audio")
            self.assertTrue(self.audible.wait(2))
            ws.send_text("hangup")
            self.assertEqual(ws.receive()["code"], 1000)
        self.assertTrue(self.stopped.wait(1))
        self.assertFalse(self.invite.busy)
        self.assertFalse(self.invite.claim(previous))
        self.assertEqual(
            self.keys.token.call_args_list[0].args[0], self.keys.token.call_args_list[1].args[0]
        )

    def test_time_limit(self):
        with (
            TestClient(phone(ORIGIN, SIGNAL, self.keys, self.invite, self.agent, 0.05)) as c,
            c.websocket_connect(URL, headers={"origin": ORIGIN}) as ws,
        ):
            ws.send_text(self.invite.code)
            ws.receive_json()
            ws.send_text("joined")
            self.assertEqual(ws.receive()["code"], 1000)
        self.assertFalse(self.invite.busy)

    @unittest.skipUnless(find_spec("qrcode"), "Installed by Setup")
    def test_operator(self):
        with TestClient(operator(ORIGIN, self.invite), base_url="http://127.0.0.1:7862") as c:
            self.assertEqual(c.get("/invite").content[:4], b"\x89PNG")
            self.assertIn(f'href="http://127.0.0.1:7861/#{self.invite.code}"', c.get("/").text)
            self.assertEqual(c.get("/invite", headers={"host": "other.test"}).status_code, 400)
            self.invite.claim(self.invite.code)
            self.assertEqual(c.get("/invite").status_code, 409)

    @unittest.skipUnless(find_spec("qrcode"), "Installed by Setup")
    def test_setup_code_behind_a_link(self):
        ca = "http://192.168.1.20:7863/ca.crt"
        with TestClient(
            operator(ORIGIN, self.invite, ca), base_url="http://127.0.0.1:7862"
        ) as c:
            page = c.get("/").text
            self.assertEqual(page.count("<img"), 1)  # only the call code
            self.assertIn('src="/invite"', page)
            self.assertNotIn('src="/certificate"', page)
            self.assertIn('href="/?setup=1"', page)
            opened = c.get("/?setup=1").text
            self.assertEqual(opened.count("<img"), 2)
            self.assertIn('src="/certificate"', opened)
            self.assertIn('href="/"', opened)
            self.assertEqual(c.get("/certificate").content[:4], b"\x89PNG")
        with TestClient(operator(ORIGIN, self.invite), base_url="http://127.0.0.1:7862") as c:
            plain = c.get("/").text
            self.assertNotIn("setup", plain.lower().replace("setup.command", ""))
            self.assertNotIn("<!--", plain.replace("<!--desktop-->", ""))

    @unittest.skipUnless(find_spec("livekit"), "Installed by Setup")
    def test_room_grants(self):
        import jwt

        keys = RoomKeys("sample", "a" * 48)
        token = keys.token("one-room", "presenter")
        data = jwt.decode(token, keys.secret, algorithms=["HS256"])
        self.assertEqual(data["sub"], "presenter")
        self.assertEqual(data["video"]["room"], "one-room")
        self.assertEqual(data["video"]["canPublishSources"], ["microphone"])
        self.assertFalse(data["video"]["canPublishData"])


class PhoneDiagnostics(unittest.TestCase):
    def test_validated_stats(self):
        from app.mobile import PhonePlayback

        ready = PhonePlayback()
        ready.note = Mock()
        for invalid in ["stats:secret", "stats:1:0:0:0:invalid", "stats:1:0:0:0:on\nextra"]:
            ready.report(invalid)
        ready.note.assert_not_called()
        ready.report("stats:106:1:320:9:on")
        ready.report("stats:120:1:320:9:on")
        ready.note.assert_called_once_with(
            "Phone playback", "received=106 lost=1 concealed_samples=320 jitter_ms=9 screen=on"
        )

    def test_diagnostics_opt_in(self):
        for enabled in (True, False):
            with TestClient(
                phone(ORIGIN, SIGNAL, Mock(), Mock(), Mock(), transcript=enabled)
            ) as client:
                page = client.get("/")
                self.assertIn("screen-wake-lock=(self)", page.headers["permissions-policy"])
                self.assertIn('id="wakeStatus"', page.text)
                self.assertEqual('data-diagnostics="on"' in page.text, enabled)
