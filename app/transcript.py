"""Local text-only rehearsal notes, one private file per session."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from time import monotonic


class Transcript:
    def __init__(self, folder=Path("transcripts")):
        folder.mkdir(mode=0o700, exist_ok=True)
        now = datetime.now().astimezone()
        self.path = folder / now.strftime("IT-%Y-%m-%d_%H-%M-%S-%f.txt")
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        self.file = os.fdopen(fd, "w", encoding="utf-8", buffering=1)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.start = monotonic()
        self.last_input = None
        self.failed = False
        self.closed = False
        self.note("IT rehearsal", now.isoformat(timespec="seconds"))
        self.note(
            "Guide",
            "Shared mic = speech recognition. Shreyasbhai = synthesized text, possibly interrupted. Latency is final recognition to first generated audio on the Mac.",
        )
        print(f"Local transcript enabled • {self.path}", flush=True)

    def write(self, line):
        try:
            self.file.write(line)
        except OSError:
            if not self.failed:
                print("Transcript write failed. Check disk space.", flush=True)
                self.failed = True

    def note(self, label, text=""):
        if self.closed:
            return
        now = monotonic()
        stamp = now - self.start
        if label == "Shared mic":
            self.last_input = now
        if label == "Shreyasbhai" and self.last_input is not None:
            label += f" (+{now - self.last_input:.2f}s)"
            self.last_input = None
        clean = " ".join(text.split())
        self.pool.submit(
            self.write, f"[{int(stamp // 60):02}:{stamp % 60:05.2f}] {label}  {clean}\n"
        )

    def close(self):
        self.note("Call ended")
        self.closed = True
        self.pool.shutdown(wait=True)
        self.file.close()
