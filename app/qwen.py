"""Local Qwen worker. A private socket pair keeps MLX dependencies isolated."""

import atexit
import os
import socket
import subprocess
import sys
from threading import Event, Lock

MODELS = {
    "0.6B": "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-bf16",
    "1.7B": "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16",
}
# VT_QWEN_MODEL=1.7B selects the larger cached checkpoint. Unknown values fail at startup.
REPO = MODELS[os.environ.get("VT_QWEN_MODEL", "0.6B")]
PYTHON = ".venv-qwen/bin/python"


def send(sock, data):
    sock.sendall(len(data).to_bytes(4, "big") + data)


def receive(sock):
    def read(n):
        buf = bytearray()
        while len(buf) < n:
            part = sock.recv(n - len(buf))
            if not part:
                raise EOFError("Qwen worker stopped")
            buf.extend(part)
        return bytes(buf)

    size = int.from_bytes(read(4), "big")
    if size > 4_000_000:
        raise ValueError("Invalid Qwen frame")
    return read(size)


def serve(sock, voice):
    send(sock, b"ready")
    while True:
        text = receive(sock).decode()
        stop = Event()
        for pcm in voice.stream(text, stop):
            if not pcm:
                continue
            send(sock, pcm)
            # One chunk in flight. Abandon the generator on barge-in.
            if receive(sock) != b"next":
                stop.set()
                break
        send(sock, b"")


class LiveQwen:
    rate = 24000

    def __init__(self):
        self.lock = Lock()
        self.sock, child = socket.socketpair()
        with child:
            self.proc = subprocess.Popen(
                [PYTHON, "-m", "app.qwen", str(child.fileno())],
                pass_fds=(child.fileno(),),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                env=dict(
                    os.environ,
                    HF_HUB_OFFLINE="1",
                    HF_HUB_DISABLE_TELEMETRY="1",
                    HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
                ),
            )
        try:
            self.sock.settimeout(120)
            if receive(self.sock) != b"ready":
                raise RuntimeError("Qwen startup failed")
            self.sock.settimeout(15)
        except BaseException:
            self.close()
            raise
        atexit.register(self.close)

    def close(self):
        atexit.unregister(self.close)
        self.sock.close()
        if self.proc.poll() is None:
            # Socket EOF lets the idle worker release its own resources.
            try:
                self.proc.wait(timeout=2)
                return
            except subprocess.TimeoutExpired:
                self.proc.terminate()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()

    def stream(self, text, stop):
        with self.lock:
            if stop.is_set():
                return
            try:
                send(self.sock, text.encode())
                while pcm := receive(self.sock):
                    if not stop.is_set():
                        yield pcm
                    send(self.sock, b"stop" if stop.is_set() else b"next")
            except BaseException:
                self.close()
                raise

    def render(self, text):
        # A steady stream can evade the socket inactivity timeout. Limit
        # pre-rendered speech by PCM duration and never cache a truncated clip.
        limit = self.rate * 2 * max(8, 3 + len(text.split()))
        for attempt in range(2):
            stop = Event()
            audio = bytearray()
            for block in self.stream(text, stop):
                if len(audio) + len(block) > limit:
                    stop.set()  # Drain protocol through the worker's end marker.
                elif not stop.is_set():
                    audio.extend(block)
            if not stop.is_set():
                return bytes(audio)
            if not attempt:
                print("Qwen exceeded expected clip length. Retrying once…", flush=True)
        raise RuntimeError("Qwen generated excessive speech twice. Check the voice reference.")


if __name__ == "__main__":
    from app.synthesis import QwenVoice

    try:
        with socket.socket(fileno=int(sys.argv[1])) as channel:
            voice = QwenVoice(REPO)
            serve(channel, voice)
    except (EOFError, BrokenPipeError, ConnectionResetError):
        pass
    except Exception as exc:  # noqa: BLE001 - never print private speech or reference text
        sys.exit(f"Qwen offline worker failed ({type(exc).__name__}). Check Setup.command.")
