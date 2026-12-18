"""Opt-in terminal telemetry. Only the consumer thread touches the terminal."""

import atexit
import logging
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from queue import Full, Queue
from statistics import median
from threading import Thread
from time import monotonic, time

from app.codec_logs import codec_warnings

COLORS = {
    "SESSION": 96,
    "TRANSPORT": 36,
    "AUDIO": 36,
    "VAD": 93,
    "STT": 33,
    "TURN": 95,
    "CONTEXT": 95,
    "INFO": 37,
    "LLM": 94,
    "TTS": 32,
    "PLAYBACK": 92,
    "BARGE-IN": 91,
    "INTERRUPT": 91,
    "WARN": 91,
    "ERROR": 91,
    "STATE": 97,
    "SUMMARY": 96,
}
_console = None


def enabled():
    return os.getenv("LIVE_DEBUG", "").lower() in ("1", "true", "yes", "on")


def excerpt(text):
    """Hide suspect lines entirely. Never pass prompts, HTTP bodies or exceptions."""
    if os.getenv("LIVE_DEBUG_TEXT", "true").lower() in ("0", "false", "no", "off"):
        return f"[{len(text)} characters]"
    if re.search(
        r"(?i)(?:\b(?:key|token|password|secret|bearer|credential|passcode|authorization|pin|api|private)\b|sk[-_ ]|https?[: ]|www\.|@|[0-9]{3}|[\w+=/-]{20}|[\x00-\x1f\x7f-\x9f])",
        text,
    ):
        return "[sensitive or non-speech text hidden]"
    return " ".join(text.split())[:180]


class Console:
    def __init__(self, stream):
        self.stream = stream
        self.color = stream.isatty() and "NO_COLOR" not in os.environ
        self.queue = Queue(maxsize=512)
        self.dropped = 0
        self.start = monotonic()
        self.thread = Thread(target=self._write, daemon=True, name="voice-trace")
        self.thread.start()

    def emit(self, tag, message, start=None):
        try:
            self.queue.put_nowait(
                (time(), monotonic() - (self.start if start is None else start), tag, message)
            )
        except Full:
            self.dropped += 1

    def _write(self):
        while (item := self.queue.get()) is not None:
            wall, elapsed, tag, message = item
            stamp = datetime.fromtimestamp(wall).strftime("%H:%M:%S.%f")[:-3]
            label = f"[{tag}]".ljust(12)
            if self.color:
                label = f"\033[{COLORS.get(tag, 37)}m{label}\033[0m"
            try:
                print(
                    f"{stamp} +{elapsed * 1000:07.0f}ms {label} {message}",
                    file=self.stream,
                    flush=True,
                )
            except (OSError, ValueError):
                return

    def close(self):
        try:
            self.queue.put(None, timeout=0.3)
        except Full:
            return
        self.thread.join(timeout=1)


def console():
    global _console
    if _console is None:
        _console = Console(sys.stdout)
        atexit.register(_console.close)
    return _console


def startup(tag, message):
    if enabled():
        console().emit(tag, message)


def configure():
    logging.getLogger("livekit").addFilter(codec_warnings)
    if enabled():
        for name in ("httpx", "httpcore", "websockets", "livekit", "uvicorn", "openai"):
            logging.getLogger(name).setLevel(logging.WARNING)
        startup(
            "SESSION", "Live debug active · host clock starts here · call clock resets at pairing"
        )


def duration(begin, end=None):
    if begin is None:
        return "n/a"
    return f"{((monotonic() if end is None else end) - begin) * 1000:.0f}ms"


@dataclass
class Turn:
    number: int
    values: dict = field(default_factory=dict)
    end: float | None = None
    overlap: float | None = None
    interrupted: float | None = None
    done: bool = False
    quiet: float | None = None
    overlap_input: bool = False
    outcome: str = "pending"
    # Non-timing facts such as token counts. Saved beside the timings.
    info: dict = field(default_factory=dict)

    def measure(self, name, begin, end=None):
        if begin is not None:
            self.values[name] = ((monotonic() if end is None else end) - begin) * 1000


class Trace:
    """One per call. Keep user input separate from output still being interrupted."""

    def __init__(self, sink=None):
        self.sink = sink or console()
        self.start = monotonic()
        self.dropped = self.sink.dropped
        self.codec_start = codec_warnings.suppressed
        self.state = "IDLE"
        self.pending = None
        self.reply = None
        self.playing = None
        self.turns = []
        self.greeting = Turn(0)
        self.phone_stats = None
        self.probe_samples = []
        self.requests = self.barges = self.signals = self.gaps = self.frames = 0
        self.input_bytes = 0
        self.output_bytes = 0
        self.closed = False
        self.log("SESSION", "Call trace started · IDLE · elapsed times use the Mac clock")
        self.log(
            "INFO",
            "Unavailable: physical speech onset/end, phone speaker timing and interim STT. First text timing requires streaming. No tools configured.",
        )
        self.log(
            "INFO", "Speaking = Mac transport event. VAD→output is a proxy, not handset latency."
        )

    def log(self, tag, message, t=None):
        prefix = f"T{t.number:02d} · " if t else ""
        self.sink.emit(tag, prefix + message, self.start)

    def transition(self, state):
        if state != self.state:
            self.log("STATE", f"{self.state} → {state}")
            self.state = state

    def input(self):
        if self.pending is None:
            self.pending = Turn(len(self.turns) + 1)
            self.turns.append(self.pending)
            self.log("TURN", f"────────── Input {len(self.turns)} ──────────")
        return self.pending

    def vad_start(self, score, candidate):
        now = monotonic()
        t = self.input()
        if t.end is not None:
            self.log("TURN", "Speech resumed before commit · turn stays open", t)
        t.end = None
        self.log(
            "VAD",
            f"Speech confirmed · last window score {score:.3f} · candidate→confirmation {duration(candidate, now)}",
            t,
        )
        t.measure("VAD", candidate, now)
        if self.playing:
            t.overlap_input = True
            self.barges += 1
            self.playing.measure("candidate→overlap", candidate, now)
            self.playing.overlap = now
            self.log(
                "BARGE-IN",
                f"Speech overlaps T{self.playing.number:02d} Mac output · awaiting interruption signal",
                t,
            )
        else:
            self.transition("LISTENING")

    def vad_stop(self, score, quiet):
        t = self.input()
        t.end = monotonic()
        t.quiet = quiet
        self.log(
            "VAD",
            f"Silence confirmed · last score {score:.3f} · quiet candidate→confirmation {duration(quiet, t.end)}",
            t,
        )
        self.log(
            "TURN",
            "Silence alone does not commit · resume window and final transcript can overlap",
            t,
        )

    def commit(self):
        t = self.input()
        self.pending = None
        if self.reply and not self.reply.done and self.reply is not self.playing:
            self.finish(self.reply, "superseded")
        self.reply = t
        self.log("TURN", "Context delivered to planner · checking pause and aside rules", t)
        self.transition("THINKING")
        return t

    def interrupt(self, depth):
        self.signals += 1
        t = self.playing or self.reply
        if not t or t.done:
            self.log("INTERRUPT", "Pipecat reset signal · no active Mac response observed")
            return
        t.interrupted = monotonic()
        if t.overlap is not None:
            t.measure("overlap→reset", t.overlap, t.interrupted)
            self.log(
                "BARGE-IN",
                f"Interruption signal reached TTS {duration(t.overlap, t.interrupted)} after confirmed overlap",
                t,
            )
        self.log(
            "INTERRUPT",
            f"Speech worker epoch invalidated · {depth} queued packets at reset · stale packets rejected",
            t,
        )
        self.transition("INTERRUPTED")
        if not self.playing:
            self.finish(t, "reset before output")
            self.transition("LISTENING")

    def play(self):
        t = self.reply
        if not t or t.done:
            self.log("PLAYBACK", "Output start without matched reply · timing unavailable")
            return
        self.playing = t
        t.measure("silence→output", t.end)
        if getattr(self, "mini", False):
            t.measure("quiet→output", t.quiet)
        self.log(
            "PLAYBACK", f"Mac transport speaking · confirmed silence→output {duration(t.end)}", t
        )
        self.transition("SPEAKING")

    def stop(self):
        t = self.playing
        self.playing = None
        if not t:
            self.log("PLAYBACK", "Mac output stopped · no matched start")
            return
        t.measure("reset→stop", t.interrupted)
        self.log(
            "PLAYBACK",
            f"Mac transport stopped · reset→stop {duration(t.interrupted)} · phone drain unknown",
            t,
        )
        self.finish(t, "interrupted" if t.interrupted is not None else "output stopped")
        self.transition("LISTENING" if self.pending or self.reply is t else "THINKING")

    def finish(self, t, why):
        if not t or t.done:
            return
        t.done = True
        t.outcome = why
        if t.overlap_input and why.startswith("empty segment") and getattr(self, "mini", False):
            self.log(
                "BARGE-IN", "Overlap had no recognized words · possible noise or short speech", t
            )
        fields = " · ".join(f"{k} {v:.0f}ms" for k, v in t.values.items())
        self.log("SUMMARY", f"{why} · {fields or 'no completed measurements'}", t)
        if not self.playing and self.reply is t:
            self.transition("LISTENING")

    def gap(self, ms):
        self.gaps += 1
        if self.gaps <= 2:
            self.log(
                "WARN", f"Mac packet deadline missed by {ms}ms · check synthesis or scheduling"
            )

    def close(self):
        if self.closed:
            return
        self.closed = True
        for t in (self.playing, self.reply, self.pending):
            self.finish(t, "session ended")
        self.transition("IDLE")
        self.log(
            "SESSION",
            f"End · {duration(self.start)} · {len(self.turns)} inputs · {self.requests} model requests · {self.barges} overlaps · {self.signals} resets · {self.gaps} packet gaps",
        )
        self.log(
            "AUDIO",
            f"{self.frames} incoming frames · {self.input_bytes / 32000:.2f}s input PCM · {self.output_bytes / 48000:.2f}s emitted PCM · dropped trace events {self.sink.dropped - self.dropped}",
        )
        if codec_warnings.suppressed > self.codec_start:
            self.log(
                "SUMMARY",
                f"Repeated WebRTC codec warnings suppressed: {codec_warnings.suppressed - self.codec_start}",
            )
        if self.probe_samples:
            self.log(
                "SUMMARY",
                f"Phone track overlap → remote quiet median {median(self.probe_samples):.0f}ms (n={len(self.probe_samples)}) · acoustic timing unknown",
            )
        if self.phone_stats:
            self.log("PLAYBACK", "Last browser counters · " + self.phone_stats)
        else:
            self.log(
                "PLAYBACK", "No browser counters received · physical playback timing unavailable"
            )
        summary = []
        for key in (
            "VAD",
            "turn",
            "STT",
            "LLM",
            "TTS",
            "silence→output",
            "candidate→overlap",
            "overlap→reset",
            "reset→stop",
            "first-delta",
            "first-unit",
        ):
            group = (
                [self.greeting, *self.turns]
                if key in ("candidate→overlap", "overlap→reset", "reset→stop")
                else self.turns
            )
            values = [t.values[key] for t in group if key in t.values]
            if not values and key.startswith("first-"):
                continue
            label = f"{median(values):.0f}ms (n={len(values)})" if values else "n/a"
            summary.append(f"{key} {label}")
        for i in range(0, len(summary), 3):
            self.log("SUMMARY", "Medians · " + " · ".join(summary[i : i + 3]))


def observe_stream(trace, stream):
    """Runs in the existing speech worker. No cross-thread mutations of turn data."""

    def observed(text, stop):
        turn = trace.reply
        started = monotonic()
        count = 0
        for block in stream(text, stop):
            if count == 0:
                trace.log(
                    "TTS",
                    f"First Qwen block available to host after {duration(started)} · packetizer can start",
                    turn,
                )
            count += 1
            yield block
        trace.log(
            "TTS",
            f"Qwen producer {'stopped' if stop.is_set() else 'finished'} after {duration(started)} · {count} blocks · queued output may remain",
            turn,
        )

    return observed
