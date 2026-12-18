# Call your AI twin from a phone

The Mac hosts the AI and a private LiveKit server. The phone runs the call page. No phone number, carrier API, LiveKit Cloud account or public tunnel is involved. This is a single-presenter demo.

## First-time setup

1. Install [Tailscale](https://tailscale.com/download) on the Mac and phone. Sign in to the same private network and connect both devices. Keep the Mac awake. Start on the same Wi-Fi. Tailscale provides a private route and a trusted HTTPS address for browser microphone access.
2. Double-click **Setup.command** in Finder. See [installation prerequisites](../README.md).
3. The installer prepares the pinned host and voice environments, installs the [LiveKit server](https://docs.livekit.io/transport/self-hosting/local/) through Homebrew, retrieves the pinned browser SDK from npm, checks its registry integrity and runs tests. No voice files are sent for setup.

## Each call

1. Open **Start Call.command** (paid OpenAI text generation). The launcher warms the models and starts private [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve) processes. If prompted, follow Tailscale’s private Serve activation instructions for your own network. HTTPS certificate issuance can publish the Mac’s DNS name in certificate transparency logs. Never enable public Funnel for this demo.
2. The Mac opens http://127.0.0.1:7862 with a one-use QR code. Keep the QR off the projector. Anyone on your private network who scans it first could use the voice. The page refreshes automatically. A code expires after three minutes.
3. Scan with your phone camera, open in Safari or Chrome, tap **Ring**, then **Answer**, then allow microphone access. If the phone blocks autoplay, tap **Tap to hear audio**. Inform participants about the AI voice and text handling before answering. Use headphones and leave the page in the foreground.
4. Test a spontaneous question, a follow-up, interruption and mute. Tap **Hang up**. Scan a new code for another call. Press Control-C in the launcher terminal to stop the services it started. The live session has a five-minute cap and a default 45-second idle timeout.
5. For a remote test, keep Tailscale connected and switch the phone to mobile data before scanning a new code. The Mac must stay online.

## Troubleshooting

- **Missing LiveKit or qrcode** — run the mobile setup again and inspect the first installation error.
- **Invite expired or busy** — finish any previous session and scan the current QR again. Reloading the mobile page loses the invite by design.
- **Page unreachable** — check both devices are on the same tailnet, MagicDNS and HTTPS are available, and Serve can use 8443 and 9443. The local pairing address only works on the Mac.
- **Could not join room** — check private routing to the Mac for LiveKit media on UDP 7882 or TCP 7881 and the signaling service on HTTPS 9443. Do not forward these ports on the public router.
- **No sound** — check phone audio routing and volume. Allow playback and microphone access. The browser playback signal is a readiness check, not proof the speaker was audible.
- **Models slow or unavailable** — run `"./Start Call.command" --check` for a no-key smoke check of Whisper, the Qwen worker and the session. Never represent a cached clip as a live exchange.

## If the phone says the site cannot be reached

Keep Start Call.command open. Double-click Check Network.command on the Mac. It prints only connectivity results. A functioning local server should report HTTP 200 for the phone page, pairing page and LiveKit. A local failure indicates a startup or shutdown issue. If those pass, check the two private Serve routes and the online phone count. HTTPS tests from the Mac alone cannot verify phone DNS or access. Open Tailscale on the phone, confirm the Mac is visible and connected, and scan a fresh QR. The pairing page on 127.0.0.1 is Mac-only. Avoid sharing the QR or its link.

## Full-screen call controls

Scan a fresh QR after a UI update. Tap the expand icon before calling, or tap the green Answer button to request fullscreen automatically. The expand icon at the top right stays available during the call if a permission prompt dismisses full screen. Availability depends on your mobile browser. The screen mimics a stock Android in-call layout: Speaker turns the incoming audio on or off, Mute controls your microphone and the red handset hangs up. Add call, Bluetooth, Keypad and More are decorative only. The phone's own volume and output device controls remain available.

## Keeping the screen awake

Ring and Answer request a browser screen wake lock over HTTPS. The status is no longer shown on screen, so the audience sees only the call. The lock is released on hang-up, page exit or an unanswered ring timeout. Returning to a visible call requests it again. Keep the call tab in front. If the browser does not grant the lock or the OS releases it, the screen may sleep mid-call. Before the show, extend the device screen timeout and turn off power saving, and confirm in rehearsal that the screen stays on for a full call. See [Screen Wake Lock API](https://developer.mozilla.org/en-US/docs/Web/API/Screen_Wake_Lock_API).

With rehearsal transcripts enabled, supported phones send cumulative received and lost packet counts, concealed audio samples, jitter and wake lock state to the Mac every two seconds. Compare increases around a reported dropout with the Mac’s PCM gap and interruption timestamps. These measurements do not prove what the speaker played. Missing metrics are marked na or omitted. The counters stay out of model requests.

## Answering on the Mac instead of a phone

The pairing page has an **Or answer on this Mac** button under the QR. It opens `http://127.0.0.1:7861/#<code>` in a new tab with the same one-time, three-minute invite. Loopback HTTP counts as a secure page for the microphone, and the browser connects straight to LiveKit on `127.0.0.1:7880`, so no certificate, Tailscale or Wi-Fi is involved. On a wide window the call screen is drawn as a handset in the middle. Click Ring, then Answer, and allow the microphone. Use Chrome or Safari. The Mac's built-in speakers and microphone rely on the browser's echo cancellation; headphones or a separate speaker are safer on stage. Only the Mac running the launcher can use this link.
