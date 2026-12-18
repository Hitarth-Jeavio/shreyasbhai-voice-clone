"""LiveKit Agents owns room I/O, history, endpointing, reply tasks and barge-in."""

import asyncio
import json
import tempfile
from collections import deque
from contextlib import aclosing
from pathlib import Path
from time import monotonic
from uuid import uuid4

from livekit import rtc
from livekit.agents import Agent, AgentSession, APIConnectOptions, StopResponse, llm, room_io, stt
from livekit.plugins import silero

from app.call_recording import LiveRecording
from app.live_debug import excerpt
from app.mini import MODEL
from app.realtime.delivery import (
    FILLER_DELAY,
    FILLER_DELAY_AFTER,
    RECOVERY,
    pause,
    pick_filler,
    strip_filler,
    wrap_up,
)
from app.realtime.stream import stream_plan
from app.runtime import SpeechWorker, stop_requested
from app.skit import SYSTEM
from app.speech import recognize, samples_from, speech
from app.state import Observations
from app.transcript import Transcript


class Whisper(stt.STT):
    def __init__(self, call):
        super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False))
        self.call = call

    async def _recognize_impl(self, buffer, **kwargs):
        c = self.call
        start = monotonic()
        c.log("STT", "LiveKit segmented the microphone audio · starting local Whisper")
        text, uncertain, level = await asyncio.to_thread(
            recognize, samples_from(buffer), c.cfg.whisper
        )
        c.obs.measured_at = start
        if c.trace:
            t = c.trace.input()
            # LiveKit's own endpointing and scheduling, before Whisper begins.
            t.measure("end→STT", t.end, start)
        c.obs.uncertain = uncertain
        c.obs.level = level
        c.touch()
        if c.trace:
            t = c.trace.input()
            t.measure("STT", start)
            if not text:
                c.trace.finish(t, "empty segment")
                c.trace.pending = None
        if text:
            c.note("Shared mic", text)
        c.log("STT", excerpt(text) if text else "No usable speech")
        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT,
            alternatives=[stt.SpeechData(language="en", text=text)],
        )


class MiniModel(llm.LLM):
    def __init__(self, call):
        super().__init__()
        self.call = call

    @property
    def model(self):
        return MODEL

    def chat(self, *, chat_ctx, tools=None, conn_options=None, **kwargs):
        return Reply(
            self, chat_ctx=chat_ctx, tools=tools or [], conn_options=APIConnectOptions(max_retry=0)
        )


class Reply(llm.LLMStream):
    async def _run(self):
        c = self._llm.call
        history = [
            {
                "role": m.role,
                "content": strip_filler(m.text_content)
                if m.role == "assistant"
                else m.text_content,
            }
            for m in self._chat_ctx.items
            if isinstance(m, llm.ChatMessage) and m.role in ("user", "assistant") and m.text_content
        ]
        turn = c.trace.commit() if c.trace else None
        uid = uuid4().hex
        spoken = []

        async def emit(line):
            self._event_ch.send_nowait(
                llm.ChatChunk(id=uid, delta=llm.ChoiceDelta(role="assistant", content=line + " "))
            )
            spoken.append(line)
            return True

        latest = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
        ack = pick_filler(latest, c.recent, c.worker.cache) if c.cfg.filler else ""
        delay = FILLER_DELAY_AFTER if c.filled_last else FILLER_DELAY
        c.filled_last = False

        async def acknowledge():
            await asyncio.sleep(delay)
            if not spoken:  # no await between this check and the chunk being queued
                c.recent.append(ack)
                c.filled_last = True
                c.log("TTS", f"Acknowledgement after {delay:.1f}s without a reply")
                await emit(ack)

        cover = asyncio.create_task(acknowledge()) if ack else None
        try:
            sent, status = await stream_plan(
                MODEL,
                history,
                c.transcript,
                cloud=c.cloud,
                observations=c.obs,
                trace=c.trace,
                turn=turn,
                emit=emit,
                acknowledge=c.cfg.filler,
            )
            if not sent:
                c.note("Recovery", status)
                await emit(RECOVERY)
            elif wrap_up(spoken, history):
                # Hang up once LiveKit confirms this reply played out uninterrupted.
                c.closing = True
                c.log("SESSION", "Goodbye after both mics cleared · ending after playback")
        except asyncio.CancelledError:
            c.log("INTERRUPT", "LiveKit cancelled the active Mini stream")
            if c.trace and turn is not c.trace.playing:
                c.trace.finish(turn, "context cancelled")
            raise
        finally:
            if cover:
                cover.cancel()


class Shreyas(Agent):
    def __init__(self, call):
        super().__init__(instructions=SYSTEM)
        self.call = call

    async def stt_node(self, audio, model_settings):
        async def counted():
            async for frame in audio:
                if self.call.recording:
                    self.call.recording.microphone(frame)
                if self.call.trace:
                    self.call.trace.frames += 1
                    self.call.trace.input_bytes += len(frame.data)
                yield frame

        async for event in Agent.default.stt_node(self, counted(), model_settings):
            yield event

    async def on_user_turn_completed(self, turn_ctx, new_message):
        text = new_message.text_content or ""
        if stop_requested(text):
            self.call.end.set()
            raise StopResponse()
        if not text.strip() or pause(text):
            self.call.note("Listening", "Pause or aside")
            if self.call.trace:
                self.call.trace.finish(self.call.trace.input(), "no generation · pause or aside")
                self.call.trace.pending = None
            raise StopResponse()

    async def tts_node(self, text, model_settings):
        c = self.call
        # Mini emits only validated units. No additional sentence delay here.
        async for line in text:
            if line.strip():
                async with aclosing(c.audio(line.strip())) as frames:
                    async for frame in frames:
                        yield frame


def room_options():
    return room_io.RoomOptions(
        participant_identity="presenter",
        audio_input=room_io.AudioInputOptions(sample_rate=16000, num_channels=1),
        audio_output=room_io.AudioOutputOptions(sample_rate=24000, num_channels=1),
        text_input=False,
        text_output=False,
    )


def make_session(c, vad):
    return AgentSession(
        vad=vad,
        stt=Whisper(c),
        llm=MiniModel(c),
        turn_handling={
            "turn_detection": "vad",
            "endpointing": {"min_delay": 0.30, "max_delay": 0.95},
            "interruption": {"enabled": True, "mode": "vad", "min_duration": 0.30},
            "preemptive_generation": {"enabled": False},
        },
        tts_text_transforms=[],
        user_away_timeout=None,
    )


def load_vad():
    return silero.VAD.load(
        min_speech_duration=0.24,
        min_silence_duration=0.29,
        activation_threshold=0.70,
        sample_rate=16000,
    )


HANG_UP_DELAY = 1.0


class Call:
    def __init__(self, cfg, cloud, voice, cache, audible):
        self.cfg = cfg
        self.cloud = cloud
        self.trace = getattr(audible, "trace", None)
        self.transcript = None
        self.obs = Observations(greeting="pending")
        self.caller_started = False
        self.recording = LiveRecording(cfg.seconds) if cfg.record_audio else None
        self.worker = SpeechWorker(voice.render, stream=voice.stream, cache=cache)
        self.end = asyncio.Event()
        self.closing = False
        self.recent = deque(maxlen=3)  # acknowledgements that actually played
        self.filled_last = False
        self.touch()

    def touch(self):
        self.last = monotonic()

    def log(self, tag, msg):
        if self.trace:
            self.trace.log(tag, msg)

    def note(self, label, text):
        if self.transcript:
            self.transcript.note(label, text)

    def audio(self, line):
        return speech(
            self.worker,
            line,
            self.trace,
            self.trace.reply if self.trace else None,
            self.transcript,
            self.recording,
        )

    def bind(self, session):
        @session.on("user_state_changed")
        def user(event):
            self.touch()
            self.log("VAD", f"LiveKit user state · {event.new_state}")
            if event.new_state == "speaking":
                self.caller_started = True
            if not self.trace:
                return
            if event.new_state == "speaking":
                t = self.trace.input()
                if self.trace.playing:
                    self.trace.barges += 1
                    t.overlap_input = True
                    self.log("BARGE-IN", "Speech overlaps output · LiveKit evaluates interruption")
            elif event.old_state == "speaking":
                self.trace.input().end = monotonic()

        @session.on("agent_state_changed")
        def agent(event):
            self.touch()
            if self.trace:
                if event.new_state == "speaking":
                    self.trace.play()
                elif event.old_state == "speaking":
                    self.trace.stop()
                self.trace.transition(event.new_state.upper())

        @session.on("conversation_item_added")
        def item(event):
            msg = event.item
            if not isinstance(msg, llm.ChatMessage) or msg.role != "assistant":
                return
            if msg.interrupted:
                self.closing = False
                self.note("Interrupted", "LiveKit marked assistant speech interrupted")
                self.log("INTERRUPT", "LiveKit truncated assistant history · handset drain unknown")
                if self.trace:
                    self.trace.signals += 1
            elif self.closing:
                self.note("Call wrap-up", "Shreyas said goodbye · hanging up")
                # One second covers the phone's playout buffer before the room closes.
                asyncio.get_running_loop().call_later(HANG_UP_DELAY, self.end.set)

        @session.on("error")
        def error(event):
            self.log("ERROR", "LiveKit reported a model error · details withheld")
            if not getattr(event.error, "recoverable", False):
                self.end.set()

        @session.on("close")
        def closed(event):
            self.end.set()

    async def wait(self):
        while not self.end.is_set():
            remaining = self.cfg.idle - (monotonic() - self.last)
            if remaining <= 0:
                self.log("SESSION", "Idle limit reached")
                return
            try:
                await asyncio.wait_for(self.end.wait(), remaining)
            except TimeoutError:
                continue


def save(trace):
    folder = Path("transcripts")
    folder.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=folder, prefix="livekit-v2-", suffix=".json", delete=False
    ) as f:
        json.dump(
            {
                "engine": "livekit-agents",
                "model": MODEL,
                "requests": trace.requests,
                "overlaps": trace.barges,
                "interruptions": trace.signals,
                "browser_quiet_estimates_ms": trace.probe_samples,
                "turns_ms": [t.values for t in trace.turns],
                "turns_info": [t.info for t in trace.turns],
            },
            f,
            indent=2,
        )


async def mobile_call(cfg, voice, prepared, name, token, audible, *, cloud, vad):
    greeting, cache = prepared
    c = Call(cfg, cloud, voice, cache, audible)
    room = rtc.Room()
    session = None

    @room.on("disconnected")
    def disconnected(*args):
        c.end.set()

    try:
        if cfg.transcript:
            c.transcript = await asyncio.to_thread(Transcript)
            audible.note = c.transcript.note
            c.note("Call mode", "LiveKit V2 · " + MODEL + " · Whisper Small · Qwen 0.6B")
        session = make_session(c, vad)
        c.bind(session)
        await room.connect("ws://127.0.0.1:7880", token)
        await session.start(agent=Shreyas(c), room=room, room_options=room_options(), record=False)
        if c.recording:
            c.recording.attach(session.output.audio)
            print("LiveKit V2 audio recording ON • phone left, Shreyas right", flush=True)
        await asyncio.wait_for(audible.wait(), 25)
        if c.end.is_set():
            return
        if (
            not c.caller_started
            and session.user_state != "speaking"
            and session.agent_state == "listening"
        ):
            if c.trace:
                c.trace.reply = c.trace.greeting
            handle = session.say(greeting, audio=c.audio(greeting), allow_interruptions=True)
            await handle
            c.obs.greeting = "interrupted" if handle.interrupted else "emitted"
        else:
            c.obs.greeting = "interrupted"
            c.log("TURN", "Caller spoke first · skipping greeting")
        await c.wait()
    finally:
        audible.note = None
        try:
            if session:
                await session.aclose()
        finally:
            c.worker.close()
            try:
                await room.disconnect()
            finally:
                if c.recording:
                    status = await asyncio.to_thread(c.recording.finish)
                    print(status, flush=True)
                    c.note("Call audio", status)
                if c.transcript:
                    await asyncio.to_thread(c.transcript.close)
                if c.trace:
                    c.log(
                        "SUMMARY",
                        "V2 timings use LiveKit state events · packet gap tracking and physical playback timing unavailable",
                    )
                    await asyncio.to_thread(save, c.trace)
