# VoiceTwin — Live AI Meetup Implementation Plan

Version 2.0 | Companion to [SPEC.md](SPEC.md)

## 1. Delivery strategy
Build a reliable stage POC rather than a general-purpose production system. Execute on the actual M5 Mac. Test the highest-risk items immediately: eligible PSTN route, recognizable cloned voice through telephone bandwidth, and combined inference latency. Prefer existing Pipecat examples and adapters. Estimates are engineering effort only, not deadlines or guarantees; account approval and troubleshooting are excluded.

| Phase | Outcome | Indicative effort |
|---|---|---:|
| 0 | Environment and feasibility audit | 1–2 h |
| 1 | Cloned voice benchmark | 2–3 h |
| 2 | Local dynamic conversation | 2–4 h |
| 3 | Real telephone conversation | 2–4 h |
| 4 | Latency and interruption tuning | 2–3 h |
| 5 | Rehearsals and stage fallback | 1–2 h |
| Total | Demo-ready POC | 10–18 h |

Telephony onboarding runs in parallel with local development, but no external call or purchase without user approval. Maintain docs/PROGRESS.md with status, exact commands, evidence, benchmark results and blockers. Check boxes only after actual verification.

## 2. Phase 0 — Environment and external feasibility
Requirements: SPEC R01, R09, R10, R11.

- [ ] Read SPEC.md and AGENTS.md; audit assumptions against installed hardware and official docs.
- [ ] Verify Apple Silicon architecture, macOS version, free disk and memory (`uname -m`, `sw_vers`, `sysctl hw.memsize`, `df -h`).
- [ ] Verify compatible Python/Pipecat/MLX/TTS versions before installation; record versions and model IDs.
- [ ] Install missing approved free dependencies (e.g. `brew install uv ffmpeg portaudio`; Ollama from official distribution). Avoid reinstalling existing packages.
- [ ] Create native uv project and lock dependencies; add pytest, pytest-asyncio and Ruff.
- [ ] Verify Metal/MLX acceleration and local Ollama inference with a small quantized model; disable extended thinking where supported.
- [ ] Establish private `.env` and gitignore for credentials, models, voice samples, logs and recordings.
- [ ] Ask presenter for authorized reference recording, target call number and telephony credentials when needed; never print secrets.
- [ ] Check provider eligibility, KYC, streaming features, pricing, number/verified caller ID and allowed call direction. Obtain approval before purchase or charged calls.
- [ ] Create minimal configuration, progress log and preflight script.

Exit: reproducible environment, local inference verified, external telephony status documented (pending approval is a blocker for Phase 3 only). No fabricated confirmations.

## 3. Phase 1 — Voice cloning proof
Requirements: R03, R04, R12.

- [ ] Enroll 60–90 s of presenter-authorized speech, select clean reference clips; prepare transcripts where required.
- [ ] Evaluate Chatterbox Turbo and Qwen3-TTS 0.6B Base on compatible Apple Silicon runtimes; if one is unsupported, document and use a viable candidate.
- [ ] Verify model license and actual language support. English first; optional code-mixing only after a separate test.
- [ ] Create enrollment and benchmark scripts. Generate at least ten varied phrases per candidate (short, long, names, numbers, questions, humor).
- [ ] Measure cold/warm first audio time, total synthesis time, audio duration, RTF and peak memory. Distinguish true streaming from phrase-based synthesis.
- [ ] Convert samples to provider's telephone format and decode them for comparison. Example offline conversion: `ffmpeg -i sample.wav -ar 8000 -ac 1 -c:a pcm_mulaw telephone.wav` (adjust to actual provider format).
- [ ] Ask presenter and two consenting listeners to score similarity/intelligibility 1–5. Retain only consented test samples.
- [ ] Pick primary TTS by telephone quality and latency, not parameter count. Implement minimal adapter or existing integration.
- [ ] Generate cached AI disclosure, repeat request, error and goodbye clips.
- [ ] If local candidates fail, propose approved cloud cloned TTS; verify cost, quota and privacy before activation.

Exit: owner-approved voice, target >=4/5 listener scores, known latency/RTF and selected working TTS. If not met, report blocker and compare fallback rather than building around an unproven model.

## 4. Phase 2 — Local real-time conversation
Requirements: R02–R10.

- [ ] Benchmark MLX Whisper Base/Small with actual or simulated 8 kHz speech. Choose adequate recognition for presenter accent.
- [ ] Benchmark Qwen3 1.7B/4B through Ollama, with concise persona prompt and thinking disabled; choose smallest adequate option.
- [ ] Run STT, LLM and TTS simultaneously and measure memory pressure and warm latency.
- [ ] Start from an actual pinned Pipecat local audio/browser example. Integrate selected STT, LLM, TTS; avoid custom framework.
- [ ] Configure VAD, endpointing/Smart Turn, in-memory context and streaming phrase buffering.
- [ ] Add async-safe inference, bounded queues, generation IDs, cancellation and local playback clear.
- [ ] Add AI disclosure, stop command, max duration and idle timeout. Make context ephemeral.
- [ ] Implement console metrics and preflight checks; cache and warm models.
- [ ] Run eight or more consecutive turns, spontaneous question and at least three interruptions, using headphones.
- [ ] Write unit tests for configuration, generation invalidation, phrase buffering, timeout/cleanup and relevant audio conversion.

Exit: working local demo, no paid API usage in local mode, no stale playback, context coherent, measured latency and memory reported. This mode is retained as the stage fallback even if telephony fails.

## 5. Phase 3 — Real PSTN call
Requirements: R01, R02, R04, R07, R08.
Dependencies: eligible provider account, approved presenter phone, credentials, secure tunnel; Phase 2 pipeline functional.

- [ ] Confirm exact provider webhook and WebSocket schema, signing rules, audio format, clear/playback events and call API from official docs.
- [ ] Configure one call direction only: outbound preferred if available; inbound is acceptable.
- [ ] Implement minimal gateway with signed webhooks, short-lived stream tokens, call identity validation, single-session guard and idempotent cleanup.
- [ ] Use existing Pipecat provider serializer/transport. Configure actual sample rates; avoid double decoding/resampling.
- [ ] Expose only required endpoints via HTTPS/WSS tunnel. Verify ready state and callback URL.
- [ ] Test using mocked provider start/media/stop events and invalid signatures; mock results must not be described as real calls.
- [ ] With user approval, place a short call to the allowlisted phone and play prerecorded disclosure and test clip. Verify bidirectional audio and hangup.
- [ ] Connect dynamic pipeline; test full eight-turn call, barge-in and context after interruption.
- [ ] Verify provider clear removes already buffered speech; verify generation IDs reject stale chunks.
- [ ] Implement operator kill switch, five-minute default limit, duplicate event protection and cleanup on network loss.
- [ ] Record actual charged duration and cost; update ledger.

Exit: one genuine phone call with dynamically generated cloned replies and interruption handling. If KYC or route blocked, report it and use local/browser backup; no claims of PSTN success until an actual call is tested.

## 6. Phase 4 — Optimize and select live configuration
Requirements: R07, R10, R11 and SPEC acceptance targets.

- [ ] Measure at least 30 turns across multiple calls/local runs; identify transport and conditions for each sample. Include median and p95, not just best case.
- [ ] Measure turn detection, STT, first LLM token/phrase, first TTS audio, RTF, playback, speech-onset-to-stop and confirmed interruption-to-stop.
- [ ] Separate actual caller-side measurements from provider acknowledgement estimates and server-only timings.
- [ ] Tune endpointing and phrase boundaries; reduce output buffer, preload models, shorten responses, cache voice conditioning where supported.
- [ ] Test long pause mid-thought, short interjection, background noise, silent caller, hangup during generation, disconnect and TTS timeout.
- [ ] Run sustained 15-minute controlled test (use local mode or approved extended call limit); check memory, swap, queue sizes and thermal slowdown.
- [ ] If local mode misses thresholds, replace the measured bottleneck only with an approved cloud provider. Repeat same tests.
- [ ] Lock preferred and backup configs; do not switch models on stage without rehearsal.
- [ ] Verify no silent paid fallback and that all charges are authorized.

Exit: chosen stage configuration meets acceptance targets or exceptions are explicitly accepted by presenter; fallback validated. Reliability beats saving a small amount on demo day.

## 7. Phase 5 — Rehearsals and stage runbook
Requirements: all P0 and demo acceptance criteria.

- [ ] Perform three consecutive successful end-to-end rehearsals with selected configuration and stage-style phone audio.
- [ ] Test audience-facing PA routing and echo/feedback. Use acoustic separation or mixer routing; ensure agent hears presenter, not itself.
- [ ] Test venue network, mobile hotspot backup and public tunnel reconnect procedure.
- [ ] Test local/browser backup and record one successful real phone call with explicit consent if feasible; label as prerecorded.
- [ ] Prepare presenter prompt card, operator commands and stop procedure. Do not script every agent answer.
- [ ] Document exact startup commands, required secrets (names only), selected models, configuration and recovery steps in README.
- [ ] Run tests/lint, confirm no tracked credentials or voice files, document known issues.

### Suggested live conversation (presenter cues only)
1. Initiate actual call and let agent disclose its AI identity.
2. Ask who it is and how it feels to sound like the presenter.
3. Ask a playful question about AI engineering or the meetup.
4. Interrupt a longer answer and ask a different question.
5. Ask an unprepared audience-suggested question within appropriate boundaries.
6. Ask what technologies enable the conversation; end the call.

The agent generates answers dynamically. Avoid confidential facts, identity impersonation, sensitive audience data and risky jokes. Do not claim cached greeting clips are dynamically synthesized.

### Pre-stage checklist
- [ ] Mac plugged in, sleep disabled during demo, unnecessary applications closed.
- [ ] Models warm, selected configuration loaded, readiness green, no previous active session.
- [ ] Tunnel reachable, credentials valid, balance/quotas sufficient, destination allowlisted.
- [ ] Phone charged, cellular service working, speaker/PA and microphone levels checked.
- [ ] Operator terminal open, kill switch tested, backup transport ready.
- [ ] Presenter and audience disclosure prepared; recording disabled unless consented.

### Failure decision tree
| Symptom | Action |
|---|---|
| Phone does not connect | One controlled retry after checking provider status; then use local/browser demo |
| Slow replies during rehearsal | Select pretested approved hybrid configuration before stage |
| Slow replies on stage | End affected call safely; move to pretested fallback rather than debugging live |
| Echo / repeated false interruptions | Reduce speaker feedback or use alternate tested audio routing; stop if unresolved |
| Tunnel or network failure | Use tested alternate network or local demo |
| All live modes fail | Show consented prerecorded call, explicitly identify it as recording |

## 8. Minimal test matrix
| Test | Expected result |
|---|---|
| Unauthorized call destination | Rejected without provider request |
| Invalid webhook/token | Rejected |
| Two simultaneous sessions | Second rejected/busy |
| 8 kHz audio conversion | Correct sample rate, duration, format |
| Long pause | No premature reply in calibrated scenario |
| Interrupt mid-sentence | Local and remote queue cleared; stale chunks discarded |
| Hangup during synthesis | Tasks cancelled/invalidated and session released |
| Duplicate stop event | No duplicate cleanup error |
| LLM/TTS timeout | Cached apology or graceful end |
| Paid provider configured in local mode | Refused; no network spend |
| Local/browser fallback | Dynamic cloned conversation works |
| Actual PSTN | Real phone hears cloned dynamic speech |

## 9. Evidence and release checklist
Record selected model IDs/versions, runtime versions, benchmark commands/results, listening ratings, three rehearsal outcomes, actual phone direction/provider, cost ledger, known limitations and privacy decisions. Never mark a phase complete based solely on generated code. Provide exact reproduction commands in README. Do not add database, frontend, RAG, MCP or multi-call support just to fill time.

Definition of done: SPEC section 3 passes, or deviations are explicitly documented and accepted; real call verified by presenter; fallback ready; no unresolved critical safety, billing or reliability issues. If PSTN access remains blocked, label deliverable local POC only.
