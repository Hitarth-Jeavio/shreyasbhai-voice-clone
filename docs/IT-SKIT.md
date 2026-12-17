# Rehearsing Shreyasbhai

Open **Start Call.command** and scan the private QR. Tell both speakers about local text transcription and recording. Tap Ring, then Answer. The agent cannot inspect Zoom, see the presenters, identify speakers from audio, or independently measure clarity.

## The plot

Shreyas from IT calls Hitarth just before the Voice AI session. The phone is on speaker, so Vidhi joins without a handover.

1. Greeting: "Hello Hitarth, this is Shreyas from IT", plus the fictional report that his audio is muffled on Zoom.
2. Hitarth adjusts his mic and asks for a check. Shreyas says he's clear and, in the same reply, tells Vidhi hers sounds muffled too.
3. Vidhi suggests her hair. Shreyas says to keep it and move the mic a little closer to her mouth.
4. Vidhi does it and asks again. Shreyas confirms both are clear, wishes them luck for the session, says goodbye and hangs up by himself.

Wording is improvised by the model within these steps. The persona and steps live in [app/skit.py](../app/skit.py). Banter and "are you AI?" get a short honest answer, then Shreyas returns to the current step. Use the red handset or say "please stop" to end early.

## Simulated attendee updates

The Zoom feedback is a cue-based simulation in [app/state.py](../app/state.py), independent of actual sound. Hitarth's first recognized check or reported adjustment clears his mic, and the mic under test then moves to Vidhi. A completed adjustment reported for Vidhi ("I moved the mic closer") clears her mic at once. A bare status check without an adjustment needs a retest. Missed names, ambiguous checks and transcription errors can change the timing. Never rely on this for a real sound check.

On the shared speakerphone the agent treats the person it addressed last as the likely speaker. An introduction ("Vidhi here") overrides that.

## Listening check

Rehearse on the phone with the same sequence each time: greeting, Hitarth's check, Vidhi's hair line, Vidhi's retest, plus one joke and one "are you AI?". Afterwards compare `recordings/livekit-v2-*.wav` (phone left, agent right) with the text transcript in `transcripts/`. Keep the phone mic level low enough to avoid clipping, which causes misrecognition.

If live inference fails, any prerecorded sample must be announced as prerecorded before playing it. Never present it as live. Use the [live checks](CONVERSATION-CHECK.md) for broader rehearsals.
