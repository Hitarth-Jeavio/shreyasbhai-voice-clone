import asyncio
import re
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from app.live_debug import enabled, startup


def metric(event):
    if enabled():
        if event in ("tts_failed", "shutdown_timeout"):
            startup("ERROR", event)
        return
    print(f"monotonic={time.monotonic():.3f} event={event}", flush=True)


def stop_requested(text):
    words = " ".join(re.findall("[a-z]+", text.lower()))
    return words in {
        "stop",
        "please stop",
        "stop please",
        "hang up",
        "goodbye",
        "end the call",
        "please hang up",
        "stop the call",
        "end call",
    }


class SpeechWorker:
    """Serialize native inference, with at most 32 x 20 ms packets awaiting playback."""

    def __init__(self, render, *, stream=None, cache=None):
        self.render = render
        self.stream = stream
        self.cache = cache or {}
        self.on_gap = None
        self.epoch = 0
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.available = asyncio.Lock()
        self.output = None
        self.closed = False
        self.stop = Event()
        self.last_wait = 0.0  # seconds the latest request queued behind earlier speech

    def interrupt(self):
        self.epoch += 1
        self.stop.set()
        if self.output is not None and self.output.empty():
            self.output.put_nowait(None)

    def close(self):
        self.closed = True
        self.interrupt()
        self.pool.shutdown(wait=False, cancel_futures=True)

    def _produce(self, text, size, stop, send):
        if text in self.cache:
            chunks = (self.cache[text],)
        elif self.stream:
            chunks = self.stream(text, stop)
        else:
            chunks = (self.render(text),)
        pending = bytearray()
        for chunk in chunks:
            if stop.is_set():
                continue
            pending.extend(chunk)
            offset = 0
            while len(pending) - offset >= size and not stop.is_set():
                send(bytes(pending[offset : offset + size]))
                offset += size
            del pending[:offset]
        if pending and not stop.is_set():
            send(bytes(pending))

    async def chunks(self, text, rate, timeout=15, *, paced=True):
        epoch = self.epoch
        queued = time.monotonic()
        async with asyncio.timeout(timeout):
            await self.available.acquire()
        self.last_wait = time.monotonic() - queued
        if self.closed or epoch != self.epoch:
            self.available.release()
            return
        self.stop = stop = Event()
        loop = asyncio.get_running_loop()
        self.output = queue = asyncio.Queue(maxsize=32 if paced else 4)

        def send(data):
            if stop.is_set():
                return
            fut = asyncio.run_coroutine_threadsafe(queue.put(data), loop)
            while not stop.is_set():
                try:
                    fut.result(timeout=0.05)
                    return
                except TimeoutError:
                    continue
            fut.cancel()

        def produce():
            try:
                self._produce(text, rate * 2 // 50, stop, send)
            finally:
                send(None)

        job = loop.run_in_executor(self.pool, produce)

        def release(future):
            if not future.cancelled():
                future.exception()
            self.available.release()

        try:
            deadline = 0
            while epoch == self.epoch and not self.closed:
                packet = await asyncio.wait_for(queue.get(), timeout)
                if epoch != self.epoch or self.closed:
                    return
                if packet is None:
                    await asyncio.shield(job)
                    return
                if not paced:
                    yield packet
                    continue
                now = loop.time()
                if deadline and now - deadline > 0.04:
                    gap = round((now - deadline) * 1000)
                    metric("pcm_gap_ms_" + str(gap))
                    if self.on_gap:
                        self.on_gap(gap)
                # Keep the original schedule across minor event-loop jitter.
                if not deadline or now - deadline > 0.04:
                    deadline = now
                deadline += len(packet) / (rate * 2)
                yield packet
                await asyncio.sleep(max(0, deadline - loop.time()))
        finally:
            stop.set()
            self.output = None
            job.add_done_callback(release)
