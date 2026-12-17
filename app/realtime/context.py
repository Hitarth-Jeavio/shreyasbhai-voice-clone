"""Keep turn decisions separate from the conversation sent to Mini."""

import json
import os
import re
import tempfile
from pathlib import Path

from app.dialogue import yield_floor

ADDRESS = re.compile(
    r"(?i)(?:^|[.!?…,]\s*|\s+(?:hey|but|and|so|then)\s+)(?:hey\s+)?(shreyas(?:bhai)?|vidhi|hitarth)\s*[,!?:]\s*"
)
INCOMPLETE = re.compile(
    r"(?i)(?:\.{3}|…|\b(?:but|because|and|if|for|so|or|to|the|my|checking|adjusting|(?:moving|shifting|adjusting) (?:it|the mic)(?: \w+){0,2}))[, .]*$"
)
EVIDENCE = re.compile(
    r"(?i)\b(?:moved|shifted|adjusted|repositioned|tried|closer|near (?:my|the) mouth|away from|won't|refuse|no hairs?)\b"
)


def aside(text):
    if not yield_floor(text):
        return False
    addresses = list(ADDRESS.finditer(text))
    if addresses and addresses[-1][1].lower().startswith("shreyas"):
        tail = text[addresses[-1].end() :].strip()
        if tail:
            return yield_floor(tail)
    return True


def endpoint(text, acoustic, uncertain):
    if INCOMPLETE.search(text):
        return False
    if not uncertain and (
        text.rstrip().endswith("?")
        or re.fullmatch(
            r"(?i)(?:thank you|thanks|bye|goodbye)[.! ,]*(?:thank you|thanks)?(?: for .+)?[.! ]*",
            text.strip(),
        )
    ):
        return True
    return acoustic


def instructions(system, history, *, style):
    evidence = []
    for i, message in enumerate(reversed(history)):
        text = message["content"]
        if message["role"] != "user" or not EVIDENCE.search(text):
            continue
        signal = "possible change"
        if re.search(r"(?i)\b(?:won't|refuse|don't want|will not)\b", text):
            signal = "refusal"
        elif re.search(
            r"(?i)\b(?:now near|now closer|already moved|have moved|just moved|is near|no hairs? over)\b",
            text,
        ):
            signal = "reported new position"
        elif re.search(r"(?i)\b(?:moving|adjusting|going to|will try)\b", text):
            signal = "in progress or planned"
        evidence.append([i, signal])
    return (
        system
        + "\n"
        + style
        + "\nPossible adjustment evidence at message offsets from latest (0=current): "
        + json.dumps(evidence[:3])
    )


def outcome(turn):
    # Only known categories leave memory, never a free-form reason.
    return next(
        (
            key
            for key in (
                "empty segment",
                "no generation",
                "context cancelled",
                "output stopped",
                "interrupted",
                "reset before output",
                "session ended",
            )
            if turn.outcome.startswith(key)
        ),
        "other",
    )


def report(trace, directory="transcripts"):
    folder = Path(directory)
    folder.mkdir(mode=0o700, exist_ok=True)
    data = {
        "model": getattr(trace, "model", None),
        "requests": trace.requests,
        "overlaps": trace.barges,
        "packet_gaps": trace.gaps,
        "outcomes": [outcome(t) for t in trace.turns],
        "empty_overlaps": sum(
            t.overlap_input and t.outcome.startswith("empty segment") for t in trace.turns
        ),
        "browser_quiet_estimates_ms": trace.probe_samples,
        "turns_ms": [{k: round(v, 1) for k, v in t.values.items()} for t in trace.turns],
    }
    with tempfile.NamedTemporaryFile(
        "w",
        dir=folder,
        prefix="mini-v3-",
        suffix=".json",
        delete=False,
    ) as file:
        json.dump(data, file, indent=2)
        return Path(file.name)


def save_report(trace):
    if os.getenv("VT_LAB_REPORT") == "1":
        try:
            path = report(trace)
        except OSError:
            trace.log("WARN", "Could not save local timing report")
        else:
            trace.log("SUMMARY", f"Timing only · {path}")
