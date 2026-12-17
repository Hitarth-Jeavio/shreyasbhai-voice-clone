"""Local rehearsal audio. Buffer bounded PCM only, then write off the event loop."""

import os
import tempfile
import wave
from pathlib import Path
from time import monotonic

import numpy as np


class Recording:
    def __init__(self, seconds):
        self.start = monotonic()
        self.limit = seconds + 2
        self.tracks = [bytearray(), bytearray()]
        self.dropped = 0

    def add(self, channel, frame):
        self.add_pcm(channel, frame.audio, frame.sample_rate, frame.num_channels)

    def add_pcm(self, channel, data, sample_rate, num_channels):
        rate = (16000, 24000)[channel]
        if num_channels != 1 or sample_rate != rate or len(data) % 2:
            self.dropped += 1
            return
        track = self.tracks[channel]
        # Preserve gaps between bursts without inserting silence for normal jitter.
        offset = max(0, round((monotonic() - self.start) * rate) * 2 - len(data))
        if offset - len(track) < rate * 2 * 0.08:
            offset = len(track)
        if offset + len(data) > rate * 2 * self.limit:
            self.dropped += 1
            return
        track.extend(bytes(offset - len(track)))
        track.extend(data)

    def save(self, folder=Path("recordings"), *, prefix="rehearsal-", resample=None):
        folder.mkdir(mode=0o700, exist_ok=True)
        left, right = (np.frombuffer(t, dtype="<i2") for t in self.tracks)
        if not (left.size or right.size):
            return None
        if left.size:
            if resample is None:
                from app.call_recording import resample
            left = resample(left, 16000, 24000)
        with tempfile.NamedTemporaryFile(
            dir=folder, prefix=prefix, suffix=".part", delete=False
        ) as tmp:
            path = Path(tmp.name)
            try:
                with wave.open(tmp, "wb") as out:
                    out.setparams((2, 2, 24000, 0, "NONE", ""))
                    total = max(left.size, right.size)
                    for i in range(0, total, 24000):
                        block = np.zeros((min(total - i, 24000), 2), dtype="<i2")
                        for ch, track in enumerate((left, right)):
                            piece = track[i : i + 24000]
                            block[: len(piece), ch] = piece
                        out.writeframesraw(block.tobytes())
                tmp.flush()
                os.replace(path, path.with_suffix(".wav"))
            finally:
                path.unlink(missing_ok=True)
        return path.with_suffix(".wav")
