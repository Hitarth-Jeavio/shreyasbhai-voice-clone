"""Private stereo WAV with agent audio limited to LiveKit's reported playout."""

import wave
from pathlib import Path
from time import monotonic

import numpy as np

from app.recording import Recording


def resample(samples, source, target):
    from scipy.signal import resample_poly

    pcm = resample_poly(samples.astype(np.float32), target, source)
    return np.rint(pcm).clip(-32768, 32767).astype("<i2")


class LiveRecording:
    def __init__(self, seconds):
        self.wav = Recording(seconds)
        self.pending = bytearray()
        self.playing_since = None

    def microphone(self, frame):
        self.wav.add_pcm(0, bytes(frame.data), frame.sample_rate, frame.num_channels)

    def queue(self, pcm):
        if len(self.pending) + len(pcm) <= self.wav.limit * 48000:
            self.pending.extend(pcm)
        else:
            self.wav.dropped += 1

    def attach(self, output):
        output.on("playback_started", self.started)
        output.on("playback_finished", self.finished)

    def started(self, event):
        self.playing_since = monotonic()

    def finished(self, event):
        self.commit(event.playback_position)

    def commit(self, seconds):
        n = max(0, round(seconds * 24000)) * 2
        if n and self.pending:
            self.wav.add_pcm(1, self.pending[:n], 24000, 1)
        self.pending.clear()
        self.playing_since = None

    def finish(self, folder=Path("recordings")):
        # An abrupt disconnect can preempt the SDK's final playback event.
        estimate = self.playing_since is not None and bool(self.pending)
        if estimate:
            self.commit(monotonic() - self.playing_since)
        try:
            path = self.wav.save(folder, prefix="livekit-v2-", resample=resample)
        except (OSError, ValueError, RuntimeError, wave.Error) as exc:
            return f"Recording failed ({type(exc).__name__})"
        if path is None:
            return "No audio received"
        suffix = " · last playback length estimated" if estimate else ""
        return f"Saved {path} · dropped frames {self.wav.dropped}{suffix}"
