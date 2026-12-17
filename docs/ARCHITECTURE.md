# How VoiceTwin works

[Setup and troubleshooting](MOBILE.md) · [Phone UI](../app/web/index.html) · [Room access](../app/mobile.py) · [Mac launcher](../app/main.py) · [Agent](../app/agent.py)

## 1. Call flow

```mermaid
sequenceDiagram
    participant M as Mac
    participant P as Phone browser
    participant A as Private call API
    participant L as LiveKit server on Mac
    participant V as LiveKit Agents session
    M->>M: Load Whisper and Qwen3-TTS, pre-render checked greeting takes
    M-->>P: Scan one-use QR
    P->>P: Tap Ring then Answer and allow microphone
    P->>A: Redeem invite over secure WebSocket
    A-->>P: Short-lived token for one room
    P->>L: Join and publish microphone
    A->>V: Start agent with separate room token
    V->>L: Publish cloned voice track
    P->>A: Playback ready
    V->>L: Greeting and fictional Zoom report
    loop Each turn
        P->>L: WebRTC microphone audio
        L->>V: Silero VAD endpointing, then local Whisper
        V->>V: Stream GPT-5.4 mini reply, validate units, synthesize with Qwen
        V->>L: 24 kHz audio frames
        L-->>P: Play the reply
        opt Interruption
            V->>V: LiveKit cancels the reply and truncates history
        end
    end
    V->>V: Goodbye after both mics clear, then hang up
    M->>M: Save local recording and transcript, rotate QR
```

## 2. Services and technology

```mermaid
flowchart TB
    QR[Mac-only pairing page on 7862] -->|single-use invite| P[Phone browser and LiveKit JS]
    P <-->|HTTPS and call control on 8443| T[Tailscale Serve]
    T <--> API[FastAPI on 7861]
    P <-->|Room signaling on 9443| T
    T <--> LK[Self-hosted LiveKit on 7880]
    P <-->|WebRTC media over the private network| LK
    API -->|Start one session| AG[LiveKit Agents AgentSession]
    LK <-->|Two audio tracks| AG
    AG --> V[Silero VAD endpointing and interruption]
    V --> W[MLX Whisper Small]
    W --> C[Shreyas persona, simulated mic checks, likely speaker]
    C <-->|text and turn metadata| G[OpenAI GPT-5.4 mini]
    C --> B[Spoken text cleanup and pronunciation spellings]
    B --> S[Qwen3-TTS 0.6B MLX worker]
    R[Reference WAV and its transcript] --> S
    S -->|24 kHz speech| AG
```

**LiveKit** carries WebRTC audio between devices and, through LiveKit Agents, owns endpointing, history, reply scheduling and barge-in. The mobile WebSocket carries session control only. Tailscale is a separate private network dependency. Voice processing stays on the Mac.

Qwen3-TTS Base clones the voice from the authorized reference audio together with its exact transcript (ICL mode). The isolated worker sends raw 24 kHz mono speech over a socket pair. A bounded queue lets synthesis run ahead of playback. Interruptions invalidate older responses and queued packets. Rehearsal logs contain text and timings. The local stereo recording is on by default and can be disabled.
