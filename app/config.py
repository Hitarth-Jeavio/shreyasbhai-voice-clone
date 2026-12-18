import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    seconds: int
    idle: int
    transcript: bool
    model: str = "gemma3:4b"
    whisper: str = "mlx-community/whisper-small-mlx"
    tts: str = "qwen06"
    clips: Path = Path("voices/qwen06")
    mini: bool = False
    record_audio: bool = False
    filler: bool = True


def config(env=None):
    e = os.environ if env is None else env
    limit = int(e.get("VT_SECONDS", "300"))
    idle = int(e.get("VT_IDLE", "45"))
    if not 1 <= idle <= limit <= 300:
        raise ValueError("Invalid call limits")
    # VT_FILLER=0 turns off the instant pre-rendered acknowledgement before each reply.
    return Config(limit, idle, e.get("VT_TRANSCRIPT") == "1", filler=e.get("VT_FILLER", "1") != "0")
