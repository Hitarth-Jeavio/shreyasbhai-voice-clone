"""Runs only in the offline MLX voice process."""

import sys
from pathlib import Path

import numpy as np

from app.pronounce import spoken_form

REFERENCE = Path("voices/reference.wav")
# Exact words spoken in REFERENCE. With it, Qwen clones accent and rhythm (ICL mode),
# not only the speaker embedding.
REFERENCE_TEXT = Path("voices/reference.txt")
TEMPERATURE = 0.7


class QwenVoice:
    rate = 24000

    def __init__(self, repo, reference=REFERENCE, transcript=REFERENCE_TEXT):
        from mlx_audio.tts.utils import load_model

        self.model = load_model(repo)
        if getattr(self.model, "speaker_encoder", None) is None:
            raise RuntimeError("Qwen speaker encoder required")
        self.reference = str(reference)
        self.transcript = None
        if Path(transcript).is_file():
            self.transcript = " ".join(Path(transcript).read_text().split()) or None
        if self.transcript is None:
            # Worker stdout is closed; stderr reaches the launcher terminal.
            print(
                "Voice transcript missing · falling back to speaker-embedding-only cloning",
                file=sys.stderr,
                flush=True,
            )

    def stream(self, text, stop):
        for result in self.model.generate(
            text=spoken_form(text),
            ref_audio=self.reference,
            ref_text=self.transcript,
            lang_code="english",
            stream=True,
            streaming_interval=0.24,
            temperature=TEMPERATURE,
        ):
            if stop.is_set():
                return
            if result.sample_rate != self.rate:
                raise ValueError("Unexpected MLX audio rate")
            audio = np.asarray(result.audio, dtype=np.float32).reshape(-1)
            if not np.isfinite(audio).all():
                raise ValueError("Invalid MLX output")
            if audio.size:
                yield (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
