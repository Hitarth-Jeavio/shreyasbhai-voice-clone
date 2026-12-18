# VoiceTwin · Engineering handover

LiveKit is the only call stack. The earlier Pipecat launcher, local Gemma mode and desktop browser demo were removed on 2026-12-16 (with the previous version of this handover).

## 1. Run a call

| Entry point | What it does |
|---|---|
| `Start Call.command` | Paid GPT-5.4 mini call over private LiveKit, local Whisper and the local Qwen3-TTS clone. Records both sides locally by default. |
| `"./Start Call.command" --check` | No key, no room, no recording. Loads Silero, transcribes synthetic silence and exercises the stream and speech node with mocks. |
| `Check Network.command` | Connectivity checks (Tailscale routes, local servers) while the host runs. |
| `Setup.command` | Fresh install or repair: Qwen worker env, livekit-server, browser SDK, Whisper and Qwen weights, smoke check and tests. |

Environment switches: `VT_RECORD_AUDIO=0` (no WAV), `VT_TRANSCRIPT=0` (no text transcript), `LIVE_DEBUG=false` (no terminal trace and no timing JSON), `VT_QWEN_MODEL=1.7B` (larger voice model; 0.6B is the default and the presenter's choice).

## 2. Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for the call-flow and service diagrams. In short: the phone joins a self-hosted LiveKit room over Tailscale. `app/agent.py` runs a LiveKit Agents `AgentSession` in the same room. LiveKit owns endpointing, history, reply scheduling and barge-in. Whisper, the persona logic and Qwen run on the Mac. Only text and turn metadata go to OpenAI.

## 3. Startup

`app/main.py` checks the prepared files, runs the smoke check, asks for the OpenAI key, starts `livekit-server`, the phone API (7861) and the pairing page (7862), and verifies the private Tailscale Serve routes using helpers in `app/host.py`. `app/speech.py:warm` primes Whisper, asks Mini for the one-line Zoom report (falls back to `OPENING_BACKUP` if it fails checks) and pre-renders the greeting, report and recovery line. Each pre-render goes through `app/takes.py:best_take`: up to three takes, rejected on over 1 s of internal silence, under 80% of words recognized or an implausible pace.

## 4. Trace a turn

1. **Capture and recognize.** Silero VAD endpointing segments the phone audio. `Whisper` in `agent.py` calls `core.recognize` (MLX Whisper Small, name priming, weak-segment filtering) and records the phone level.
2. **Decide whether to answer.** `Shreyas.on_user_turn_completed` ends the call on a stop phrase and yields on pauses or asides (`app/realtime/delivery.py:pause`).
3. **Build context and simulate the scene.** `app/planning.py:conversation_messages` adds call observations from `app/state.py`: the simulated Zoom feedback (`skit_attendee_update`, `mic_to_check_next`), `likely_speaker` (the presenter Shreyas addressed last, unless someone introduces themselves) and a bounded selection of turns. The persona and plot steps are in `app/skit.py`, delivery style in `delivery.STYLE`.
4. **Generate and validate.** `app/realtime/stream.py:stream_plan` streams the Mini reply and dispatches units of at least 8 words at sentence boundaries, so short openers join the next sentence. Each unit is cleaned and checked by `app/dialogue.py:correction`. One revision is allowed before any speech.
5. **Give it a voice.** `Shreyas.tts_node` sends each unit to `app/runtime.py:SpeechWorker`, which drives the isolated Qwen worker (`app/qwen.py`, `app/synthesis.py`). Text is respelled for speech only by `app/pronounce.py` (IT, AI, Hitarth to Hitarthh; Vidhi is spoken as written). Cloning uses `voices/reference.wav` plus its exact transcript `voices/reference.txt` at temperature 0.7.

## 5. Interruption and hang-up

LiveKit VAD interruption cancels the active reply and truncates assistant history. `SpeechWorker` invalidates queued packets. When a reply contains a goodbye and the simulated feedback shows both mics clear (`delivery.wrap_up`), the call is marked closing. It ends one second after LiveKit reports the line played without interruption. Idle (45 s default) and five-minute limits also end the call. On teardown the stereo WAV and the transcript are written.

## 6. File guide

| Path | Role |
|---|---|
| `app/main.py`, `app/agent.py`, `app/speech.py`, `app/call_recording.py`, `app/smoke.py` | V2 launcher, agent session, warmup and speech adapters, local stereo recording, smoke check |
| `app/host.py` | Tailscale, LiveKit server config and route helpers |
| `app/mobile.py`, `app/web/`, `app/realtime/probe.js` | Phone API, pairing, phone call page and barge-in probe |
| `app/skit.py` | Greeting, opening task, persona and plot steps |
| `app/state.py`, `app/planning.py`, `app/realtime/context.py` | Simulated mic feedback, likely speaker, context selection |
| `app/realtime/stream.py`, `app/realtime/delivery.py`, `app/dialogue.py`, `app/mini.py` | Mini streaming, unit validation, style, wrap-up, text cleanup |
| `app/qwen.py`, `app/synthesis.py`, `app/pronounce.py`, `app/takes.py`, `app/runtime.py`, `app/voice.py` | Voice worker, cloning parameters, speech spellings, take checks, speech queue |
| `app/live_debug.py`, `app/transcript.py`, `app/recording.py`, `app/mic.py`, `app/codec_logs.py`, `app/config.py` | Trace, text transcript, WAV writer, phone level, log filtering, limits |
| `scripts/` | `enroll_voice`, `mobile_sdk`, `whisper_ready`, `check_mobile`, `export_prompts` |

Private and untracked: `voices/` (reference WAV and transcript, listening sets), `recordings/`, `transcripts/`, `.env`, `.mobile/`.

## 7. Setup and privacy

Requirements: Apple Silicon Mac, Homebrew, uv, Python 3.11, Tailscale on the Mac and phone. Host pins are in `requirements.txt` (environment `.venv-livekit-v2`), voice worker pins in `requirements-qwen.txt` (`.venv-qwen`). The OpenAI key comes from `OPENAI_API_KEY` in `.env` or the environment, is removed from the process environment after it is read and is kept in memory. Requests set `store` to false. Tell participants about the AI voice, the text sent to OpenAI, the local transcript and the local recording before answering. Never present a prerecorded clip as live.

## 8. Debugging

- Text transcript: `transcripts/IT-*.txt` with recognized speech, generated lines, stream timings and the recording filename.
- Timing JSON: `transcripts/livekit-v2-*.json` (STT, headers, first delta, first unit, TTS, silence to output per turn).
- Audio: `recordings/livekit-v2-*.wav`, phone on the left and agent on the right. Timing is approximate. It cannot verify the handset speaker.
- Phone counters (received, lost, concealed samples, jitter) appear in the transcript every two seconds.

## 9. Making changes

- Prompt or context changes: edit `app/skit.py` or `delivery.STYLE`, then run `.venv-livekit-v2/bin/python -m scripts.export_prompts` to refresh `docs/PROMPTS*.md`.
- Pronunciation: add a speech-only spelling to `RESPELL` in `app/pronounce.py` after a listening check.
- Voice reference: keep the WAV and its transcript in sync. `voices/compare-2026-12-16/` holds the listening sets used for the current choices.
- Tests: `.venv-livekit-v2/bin/python -B -m unittest discover -s tests` and `.venv-livekit-v2/bin/python -B -m unittest discover -s tests`. Lint with ruff (line length 100).
