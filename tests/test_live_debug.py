import io
import os
import unittest
from threading import Event
from unittest.mock import patch

from app.live_debug import Console, Trace, enabled, excerpt


class Sink:
    dropped = 0

    def __init__(self):
        self.lines = []

    def emit(self, tag, msg, start=None):
        self.lines.append((tag, msg))

    def text(self):
        return "\n".join(f"{tag} {msg}" for tag, msg in self.lines)


class Debug(unittest.IsolatedAsyncioTestCase):
    def test_privacy(self):
        with patch.dict(os.environ, LIVE_DEBUG="false", LIVE_DEBUG_TEXT="true"):
            self.assertFalse(enabled())
            for value in (
                "sk-proj-example",
                "Bearer example",
                "https://demo.invalid/#secret",
                "\033[2J",
                "A" * 60,
                "password is blue",
            ):
                self.assertNotIn(value, excerpt(value))
            self.assertEqual(excerpt("How are you?"), "How are you?")
        with patch.dict(os.environ, LIVE_DEBUG_TEXT="false"):
            self.assertNotIn("Hi", excerpt("Hi"))

    def test_slow_terminal(self):
        gate = Event()

        class Slow(io.StringIO):
            def write(self, text):
                gate.wait(2)
                return super().write(text)

        output = Slow()
        writer = Console(output)
        try:
            for _ in range(600):
                writer.emit("VAD", "sample")
            self.assertGreater(writer.dropped, 0)
        finally:
            gate.set()
            writer.close()
        self.assertRegex(output.getvalue(), r"\d\d:\d\d:\d\d\.\d{3} \+\d+ms")
        self.assertNotIn("\033", output.getvalue())

    def test_barge_keeps_input_separate(self):
        sink = Sink()
        trace = Trace(sink)
        trace.reply = trace.greeting
        trace.play()
        trace.vad_start(0.91, None)
        trace.interrupt(4)
        trace.stop()
        trace.vad_stop(0.08, None)
        t = trace.commit()
        self.assertFalse(t.done)
        self.assertEqual(trace.barges, 1)
        trace.finish(t, "pause")
        trace.close()
        self.assertIn("reset→stop", sink.text())
        self.assertEqual(sink.text().count("SUMMARY T01"), 1)
