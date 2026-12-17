"""Pre-rendered clips: retry takes with dead air, wrong words or implausible length."""

import re
from difflib import SequenceMatcher

import numpy as np

from app.dialogue import NAMES

TAKES = 3
MAX_GAP = 1.0  # seconds of silence inside speech
MIN_WORDS = 0.8  # share of expected words recognized
# Words the audience must hear right. A miss means a retake even above MIN_WORDS.
KEY_WORDS = {"it", "ai", "hitarth", "vidhi", "shreyas", "zoom"}


def _words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def _heard(word, heard):
    """Exact for short words (IT is not IP); near spellings for names (Hitharth ~ Hitarth)."""
    if word in heard:
        return True
    return len(word) >= 4 and any(
        SequenceMatcher(None, word, h).ratio() >= 0.75 for h in heard
    )


def audit(pcm, text, recognize):
    """Return (score, reason). Reason is empty when the take passes."""
    y = np.frombuffer(pcm[: len(pcm) // 2 * 2], "<i2").astype(np.float32) / 32768
    if not y.size or not np.any(y):
        return 0.0, "silent"
    frames = y[: y.size // 480 * 480].reshape(-1, 480)  # 20 ms at 24 kHz
    voiced = np.flatnonzero(np.sqrt((frames**2).mean(1)) > 0.008)
    gap = (np.diff(voiced).max() - 1) * 0.02 if voiced.size > 1 else 0.0
    expected = _words(text)
    rate = len(expected) / (y.size / 24000)
    # Whisper expects 16 kHz. Linear resampling is adequate for a word check.
    x16 = np.interp(np.arange(0, y.size, 1.5), np.arange(y.size), y).astype(np.float32)
    heard = set(_words(recognize(x16)))
    match = sum(_heard(w, heard) for w in expected) / max(1, len(expected))
    score = match - max(0.0, gap - MAX_GAP)
    if gap > MAX_GAP:
        return score, f"{gap:.1f}s silence inside speech"
    if match < MIN_WORDS:
        return score, f"{match:.0%} of words recognized"
    missed = sorted(w for w in set(expected) & KEY_WORDS if not _heard(w, heard))
    if missed:
        return score - 0.1 * len(missed), "key word missed: " + ", ".join(missed)
    if not 1.5 <= rate <= 5.5:
        return score, f"implausible pace {rate:.1f} words/s"
    return score, ""


def whisper(model):
    def recognize(samples):
        import mlx_whisper

        result = mlx_whisper.transcribe(
            samples,
            path_or_hf_repo=model,
            language="en",
            temperature=0.0,
            initial_prompt=NAMES,
            condition_on_previous_text=False,
        )
        text = result.get("text") if isinstance(result, dict) else None
        return text if isinstance(text, str) else ""

    return recognize


def best_take(render, text, recognize, log=print, takes=TAKES):
    """Render up to `takes` times; keep the first passing take, else the best scored."""
    best = None
    for n in range(1, takes + 1):
        pcm = render(text)
        score, reason = audit(pcm, text, recognize)
        if not reason:
            if n > 1:
                log(f"Take {n} passed after retry")
            return pcm
        log(f"Take {n} rejected · {reason}")
        if best is None or score > best[0]:
            best = (score, pcm)
    log(f"No take passed in {takes} · using the best scored")
    return best[1]
