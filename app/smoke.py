"""No phone, microphone, key, real provider request or saved transcript."""

import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
from livekit.agents import llm

from app.agent import Call, MiniModel, Shreyas, make_session, room_options
from app.mini import Mini


async def verify(cfg, vad):
    def respond(req):
        body = b'data: {"type":"response.output_text.delta","delta":"Good morning everyone."}\n\ndata: {"type":"response.completed","response":{"status":"completed"}}\n\n'
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    cloud = Mini("unused", transport=httpx.MockTransport(respond))
    c = Call(cfg, cloud, Mock(), {"Good morning everyone.": bytes(960)}, SimpleNamespace())
    try:
        room_options()
        session = make_session(c, vad)
        agent = Shreyas(c)
        ctx = llm.ChatContext()
        ctx.add_message(role="user", content="Good morning!")

        async def lines():
            async with MiniModel(c).chat(chat_ctx=ctx) as stream:
                async for chunk in stream:
                    if chunk.delta and chunk.delta.content:
                        yield chunk.delta.content

        frames = [frame async for frame in agent.tts_node(lines(), None)]
        if len(frames) != 1 or frames[0].sample_rate != 24000 or "pipecat" in sys.modules:
            raise RuntimeError("LiveKit adapter check failed")
        await session.aclose()
    finally:
        c.worker.close()
        await cloud.client.aclose()
    import numpy as np

    from app.speech import recognize

    print("LiveKit session and mock Mini → PCM adapter check passed. Checking local Whisper…")
    try:
        await asyncio.to_thread(recognize, np.zeros(16000, dtype=np.float32), cfg.whisper)
    except ImportError as exc:
        if "No Metal device" not in str(exc):
            raise
        raise SystemExit(
            "Whisper requires Metal. Run this launcher in Terminal on the Apple Silicon Mac."
        ) from None
    print("V2 check passed · LiveKit SDK + local VAD/Whisper · mock Mini + synthetic PCM · no call")
