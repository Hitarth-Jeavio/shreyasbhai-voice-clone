"""Offline speech adapters shared only by the LiveKit Agents experiment."""

import asyncio
from contextlib import aclosing
from time import monotonic

import numpy as np
from livekit import rtc

from app.dialogue import NAMES, correction, names
from app.mic import measure
from app.realtime.delivery import FILLERS, RECOVERY, STYLE, SWITCH, spoken
from app.skit import GREETING, OPENING_BACKUP, OPENING_TASK, SYSTEM
from app.takes import best_take


def recognize(samples, model):
    import mlx_whisper

    result = mlx_whisper.transcribe(
        samples,
        path_or_hf_repo=model,
        temperature=0.0,
        language="en",
        initial_prompt=NAMES,
        condition_on_previous_text=False,
        verbose=None,
    )
    segments = result.get("segments", [])
    kept = [
        s
        for s in segments
        if s.get("no_speech_prob", 0) < 0.6
        and s.get("avg_logprob", 0) > -1
        and s.get("compression_ratio", 0) < 2.4
    ]
    text = " ".join(s["text"].strip() for s in kept).strip()
    uncertain = len(kept) != len(segments) or any(
        s.get("avg_logprob", 0) < -0.7 or s.get("no_speech_prob", 0) > 0.4 for s in kept
    )
    return names(text) if text != NAMES else "", uncertain, measure(samples)


def samples_from(buffer):
    frames = [buffer] if isinstance(buffer, rtc.AudioFrame) else buffer
    if any(f.sample_rate != 16000 or f.num_channels != 1 for f in frames):
        raise ValueError("Expected 16 kHz mono room input")
    return (
        np.frombuffer(b"".join(bytes(f.data) for f in frames), dtype="<i2").astype(np.float32)
        / 32768
    )


async def warm(cfg, voice, cloud):
    await asyncio.to_thread(recognize, np.zeros(16000, dtype=np.float32), cfg.whisper)
    raw = await cloud.generate(
        cfg.model,
        [
            {"role": "system", "content": SYSTEM + "\n" + STYLE},
            {"role": "user", "content": OPENING_TASK},
        ],
    )
    report = spoken(raw)
    if (
        SWITCH.search(raw)
        or "zoom" not in report.lower()
        or correction(report, [])
        or any(
            word in report.lower() for word in ("shreyas", "assistant", "vidhi", "hair", "hitarth")
        )
    ):
        report = OPENING_BACKUP
    clips = {}

    def heard(samples):
        return recognize(samples, cfg.whisper)[0]

    for line in (GREETING, report, RECOVERY):
        pcm = await asyncio.to_thread(
            best_take, voice.render, line, heard, lambda m: print("TTS ·", m, flush=True)
        )
        if not any(pcm):
            raise ValueError("Silent Qwen warmup")
        clips[line] = pcm
    greeting = GREETING + " " + report
    cache = {
        greeting: clips[GREETING] + bytes(4800) + clips[report],
        RECOVERY: clips[RECOVERY],
    }
    if getattr(cfg, "filler", False):
        for line in FILLERS:
            pcm = await asyncio.to_thread(
                best_take, voice.render, line, heard, lambda m: print("TTS ·", m, flush=True)
            )
            if any(pcm):
                cache[line] = pcm
    return greeting, cache


async def speech(worker, line, trace, turn, transcript, recording=None):
    started = monotonic()
    first = True
    # RoomIO schedules playout. Backpressure bounds the Qwen worker queue.
    async with aclosing(worker.chunks(line, 24000, paced=False)) as packets:
        async for pcm in packets:
            if first:
                first = False
                if trace:
                    if turn and "TTS" not in turn.values:
                        turn.measure("TTS", started)
                    if turn and "TTS-wait" not in turn.values:
                        turn.values["TTS-wait"] = worker.last_wait * 1000
                    # The filler makes silence→output small by design. This one is
                    # the first real reply audio and keeps the comparison honest.
                    if turn and line not in FILLERS and "silence→content" not in turn.values:
                        turn.measure("silence→content", turn.end)
                    trace.log(
                        "TTS", f"First Qwen PCM in {(monotonic() - started) * 1000:.0f}ms", turn
                    )
                if transcript:
                    transcript.note("Shreyas", line)
            if trace:
                trace.output_bytes += len(pcm)
            if recording is not None:
                recording.queue(pcm)
            yield rtc.AudioFrame(
                data=pcm, sample_rate=24000, num_channels=1, samples_per_channel=len(pcm) // 2
            )
