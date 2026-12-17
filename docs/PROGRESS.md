# VoiceTwin decision and verification log

## Current stage · private internet rehearsal

The presenter parked carrier calls. The active demo uses a phone browser, Tailscale, self-hosted LiveKit and Pipecat on the Mac. See [architecture](ARCHITECTURE.md), [setup](../README.md) and [live checks](CONVERSATION-CHECK.md). SPEC and PLAN retain the original carrier project baseline. The current stage uses visual pre-answer disclosure, simulated Zoom feedback and spontaneous dialogue.

## Decisions and evidence · 12–13 December 2026

- The presenter chose Qwen3-TTS 0.6B Base after listening trials. The isolated MLX worker uses the authorized local speaker reference without continuing its words. Whisper Small handles recognition. The host and voice dependencies are pinned separately.
- Direct OpenAI Luna with low reasoning is the selected paid text engine. It requires explicit launch and a hidden key prompt. Gemma 3 4B via Ollama is the local alternative. No automatic paid fallback. A historical 16-turn synthetic Luna run measured 0.931 s median full text generation. This excludes phone playback.
- The phone requests a screen wake lock and records optional WebRTC counters. Backgrounding, device permissions and network interruptions still require physical rehearsal. Local text logging is enabled by the rehearsal launchers and can be disabled with VT_TRANSCRIPT=0. Live audio is not saved.
- The free-form persona initially repeated access disclaimers. Simulated attendee feedback now follows the active mic independently of speaker identity. The latest transcript replay moved focus to Vidhi at 00:24 and cleared both mics at 01:19. All three explicit waits yielded. This was a logic replay, not a fresh call.
- The last pre-cleanup suite passed 84 tests. Current build memory, handset response latency and voice quality still require hardware measurement. The desktop browser and clearly labeled prerecorded sample remain backups.

## Approved final cleanup · 13 December

Removed three experimental launchers, four benchmark modules, two benchmark test files and the embedded comparison test. Moved alias substitution into the prompt exporter. Removed 12 rehearsal transcripts, seven benchmark reports, Finder metadata and project caches. Preserved both environments and all voice assets. The next launch may rebuild caches.

Verified with `.venv-mobile/bin/python -B -m scripts.export_prompts`, `.venv-mobile/bin/ruff check --no-cache app scripts tests`, `zsh -f -o NO_BG_NICE -n` for all five remaining launchers and `.venv-mobile/bin/python -B -m unittest discover -s tests`. All 78 remaining tests passed. No paid requests or live calls. Next run a handset rehearsal.

## Engineering handover · 13 December 2026

Added [KT.md](KT.md) and linked it from README. Checked local link targets and file coverage, ran the embedded stage_state exercise, then ran `.venv-mobile/bin/ruff check --no-cache app scripts tests` and `.venv-mobile/bin/python -B -m unittest discover -s tests`. Lint and 78 tests passed. Documentation only. No provider calls or hardware measurements.

## 13 December · Live Debug Mode

Added [opt-in terminal tracing](LIVE-DEBUG.md) across host, transport, Pipecat, planning and speech output. No changes to prompt text, provider requests, model or turn settings. Measured Mac events are distinguished from unavailable provider and handset timings. The synthetic interruption test exercises real Pipecat turn and output handling with injected audio and fake recognition, model and synthesis. The greeting now contributes to interruption statistics.

Ran `LIVE_DEBUG=true .venv-mobile/bin/python -B -m unittest discover -s tests` and the same command with LIVE_DEBUG=false. Both passed 84 tests. `.venv-mobile/bin/ruff check --no-cache app scripts tests` passed. No paid request, live handset or hardware benchmark. Next verify actual terminal readability, handset delay and interruption during a Luna rehearsal.

## 13 December · isolated Luna Lab

User requested trial-only reliability, acoustic turn detection and incremental Luna speech. Baseline launchers remain at phase zero. Shared [codec filter](../app/codec_logs.py) deduplicates matching warnings routed through LiveKit Python. See [trial modes and test protocol](LUNA-LAB.md). Verified the installed Pipecat 0.0.108 strategies, bundled Smart Turn v3.2 CPU model and OpenAI streaming event format. No new dependencies. Local ONNX smoke test used synthetic input, not a voice-quality measurement.

Ran `zsh -n "Try Luna Lab.command"`, `.venv-mobile/bin/ruff check --no-cache app scripts tests` and `LIVE_DEBUG=true .venv-mobile/bin/python -B -m unittest discover -s tests` plus the same suite with LIVE_DEBUG=false. All 94 tests passed in both modes. Synthetic Pipecat path recovered an empty result then sent the first mock Luna unit to the stub voice worker before the final SSE event. JavaScriptCore checked both client variants and a simulated 280 ms overlap fixture. No charged call, physical handset test, real voice synthesis benchmark or measured end-to-end speedup. Next compare all phases with real interruptions and check codec log routing on the Mac.

### Luna Lab V2 · separate phase 4 trial

The rehearsal showed a suppressed direct question after a presenter aside, repeated advice and delayed acoustic endpoints. The original phases stay available. V2 experiments with latest address handling, adjustment evidence, hybrid endpoints, a slightly longer VAD start and bounded lookahead using one Qwen worker. Preserve the approved paid Luna internet-call experiment separately from the local default. No new dependencies. See [V2 rehearsal](LUNA-LAB.md#v2-rehearsal).

Verified `zsh -n "Try Luna Lab V2.command"`, `.venv-mobile/bin/python -B -m app.host --help`, `.venv-mobile/bin/ruff check app tests` and `LIVE_DEBUG=true .venv-mobile/bin/python -B -m unittest discover -s tests` repeated with LIVE_DEBUG=false. 101 passed in each mode after fixing the conjunction in the mixed-address regression. Synthetic pipeline and stub speech tests cover delivery, prefetch cancellation, timing-only reports and bounded continuation. No paid provider call or physical playback benchmark. Compare V2 against phase 3 before promotion.

### VoiceTwin Simple · separate browser experiment

User requested the simpler asyncio architecture with Deepgram credits. This deliberately bypasses Pipecat orchestration to make the conversational path readable while reusing the mobile host, LiveKit, Luna and Qwen worker. No automatic migration or paid fallback. See [setup, provider data flow and limits](SIMPLE.md). Existing websockets 15.0.1 and livekit 1.3.0 suffice. No dependencies installed.

Verified local Simple preflight, `zsh -n "Try VoiceTwin Simple.command"`, `.venv-mobile/bin/python -B -m app.host --help`, `.venv-mobile/bin/ruff check app scripts simple tests` and `.venv-mobile/bin/python -B -m unittest discover -s tests` (107 passed). In-memory native LiveKit converted synthetic 24 kHz PCM into 2560-byte 16 kHz mono frames. Provider streams, generation and cancellation tested with mocks. Sandbox denied binding a local TCP socket, preventing a two-client room test. No cloud call, credits spent, real microphone stream or live latency measurement. Next verify actual Flux turn events, Luna output and barge-in on the handset.

### 2026-12-16 · Shreyas voice enrollment

User confirmed authorization for local cloning, rehearsal and demo. Selected 31.6–43.6 seconds by level and quiet boundaries from the supplied recording. Verified exactly 288000 mono 24 kHz PCM16 samples and owner-only permissions. Removed the previous project source, reference and two generated clips. Launchers regenerate missing or mismatched clips on startup through scripts.prepare_voice.ensure_clips. Restart existing hosts to discard in-memory greetings.

Ran `.venv-mobile/bin/ruff check app scripts simple tests` and `.venv-mobile/bin/python -B -m unittest discover -s tests` (108 passed including mocked cache invalidation). `.venv-qwen/bin/python -B -c 'import mlx.core as mx;print(mx.default_device())'` failed because this sandbox has no Metal device. First native launch must render the actual clips. Speaker similarity and live performance unverified. No upload or paid call.

### VoiceTwin Simple · Indian English delivery

Adjusted simple/persona.md and simple/agent.py for concise spoken Indian English. Preserved the authorized Shreyas reference and Qwen English speaker-embedding path. The examples guide Luna's phrasing. No phonetic rewriting or accent control added. Ran `.venv-mobile/bin/ruff check simple` and `.venv-mobile/bin/python -B -m unittest discover -s tests` (108 passed). Naturalness and accent require a listening test. No provider requests.

### VoiceTwin Simple transcript opt-in by launcher

User requested transcript saving enabled for Simple. The launcher now defaults VT_TRANSCRIPT to 1, with an explicit 0 override. Reused the private text writer and mobile notice. Final microphone turns, first audio text, waits, cancellation stage and errors are timestamped. Verified `zsh -n "Try VoiceTwin Simple.command"`, `.venv-mobile/bin/ruff check simple app/host.py tests/test_simple.py` and `.venv-mobile/bin/python -B -m unittest discover -s tests` (109 passed including simulated transcript and file permissions). No paid call.

### 2026-12-16 · Luna Lab V2 comparison rehearsal

V2 now defaults to saving the local text transcript alongside timing reports. Indian English guidance applies to the generated opening report and streamed replies. Luna remains gpt-6-luna with low effort. Simple remains separate. Verified offline preflight for trial 4 including Whisper Small, Qwen and enrolled reference, `zsh -n "Try Luna Lab V2.command"`, `.venv-mobile/bin/ruff check app tests` and `.venv-mobile/bin/python -B -m unittest discover -s tests` (109 passed). No live call or provider request. Compare final transcript to Mac output and first text timing on the next rehearsal.

### Standalone intelligence benchmark

Implemented the requested isolated quick, full, local and offline review modes. See [benchmark guide](BENCHMARK.md). Consulted official model pages for pricing and effort options, Responses streaming, OpenAI data controls and Ollama chat. No voice-path changes. Verified `zsh -n "Benchmark Intelligence.command"`, `.venv-mobile/bin/ruff check benchmark app scripts tests simple`, `.venv-mobile/bin/python -B -m unittest discover -s tests` (113 passed, including a mocked full 180-trial run). `"./Benchmark Intelligence.command" --local` could not reach Ollama. Model manifest present but sandbox denied loopback bind. No provider requests, real scores or charges. Next run quick mode in Terminal with the hidden key prompt.

### Terra and Mini paired evaluation

Added a 72-request paired mode and two V2 launchers. See [comparison instructions](BENCHMARK.md#terra-and-mini-comparison). Both select none effort throughout. Reproduced premature HTTP stream closure with chunked HTTP/1.1 and mock sockets. Two calls initially opened two connections. After consuming the response tail the same test used one connection. A regression test also reuses one connection across four mixed benchmark and live requests. No real TLS or latency claims. Existing Lab streams share the drainage fix.

Verified launcher syntax with zsh -n on each, offline preflight for both candidates, `.venv-mobile/bin/ruff check app scripts benchmark tests simple` and `.venv-mobile/bin/python -B -m unittest discover -s tests` (116 passed). The pair launcher stopped before credential entry during noninteractive verification. Paid tests and phone rehearsals require the operator's hidden key and participation. No provider usage during implementation.

### 2026-12-16 · Mini V3 rehearsal ready, live evaluation pending

The presenter preferred Mini in the paired rehearsal and approved archiving retired experiments first. Verified 93 source entries against originals in archives/voice-experiments-before-mini-v3.zip before removing the Luna, Terra, Simple and comparison paths. Earlier links to retired guides now refer to files inside that snapshot. Kept V2, local Gemma, setup, diagnostics, recordings, results and transcripts. No model cache cleanup.

This remains the approved browser rehearsal deviation from the phone plan. Direct paid text only by explicit key entry, no automatic fallback. See [Mini guide](MINI.md) for the data boundary and changes. Reviewed the [model reference](https://developers.openai.com/api/docs/models/gpt-5.4-mini) and [streaming guide](https://developers.openai.com/api/docs/guides/streaming-responses). No new dependency or provider. V3 targets shorter recovery and more conversational English. The tighter timeout can discard valid slow answers.

Verified locally with `unzip -tq archives/*.zip`, `zsh -n` per launcher, offline scripts.preflight.checks for both Mini configurations including clips, and `.venv-mobile/bin/ruff check app scripts tests`. Regenerated guides with `.venv-mobile/bin/python -B -m scripts.export_prompts`. Ran `LIVE_DEBUG=true .venv-mobile/bin/python -B -m unittest discover -s tests` and repeated with false. All 104 tests passed in each run, including mocked streaming, interruption, timeout and scene checks. No paid requests, live handset verification, latency or memory benchmark this pass. Next run `"./Mini V3.command"` and compare with `"./Try Mini Lab V2.command"` before committing to stage use.

### 2026-12-16 · Single call launcher

Verified the 72-file private source snapshot archives/mini-before-launcher-cleanup.zip against its originals before retiring V2. Start Call.command now selects the rehearsed Mini behavior via --mini. Shared runtime modules moved to app/realtime. Local fallback, setup and diagnostics moved to utilities/. Kept existing recordings, transcripts and reports. No intentional model, voice, threshold or prompt changes.

A temporary stub verified launcher arguments and LIVE_DEBUG=true, VT_TRANSCRIPT=1, VT_LAB_REPORT=1 from outside the project. Shell syntax checks passed with a nice permission warning for the desktop fallback. Ruff passed. During cleanup a test filename collision was caught and the original suite restored from the snapshot. LIVE_DEBUG=true .venv-mobile/bin/python -B -m unittest discover -s tests passed 103 tests after retiring one V2 pipeline test. No paid session or handset test. Next rehearsal uses Start Call.command.

### 2026-12-16 · Separate LiveKit Agents V2

The user requested LiveKit-only orchestration alongside frozen V1. Start LiveKit V2.command uses .venv-livekit-v2 with LiveKit Agents and Silero 1.9.3. No change to the original launcher, V1 pipeline, prompts, phone UI, enrolled voice or its environments. This intentionally replaces Pipecat Smart Turn and its scheduling with AgentSession VAD endpointing, speech scheduling, RoomIO and interruptions. Shared helpers keep Mini, the simulated scene, local Whisper and Qwen. See [V2 setup and comparison](../livekit_v2/README.md). Checked the LiveKit pipeline node docs and installed SDK. Direct text-only Mini billing and private browser scope are unchanged.

- uv pip check --python .venv-livekit-v2/bin/python passed for 105 packages. Frozen with uv pip freeze. zsh syntax and Ruff passed.
- .venv-livekit-v2/bin/python -B -m unittest livekit_v2.test_core livekit_v2.test_session passed 7 tests. A real AgentSession used mocked API responses and in-memory PCM. Recognition adapter tests used synthetic input and a mock recognizer.
- .venv-mobile/bin/python -B -m unittest discover -s tests passed 102/103. Existing test_exports_match_runtime found the older exported persona differs from app/skit.py. Left V1 unchanged.
- "./Start LiveKit V2.command" --check passed adapter construction, VAD and mock streaming then stopped because sandboxed MLX cannot access Metal. Local socket binding also denied here. No paid request, handset test, voice-quality result or live latency claim. Run on the prepared Mac in Terminal, one host at a time. Verify the opening, mid-sentence pause, barge-in and redial before comparing against V1.

### 2026-12-16 · New Shreyas reference for both call versions

User requested both versions use the new authorized local recording. Selected 0.60–12.60 seconds, mono 24 kHz PCM16, +4 dB with 20/30 ms edge fades. Checked 288000 samples and peak −2.95 dBFS and listened to the processed reference. The enrollment command in the guides extracts the original section without gain or fades. Previous reference and qwen06 cache are private under voices/previous-shreyas/. V1 recreates its missing clips on startup. V2 generates opening and recovery audio in memory. Restart hosts to avoid stale in-memory audio. Shared app/skit.py now uses measured Indian English, occasional transitions and situation-first suggestions. No sample transcript was added to the model context. Regenerated both prompt handouts with .venv-mobile/bin/python -B -m scripts.export_prompts.

.venv-mobile/bin/python -B -m unittest discover -s tests passed 103 tests. .venv-livekit-v2/bin/python -B -m unittest livekit_v2.test_core livekit_v2.test_session passed 7 tests. V1 preflight excluding generated clips passed. Metal unavailable here, so actual synthesis and live quality remain unverified. No paid requests.

### 2026-12-16 · Mini startup after voice replacement

Observed a completed temporary desktop opening WAV and no second clip after more than 40 seconds. Process status unavailable. Mini now skips unused disk clip creation and loading. Local fallback still prepares both. LiveQwen.render rejects excessively long pre-rendered PCM and retries once, with no change to normal streaming. Added startup progress markers. Ruff passed and .venv-mobile/bin/python -B -m unittest discover -s tests passed 105 tests including simulated overrun and no-cache Mini startup. Live startup and voice quality still need Mac verification.

### 2026-12-16 · Local call recording for requested voice review

Start Call.command now opts into VT_RECORD_AUDIO=1 for rehearsals until disabled. Generic config, fallback and LiveKit V2 stay off. Terminal and phone disclose recording. Use VT_RECORD_AUDIO=0 "./Start Call.command" for text only. Local stereo PCM WAV in ignored recordings/ after clean teardown, private 0600. Phone input on left, Mac transport output on right. Alignment approximates gaps by host time. No microphone capture of physical handset output, no cloud audio upload. Bounded in-memory capture requires orderly teardown. Ruff and zsh -n passed. .venv-mobile/bin/python -B -m unittest discover -s tests passed 107 tests including a mocked pipeline cancellation, phone notice, and WAV channels and permissions. Actual handset test pending.

### 2026-12-16 · LiveKit V2 local rehearsal WAV

Start LiveKit V2.command now also opts into local stereo recording. VT_RECORD_AUDIO=0 disables it independently. The --check path stays off. LiveKit's built-in recording remains disabled. The shared private WAV writer supports a SciPy resampler in V2. The V2 adapter keeps the phone on the left and limits the right channel to SDK playback positions. Timing is approximate, with a marked estimate when disconnection interrupts an active final segment. The terminal and phone show notices. Files use recordings/livekit-v2-*.wav and the text transcript links the filename.

.venv-livekit-v2/bin/python -B -m unittest livekit_v2.test_core livekit_v2.test_session passed 8 tests, including the SDK in-memory output and interrupted synthetic stereo recording. No real call or billed requests. Verify on the phone after restarting V2.

### 2026-12-16 · Voice quality and script adherence fixes

Diagnosis from recordings/livekit-v2-w4iiflcc.wav and recordings/rehearsal-4gxgh3ny.wav, both sharing one TTS and prompt path. Qwen ran in speaker-embedding-only mode because no reference transcript was passed. Whisper heard "Shreyas" as "Triasis", "Shrest" and "free as", and "IT" as "Iki". Live speech ran 2.9 to 4.4 words/s against 2.2 in the reference. The V2 greeting held 3.8 s of dead air mid-sentence, and an offline render with the old setup reproduced a 2.24 s internal gap. The prompt said "no scene checkpoints" and "don't guess names", so the rehearsal never reached a mic check and answered "I don't know your name". Qwen's own speaker encoder scored a different reference 0.978, so it cannot judge similarity. Listening decides.

Changes, approved by the presenter:
- New reference from the authorized original `Voice 261216_163524.m4a`: contiguous 12.4 s at 12.9 to 25.1 s, cut at quiet frames, 70 Hz high-pass, light FFT denoise (nr 8), loudness normalized to -20 LUFS, 15 ms fades. Its transcript is in voices/reference.txt. The presenter should confirm the wording by ear. The previous clip is in voices/previous-12s-xvector/. Two other candidates, a 5.9 s clip and an 18.7 s splice, scored similarly. The splice added first-audio delay of up to 0.42 s.
- ICL cloning with ref_text at temperature 0.7. mlx-audio raises repetition penalty to 1.5 in ICL mode. VT_QWEN_MODEL selects 0.6B (default) or 1.7B.
- Acronyms are spelled for speech only. The greeting is now "Hello, this is Shreyas from IT." because "from I.T. here" was heard as "IP there". Hyphenated name respellings showed no benefit, so names are unchanged.
- Pre-rendered greeting, report and recovery clips get up to three takes, checked with Whisper for over 1 s of dead air, under 80% of the words or an implausible pace. Otherwise the best-scored take is used.
- Stream units need at least 8 words before a sentence boundary, so short openers join the next sentence. This is an estimate, not a live measurement. Logged streams took 72 to 213 ms from first delta to first unit for 2 to 11 words, so the extra wait is about 0.1 to 0.2 s, and only when the first sentence is under 8 words. Verify against first-unit times in the next live trace.
- The prompt gives Shreyas a goal in order: Hitarth check, handoff, Vidhi check and fix, then wrap-up. It answers banter or "are you AI" briefly, then returns to the step. Replies are one or two sentences. The context adds likely_speaker, which is Hitarth until Vidhi is introduced or a handoff is made.

Offline measurements on this Mac, from voices/compare-2026-12-16/SCORES.txt, 7 skit lines per setup. Old setup: first audio 0.15 s, real-time factor 0.53. New 0.6B: first audio 0.27 s, RTF 0.54. New 1.7B: first audio 0.35 s, RTF 0.79, with noticeably faster speech. All lines and all 6 greeting takes passed the checker. Commands: `.venv-mobile/bin/python -B -m unittest discover -s tests` passed 118. `.venv-livekit-v2/bin/python -B -m unittest livekit_v2.test_core livekit_v2.test_session` passed 8. `ruff check app livekit_v2 tests scripts` passed. Prompts were re-exported. No live call or paid request yet. Next: a listening test to choose 0.6B or 1.7B, then a phone rehearsal of the skit flow on both launchers.

Listening result, 2026-12-16: the presenter chose 0.6B, which is the default. Lines 5 and 7 sounded right, but "Hitarth" was mispronounced. Eight respelling candidates are in voices/compare-2026-12-16/4-hitarth-spellings/ for a listening pick. Once chosen, the spelling goes in app/pronounce.py RESPELL, for speech only.
Name pick, 2026-12-16: in round 2 (voices/compare-2026-12-16/5-hitarth-spellings-round2/) the presenter judged "Hitharth" perfect in both contexts. app/pronounce.py now maps Hitarth to Hitharth for speech only. Transcripts, prompts and the LLM context keep "Hitarth".

### 2026-12-16 · LiveKit V2 rehearsal with the new voice (recordings/livekit-v2-133q7ztw.wav)

The call followed every skit step in about 90 s. The longest pause inside an agent turn was 0.45 s, against 3.8 s before. Agent pitch was 130 to 150 Hz against 134 Hz in the reference. The agent spoke at 3.3 to 4.3 words/s against 2.27 in the reference. Speaker-stop to first agent audio was 1.38 to 2.93 s, mostly OpenAI response variance, with first voice audio at 0.31 to 0.42 s. Phone mic still clipped (66 samples), and "is it Shreyas?" was recognized as "is it serious?". Whisper heard "Vidhi" as "Viddy", matching the presenter's report. From 8 candidates in voices/compare-2026-12-16/6-vidhi-spellings/ the presenter picked "Vidhee", now mapped in app/pronounce.py for speech only. Pending the presenter's decision: a slower speech pace (samples in 7-slower-pace/), second-person address of the current speaker, and ending the call after a mutual goodbye.

### 2026-12-16 · Stage plot alignment (V2)

The presenter defined the plot. Shreyas calls Hitarth, and his audio is muffled on Zoom. Hitarth adjusts and is clear. On the same speakerphone, Shreyas tells Vidhi hers is muffled too. Vidhi blames her hair. Shreyas says to keep the hair and move the mic closer to her mouth. She does, then Shreyas confirms, wishes them luck for the Voice AI session and hangs up. Wording stays improvised. Pace stays at 1.0 (slower samples rejected).

Changes:
- Greeting is now "Hello Hitarth, this is Shreyas from IT." and the backup report is "your audio is a bit muffled".
- The prompt follows the plot steps, never raises hair first, addresses the current speaker as "you", and says goodbye only once both mics are clear.
- likely_speaker is the person Shreyas named last on the speakerphone, with introductions and handoffs taking precedence.
- In the Mini stage simulation, a completed adjustment clears Vidhi's mic at once, as docs/IT-SKIT.md already stated. A bare check still needs a retest.
- Auto hang-up: wrap_up() requires both mics clear and a goodbye line. V2 ends the room 1 s after LiveKit reports that reply played out uninterrupted. An interruption cancels the hang-up.

Verified: `.venv-livekit-v2/bin/python -B -m unittest livekit_v2.test_core livekit_v2.test_session` passed 10, including a real roomless AgentSession hang-up and a no-hang-up case. `.venv-livekit-v2/bin/python -B -m unittest tests.test_voice_quality` passed 13, including a replay of the plot through the stage logic. Two renders of the new greeting passed the take checker on the first take (voices/compare-2026-12-16/8-new-greeting/). No live call yet.

### 2026-12-16 · V1 (Pipecat) archived · LiveKit V2 is the only stack

The presenter chose V2 only. Everything removed was moved, not deleted, to archives/v1-pipecat-2026-12-16/ with relative paths kept. Moved: Start Call.command, utilities/IT Skit.command, utilities/VoiceTwin.command, app/pipeline.py, app/trace_hooks.py, app/realtime/turns.py, app/realtime/audio.py, app/main.py, app/demo.py, index.html, scripts/preflight.py, scripts/prepare_voice.py, requirements.txt, tests/test_browser.py, tests/test_voice_refresh.py, docs/MINI.md, docs/LIVE-DEBUG.md and benchmarks/. Pre-edit copies of every edited file are also in that folder. app/host.py keeps only the route helpers, app/planning.py only conversation_messages, and app/voice.py only load_voice (desktop CLIPS removed). app/recording.py now defaults to the SciPy resampler from livekit_v2/recording.py instead of soxr. V1-only test methods were archived, and the prompt-level check was ported to conversation_messages. Setup Mobile.command is V2-only: Qwen env, livekit-server, browser SDK, weights, `--check` and tests. No Ollama or .venv-mobile. Check Mobile.command uses .venv-livekit-v2. README, KT, ARCHITECTURE, IT-SKIT, MOBILE, CONVERSATION-CHECK and livekit_v2/README describe V2 only. pyproject.toml no longer pins Pipecat. Caches were cleared.

Requirement deviation, needs the presenter's decision: AGENTS.md asks for a tested local/browser fallback. The Gemma/Ollama mode and the desktop browser fallback ran on the archived V1 pipeline, so V2 currently has no live fallback beyond an announced prerecorded sample. Restore from the archive or build a V2 fallback if one is required. AGENTS.md still mentions Pipecat and was left unchanged. .venv-mobile (1.2 GB) is now unused. Only ruff is still run from it.

Verified under .venv-livekit-v2: `"./Start LiveKit V2.command" --check` passed. `-m unittest livekit_v2.test_core livekit_v2.test_session` passed 10. `-m unittest discover -s tests` ran 79 with 2 failures: test_conversation.test_outbound and test_delivery.MiniV3.test_scene still assert the pre-plot prompt wording and the old rule that Vidhi's first completed adjustment stays muffled. They are pending updates from the plot change, not from the archive. Ruff passed. zsh -n passed for all launchers.

### 2026-12-16 · Final cleanup and simplified layout

The 20:00 rehearsal followed the plot, but Shreyas did not hang up. The simulated Zoom feedback missed "I'm checking my microphone" and credited Vidhi's "is it working?" to Hitarth, so Vidhi never cleared. Fixes:
- The stage logic now recognises checking or adjusting "my mic", "is it working/fine/better" and bringing the mic "closer", including "trying to".
- wrap_up() also accepts a goodbye once Shreyas has already brought Vidhi in.
- Step 3 tells Vidhi only that her mic is muffled, with no fix until she answers.
- The take checker accepts near spellings for names (Hitharth ~ Hitarth). It requires the key words IT, AI, Zoom and the names, so a greeting heard as "from IP" is retaken.
That call is now a regression test.

At the presenter's request, the following were deleted permanently (no Git): archives/ (including the V1 Pipecat archive above), .venv-mobile, .uv-cache, caches, old voice references, the voices/compare-2026-12-16 listening sets, recordings/ and transcripts/.

The layout was merged:
- livekit_v2/ → app/ (host.py→main.py, agent.py, core.py→speech.py, recording.py→call_recording.py, smoke.py), and its tests → tests/.
- mobile/ → app/web/.
- Launchers are now Start Call.command, Setup.command and Check Network.command at the root.
- requirements.txt is at the root.

Verified: `"./Start Call.command" --check` passed. `.venv-livekit-v2/bin/python -B -m unittest discover -s tests` passed 91. `uvx ruff check app tests scripts` is clean after import-order fixes. Deviation stands: no local or browser live fallback. Only a clearly labelled prerecorded sample remains, and it still has to be recorded with the final voice.

### 2026-12-16 · Rehearsal 20:08 (recordings/livekit-v2-bkmd8hqe.wav)

The plot ran end to end. Auto hang-up worked: the full goodbye played ("…and goodbye") and the room closed about 1 s after playout. Mic clipping dropped to 0 samples after the presenter lowered the level. An early reply at Vidhi's mid-thought pause was cancelled before playback, so no repetition was audible.

Two issues, both fixed in the prompt:
- Hitarth's opener was recognized as "Oh, he's actually Shreyasbhai", and Shreyas answered "Ah yes, Shreyas on the line". The prompt now says to answer greetings or "is it you?" simply, for example "Yes, it's me" or "Hi Hitarth".
- The agent invented the quip "Small shift, big drama, Zoom is being picky today" after repeating the fix. The persona's "subtle sense of humour" and STYLE's "let humour come through the words" were removed. The prompt now forbids invented jokes and one-liners and says a short reply is enough when there's nothing new.

Tests: 92 passed (`.venv-livekit-v2/bin/python -B -m unittest discover -s tests`). Ruff is clean and the prompts were re-exported.

### 2026-12-16 · Hard guard against invented jokes

The presenter wants no jokes at all, so prompt wording alone was not enough. `on_task()` in app/realtime/delivery.py runs in stream_plan after the safety corrections and before speech. A reply's first sentence always passes. Every later sentence must contain a mic-check task word (mic, audio, clear, muffled, hair, closer, mouth, check, session, luck, bye and similar; "Zoom" alone does not count), otherwise it is dropped and logged. It was checked against 9 real rehearsal replies: the quip "Small shift, big drama, Zoom is being picky today." is dropped, and every task line and goodbye passes unchanged. Limit: a joke as the very first sentence is governed by the prompt rules only. Tests: 95 passed, including a mocked stream where the quip never reaches emit. Ruff is clean.

### 2026-12-17 · Local Wi-Fi mode without Tailscale

The presenter's office laptop cannot install Tailscale; Homebrew and Python are allowed. Added app/lan.py. `VT_NETWORK=auto` (default) uses Tailscale when connected, otherwise the Mac's private default-route IPv4 (`local`); `tailscale` or `local` force a mode, and `VT_LAN_IP` overrides the address. Local mode replaces Tailscale Serve with an in-process TLS byte proxy on <ip>:8443→127.0.0.1:7861 and <ip>:9443→7880, and LiveKit uses the Wi-Fi IP as node_ip. A live host showed LiveKit media already listening on every interface (UDP 7882, TCP 7881). The certificates come from the system openssl: a local CA (397 days, critical name constraints to 10/8, 172.16/12, 192.168/16, owner-only files in .mobile/tls) and a 90-day server certificate per IP. The pairing page adds a certificate QR served over plain HTTP on <ip>:8080, which serves only the public CA in DER. Startup checks both HTTPS routes with the CA before pairing.

Verified on this Mac: 99 tests passed, including real openssl certificates, the TLS proxy and the certificate download. Ruff is clean. HTTPS on 10.238.10.36 passed full hostname and name-constraint verification and was refused without the CA. Not yet verified: a phone call in local mode, including iOS/Android certificate trust and getUserMedia, and the office laptop itself. Risk: venue client isolation; use a phone hotspot.
