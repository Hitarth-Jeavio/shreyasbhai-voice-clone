import subprocess
import sys
import unittest
from threading import Event
from unittest.mock import patch

from app.voice import load_voice

STUB = """
import os, socket, sys
from app.qwen import serve
assert os.environ["HF_HUB_OFFLINE"] == "1"
class Fake:
    def stream(self, text, stop):
        yield text.encode()
        yield b"tail"
try:
    serve(socket.socket(fileno=int(sys.argv[1])), Fake())
except EOFError:
    pass
"""


class LiveQwenTest(unittest.TestCase):
    def test_child_stream_interrupt_reuse(self):
        spawn = subprocess.Popen

        def fake(args, **opts):
            self.assertEqual(args[:3], [".venv-qwen/bin/python", "-m", "app.qwen"])
            return spawn([sys.executable, "-c", STUB, args[-1]], **opts)

        with patch("app.qwen.subprocess.Popen", fake):
            voice = load_voice()
        try:
            stop = Event()
            it = voice.stream("turn", stop)
            self.assertEqual(next(it), b"turn")
            stop.set()
            self.assertEqual(list(it), [])
            self.assertEqual(voice.render("next"), b"nexttail")
        finally:
            voice.close()
        self.assertEqual(voice.proc.poll(), 0)

    def test_runaway_clip_stopped_then_retried(self):
        from app.qwen import LiveQwen

        voice = object.__new__(LiveQwen)
        stops = []

        def stream(text, stop):
            stops.append(stop)
            yield b"x" * 400000 if len(stops) == 1 else b"ok"

        voice.stream = stream
        self.assertEqual(voice.render("hello"), b"ok")
        self.assertTrue(stops[0].is_set())
        self.assertFalse(stops[1].is_set())
