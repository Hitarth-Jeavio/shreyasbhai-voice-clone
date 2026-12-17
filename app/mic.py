"""Signal indicators from the current 16 kHz Whisper input. No audio retention."""

import numpy as np

READINGS = {
    "low": "Call mic level is low in this speech sample.",
    "usable": "Call mic speech level is in a usable range in this sample.",
    "peaks": "Call input has repeated near-full-scale peaks. Possible clipping.",
}


def measure(samples):
    # Use the louder speech frames so the trailing VAD silence doesn't skew the level.
    width = 320
    count = samples.size // width
    if count < 10:
        return None
    frames = samples[: count * width].reshape(count, width)
    power = np.mean(np.square(frames), axis=1)
    if not np.isfinite(power).all() or np.count_nonzero(power > 1e-9) < 5:
        return None
    hot = np.count_nonzero(np.abs(frames) >= 0.995, axis=1)
    if np.count_nonzero(hot >= 3) >= 2:
        return "peaks"
    speech = power[power > 1e-9]
    return "low" if np.percentile(speech, 85) < 10 ** (-38 / 10) else "usable"
