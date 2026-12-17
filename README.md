# VoiceTwin

[Engineering handover · call flow, file guide and debugging](docs/KT.md)

Shreyasbhai is an IT colleague persona for a live meetup demo, spoken with Shreyas's authorized cloned voice. He calls Hitarth on a shared speakerphone about a fictional report of muffled Zoom audio, checks Hitarth's mic, then Vidhi's, then wishes them luck and hangs up. The skit simulates the Zoom feedback while the model improvises the dialogue. There is no live Zoom connection. The phone identifies the AI voice before answer.

## Run on the prepared Mac

- **Start Call.command** is the only launcher. It starts a paid GPT-5.4 mini session (reasoning effort none) on LiveKit Agents with local Whisper and the local Qwen3-TTS clone. Close any other host. Enter a direct OpenAI API key at the hidden Terminal prompt. It stays in process memory. Let speakers know that selected conversation text, persona instructions and turn metadata go to OpenAI and that local text transcripts are on by default. The phone audio and the voice reference stay on your devices. Scan the QR and tap **Ring**, then **Answer**. Stop the launcher with Control-C. No automatic provider fallback.
- **`"./Start Call.command" --check`** runs a no-key, no-call smoke check.
- **Check Network.command** checks Tailscale, the private HTTPS routes and local servers while the host is running.
- **Setup.command** installs or repairs everything for a fresh Mac.

Shreyas hangs up by himself after his goodbye once both mics are clear. You can also end the call with the red handset or by saying "please stop". Each call has its own memory and a five-minute limit. **The launcher records both sides locally by default.** Get everyone's consent before answering. After hang-up, look in `recordings/livekit-v2-*.wav` (phone left, synthesized speech right). Set `VT_RECORD_AUDIO=0` to disable audio, `VT_TRANSCRIPT=0` for no text transcript, and `LIVE_DEBUG=false` for no terminal trace.

## Fresh installation

Use an Apple Silicon Mac with Homebrew, uv and Python 3.11. Connect the Mac and phone to the same private Tailscale network. Setup installs the voice worker environment, LiveKit server, the browser SDK and the Whisper and Qwen weights. On its first run the launcher installs its own `.venv-livekit-v2`. It expects a private 24 kHz mono PCM16 file at `voices/reference.wav` and its exact spoken words in `voices/reference.txt`. Without the transcript, cloning falls back to a weaker speaker-embedding-only mode. `VT_QWEN_MODEL=1.7B` selects the larger cached voice model; 0.6B is the default and the presenter's choice. Name pronunciations for speech are in `app/pronounce.py`. To enroll an authorized recording, run the following from the project folder, then trim it and write its transcript as described in [PROGRESS](docs/PROGRESS.md).

```sh
.venv-qwen/bin/python -m scripts.enroll_voice --authorized --start 0.60 "$HOME/Downloads/Voice 261216_163524.m4a"
```

The pinned host and voice worker packages are in `requirements.txt` and `requirements-qwen.txt`. Run the tests with `.venv-livekit-v2/bin/python -B -m unittest discover -s tests` and lint with `uvx ruff check app tests scripts`.

## Folder layout

```
Start Call.command      the only launcher (add --check for a no-key self-test)
Setup.command           fresh install or repair
Check Network.command   Tailscale and local server checks while a call host runs
app/                    all Python code. main.py starts the host. agent.py is the LiveKit
                        call. speech.py handles warmup, Whisper and Qwen. skit.py holds
                        the persona and plot, and state.py the simulated Zoom feedback.
app/web/                phone call pages
tests/  scripts/  docs/
voices/                 private: reference.wav and reference.txt (not in Git)
```

The earlier Pipecat stack, local Gemma mode and desktop browser fallback were removed on 2026-12-16. There is no live fallback besides a clearly labelled prerecorded sample.

[Mobile troubleshooting](docs/MOBILE.md) · [Rehearsal](docs/IT-SKIT.md) · [Flow and service diagrams](docs/ARCHITECTURE.md) · [Decision history](docs/PROGRESS.md)

## Reviewing the live prompts

Use [the anonymized prompt handout](docs/PROMPTS-REVIEW.md) for outside review or [the exact instructions](docs/PROMPTS.md) to inspect the configured names. Regenerate both with `.venv-livekit-v2/bin/python -m scripts.export_prompts` after editing the prompt code. The exporter reads code and uses fictional input, without opening your rehearsal transcripts.
