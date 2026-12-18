"""Summarize per-turn timings from transcripts/livekit-v2-*.json. Offline, text-free.

    .venv-livekit-v2/bin/python -B -m scripts.latency_report [folder] [--since NAME]

Timings come from LiveKit state events on the Mac, so they exclude the phone network
and playout buffer. They also start at LiveKit's "user stopped speaking" event, which
fires after the VAD's min_silence_duration, so add that (0.29 s) for the true figure.
"""

import glob
import json
import statistics
import sys

STAGES = (
    "end→STT",
    "STT",
    "headers",
    "first-delta",
    "first-unit",
    "TTS-wait",
    "TTS",
    "silence→output",
    "silence→content",
)
OUTLIER_MS = 3000


def load(folder="transcripts", since=""):
    turns = []
    for path in sorted(glob.glob(f"{folder}/livekit-v2-*.json")):
        if path.rsplit("/", 1)[-1] < since:
            continue
        with open(path) as f:
            data = json.load(f)
        info = data.get("turns_info") or []
        for i, values in enumerate(data.get("turns_ms", [])):
            turns.append((path, values, info[i] if i < len(info) else {}))
    return turns


def pct(values, q):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def unexplained(values):
    """Time the reply spent outside STT, first model unit and first TTS audio."""
    total = values.get("silence→content", values.get("silence→output"))
    parts = [values.get(k) for k in ("STT", "first-unit", "TTS")]
    if total is None or None in parts:
        return None
    return total - sum(parts)


def report(turns):
    lines = [f"{len(turns)} turns"]
    for stage in STAGES:
        v = [t[stage] for _, t, _ in turns if stage in t]
        if len(v) >= 3:
            lines.append(
                f"{stage:>16}  n={len(v):<3} median {statistics.median(v):6.0f}  "
                f"p90 {pct(v, 0.9):6.0f}  max {max(v):6.0f} ms"
            )
    cached = [(i.get("input_tokens"), i.get("cached_tokens")) for _, _, i in turns if i]
    if cached:
        lines.append(
            f"prompt tokens: median {statistics.median(a for a, _ in cached):.0f}, "
            f"cached in {sum(1 for _, b in cached if b)} of {len(cached)} requests"
        )
    slow = [
        (path, t, unexplained(t))
        for path, t, _ in turns
        if (t.get("silence→content", t.get("silence→output")) or 0) > OUTLIER_MS
    ]
    for path, t, gap in slow:
        shown = {k: round(v) for k, v in t.items()}
        lines.append(
            f"slow turn {path.rsplit('/', 1)[-1]}: unexplained {gap or 0:.0f} ms · {shown}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    args = sys.argv[1:]
    since = args[args.index("--since") + 1] if "--since" in args else ""
    folder = next((a for a in args if not a.startswith("--") and a != since), "transcripts")
    print(report(load(folder, since)))
