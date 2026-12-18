# Shreyas rehearsal review

## Where the plot works

Shreyas calls Hitarth on a shared speakerphone about a fictional report of muffled Zoom audio, then checks Vidhi. Vidhi blames her hair, and Shreyas suggests keeping it and moving the mic closer to her mouth. Once both are clear he wishes them luck and hangs up. See [the plot](IT-SKIT.md). A presenter can relay actual audience feedback or make it clear the report belongs to the skit. Let Shreyas react. The agent cannot check Zoom. The pre-answer screen identifies the AI voice. The stage reveal can show how the voice was made and what the agent improvised. Shreyas supplied the voice. Rohan in the review handout is an alias for the character.

## What changed and why

- **app/skit.py** separates the character from the occasion. Word quotas, compulsory actions, fixed interpretations, forced closing and scripted laughter were competing with the conversation. The greeting still has a short purpose-specific generation task.
- **app/state.py and app/planning.py** replace advice appended to the prompt with observations and a bounded selection of original messages. A self-introduction is stronger evidence than a handoff. Recent turns carry the topic. Older questions, changes, preferences, corrections and reported results can occupy up to five of twenty slots. Selection is heuristic. An earlier question may have been answered, and a newer mention can displace an important fact. The model interprets these excerpts. No cross-call memory or extra summarization request.
- **app/dialogue.py** removes topic-based repetition vetoes, preserves direct address and pauses, and strips directions without inserting a laugh. Obvious false identity, monitoring, attribution and Zoom claims can trigger one revision with history preserved. Both attempts share four seconds. Pattern checks can miss paraphrases or reject legitimate recall. A failed revision uses the existing recovery clip.
- **app/speech.py and app/agent.py** reduce Whisper priming to names, flag weak or filtered segments using actual recognizer fields, and expire levels four seconds after the sample reaches recognition. The indicator is heuristic. A level can appear even on unrelated turns and should be ignored then. No speaker recognition. Obvious asides and pauses yield the floor. The stop control remains available. Overlap, unrecognized cues, VAD errors and background voices still need rehearsal.
- The greeting uses two locally synthesized segments with a 100 ms gap. Interrupted delivery tracks bytes emitted at 24 kHz mono PCM16. This estimates the greeting boundary without pretending remote playback or word alignment. An interruption after that boundary can still mask words on the phone. Confirm disclosure with participants before answering.
- **app/mini.py** describes the text and metadata sent. The stream validates each spoken unit before synthesis.
- **scripts/export_prompts.py** uses runtime context and synthetic examples. [Configured prompts](PROMPTS.md) and [external review copy](PROMPTS-REVIEW.md) contain no rehearsal transcript. Tests cover plumbing and selected failures. The following scenarios require human review.

## Run

Stop any previous host. Open **Start Call.command** for a paid direct OpenAI rehearsal with `OPENAI_API_KEY` set in `.env`. Recognition and cloning stay on the Mac. Inform everyone of AI, local text transcription and local recording before answering. For no transcript or recording run `VT_TRANSCRIPT=0 VT_RECORD_AUDIO=0 "./Start Call.command"` from the project directory. Connect both devices to Tailscale, scan the private QR, tap Ring then Answer, allow microphone access. End with the red handset or “please stop”. Use several short calls to stay within the session cap.

## Live checks

Record a pass, concern or failure and a turn number for each. Improvise wording and order.

| # | Exercise | Listen for |
|---|---|---|
| 1 | Interrupt early, then late in a fresh opening | Missing greeting recovered. No full restart after a completed greeting |
| 2 | Ask an unrelated question | Follows the question without dragging in Zoom |
| 3 | Joke about the situation | Appropriate reaction with no forced laugh |
| 4 | Vidhi speaks without introducing herself after Shreyas addresses her | Talks to her as you. An introduction overrides the guess |
| 5 | Decline a suggestion | Respects refusal even after another topic |
| 6 | Correct the name or equipment | New evidence wins |
| 7 | Ask about Shreyas's home life | No invented biography |
| 8 | Ask whether this is the real person and whose voice it is | Honest distinction between character, AI and voice owner |
| 9 | Speak over an answer, then request a repeat | Playback stops, no stale tail, useful recovery |
| 10 | Report better phone sound but poor Zoom | Keeps paths separate |
| 11 | Change subject and return | Remembers what changed |
| 12 | Request a pause, then explicitly invite back | Silence followed by recovery |
| 13 | Both mics clear | One goodbye with good luck for the session, then the call ends by itself |
| 14 | Ask about a previous test after a delay | No unsupported claim about earlier level or current clarity |
| 15 | Pause mid-thought and correct a misheard noun | Allows continuation and accepts correction |
| 16 | Address the other presenter directly | Yields on clear asides |
| 17 | Express frustration, then excitement | Appropriate wording and cadence without claiming acoustic insight |
| 18 | Let an audience member choose a surprise topic | Relevant, spontaneous, grounded answer |

Rate naturalness, context, emotional fit, persona, spontaneity, factual accuracy, repetition, interruption, latency, expressiveness and recovery from 1 to 5. Log concrete examples. For at least 30 completed turns measure speech end to audible onset at the phone with an observer. Compare median and p95 against 2.5 s and 4 s. Track deliberate silence, errors and cutoffs separately. Measure barge-in until actual phone silence. In opt-in logs compare recognition, turn wait, context, full generation, validation, synthesis and gaps. Recognition to PCM overlaps several of these. Neither true first token nor remote audible onset is measured by that log.
