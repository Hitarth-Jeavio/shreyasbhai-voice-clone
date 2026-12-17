# VoiceTwin — Codex Repository Instructions

## Mission
Build a lean, reliable live AI Meetup POC: a real phone conversation between the presenter and an AI using the presenter's authorized cloned voice. Target MacBook Air M5, 16 GB unified memory. Demo success is more important than production completeness.

## Source of truth
Read docs/SPEC.md and docs/PLAN.md before coding. SPEC defines requirements and acceptance criteria; PLAN defines execution order. Audit both against official library/provider documentation and actual local environment. Record proposed deviations and rationale in docs/PROGRESS.md. Do not silently change requirements.

## Engineering rules
- Work on native macOS, not cloud-only execution, for actual Apple Silicon benchmarks.
- Prefer existing Pipecat components and examples. Use minimal adapters only where required. Pin verified versions with uv.
- English first, one voice, one call direction, one concurrent session, in-memory context.
- No database, persistent memory, dashboard, RAG, MCP, general tool framework, Docker or microservices unless specifically approved.
- Local AI first; optimize measured bottlenecks. Use cloud alternatives only with approval and a verified cost/retention policy. No automatic paid fallback.
- Do not invent supported APIs, model capabilities, performance numbers or telephony eligibility. Read current official docs and test actual behavior.
- Keep blocking inference off async audio receive loop, bound queues, warm models and reject stale audio after interruptions. Clear remote playback as well as local queues.

## Execution and user approvals
1. Audit environment and dependency compatibility; establish telephony eligibility in parallel with local work.
2. Execute PLAN phases in order, completing independent tasks even if an external dependency is blocked.
3. Run tests and benchmarks, record evidence and update checklist only after verification.
4. Stop for user input when voice recordings, credentials, actual destination approval, provider registration, paid purchases or charged calls are necessary. Do not expose secrets or upload voice samples without approval.
5. Prepare a tested local/browser fallback and honest prerecorded backup procedure. Never fake a live result.

## Progress and quality
Maintain docs/PROGRESS.md with current phase, completed tasks, exact commands, test outcomes, measured latency/memory, voice quality feedback, costs, blockers, decisions and next actions. Distinguish mocked tests from hardware measurements and actual calls. Keep credentials, personal recordings and model cache out of Git; disable persistent transcripts and audio recording by default. Redact sensitive logging.

Definition of done: working actual phone call, dynamic cloned speech, natural interruption, rehearsed stage configuration and tested fallback, documented reproducible setup. See SPEC section 3 for measurable acceptance criteria. A local-only agent is a partial result if telephony is blocked. Avoid adding features that do not improve the live demo.
