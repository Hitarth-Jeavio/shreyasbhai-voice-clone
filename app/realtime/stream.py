"""Responses SSE to validated spoken units. Never restart after dispatching audio."""

import asyncio
import json
import re
from time import monotonic

import httpx

from app.dialogue import correction
from app.live_debug import duration
from app.mini import EFFORT, MODEL, URL, drain_tail
from app.planning import conversation_messages
from app.state import stage_state

# Wait for whitespace and a following word. Hold short fragments and abbreviations.
BOUNDARY = re.compile(r"(?<=[.!?;])\s+(?=\S)")
# Qwen restarts intonation at every unit. Join short sentences ("Okay, great.") with
# the next one; a sentence this long or longer is dispatched immediately.
MIN_UNIT_WORDS = 8


def split_clause(text):
    for m in BOUNDARY.finditer(text):
        prefix = text[: m.start()]
        if len(prefix.split()) < MIN_UNIT_WORDS or re.search(
            r"(?:\b(?:mr|mrs|dr|ms|prof|etc)|\b\w)\.$", prefix, re.IGNORECASE
        ):
            continue
        if any(
            prefix.count(a) != prefix.count(b)
            for a, b in (("[", "]"), ("(", ")"), ("<think>", "</think>"))
        ):
            continue
        return prefix, text[m.end() :]
    return None, text


async def stream_plan(
    model, history, transcript=None, *, cloud, observations, trace, turn, emit, acknowledge=False
):
    if cloud is None or model != MODEL or model != cloud.model:
        raise ValueError("Unexpected lab configuration")
    messages = conversation_messages(history, observations=observations, mini_mode=True)
    system = messages[0]["content"]
    from app.realtime import delivery as mini
    from app.realtime.context import instructions

    system = instructions(system, messages[1:], style=mini.STYLE)
    if acknowledge:
        system += (
            '\nA brief spoken acknowledgement such as "Right, okay." may already have been '
            "said just before your reply. Start with the substance. Do not open with okay, "
            "right, alright or similar."
        )
    turns = messages[1:]
    stage = stage_state(history, mini_mode=True)[0]
    latest = next((t["content"] for t in reversed(turns) if t["role"] == "user"), "")
    started = monotonic()
    sent = 0
    status = "stream incomplete"

    def log(message):
        if trace:
            trace.log("LLM", message, turn)
        if transcript:
            transcript.note(model + " stream", message)

    async def dispatch(raw):
        nonlocal sent
        if issue := mini.revision(raw, latest if not sent else ""):
            return issue
        line = mini.spoken(raw)
        if not any(c.isalnum() for c in line):
            return ""
        # Safety checks see the full text first, then invented asides are dropped.
        reason = correction(line, turns, stage=stage)
        if reason:
            return reason
        kept = mini.on_task(line, first=not sent)
        if kept != line:
            log("Dropped an off-task sentence before speech")
        line = kept
        if not any(c.isalnum() for c in line):
            return ""
        if not await emit(line):
            raise StaleTurn
        if not sent and turn:
            turn.measure("first-unit", started)
        sent += 1
        log(f"Validated unit {sent} queued at {duration(started)}")
        return ""

    try:
        async with asyncio.timeout(mini.BUDGET):
            for attempt in range(2):
                payload = {
                    "model": model,
                    "instructions": system,
                    "input": [{"role": m["role"], "content": m["content"]} for m in turns],
                    "store": False,
                    "reasoning": {"effort": EFFORT},
                    "max_output_tokens": 384,
                    "stream": True,
                }
                if trace:
                    trace.requests += 1
                log(f"Streaming request {attempt + 1} · {len(turns)} history messages")
                requested = monotonic()
                first = True
                pending = reason = ""
                complete = False
                fresh = False

                async def connection(event, info):
                    nonlocal fresh
                    if event.endswith("connect_tcp.started"):
                        fresh = True

                opts = {"extensions": {"trace": connection}}
                async with cloud.client.stream("POST", URL, json=payload, **opts) as response:
                    log(
                        f"Response headers in {duration(requested)} · {'new connection' if fresh else 'no new TCP observed'}"
                    )
                    if turn:
                        turn.measure("headers", requested)
                    response.raise_for_status()
                    lines = response.aiter_lines()
                    async for line in lines:
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        event = json.loads(data)
                        kind = event["type"]
                        if kind == "response.completed":
                            complete = event["response"]["status"] == "completed"
                            usage = event["response"].get("usage") or {}
                            cached = (usage.get("input_tokens_details") or {}).get("cached_tokens")
                            if turn and usage.get("input_tokens") is not None:
                                turn.info["input_tokens"] = usage["input_tokens"]
                                turn.info["cached_tokens"] = cached or 0
                                log(f"Prompt {usage['input_tokens']} tokens · {cached or 0} cached")
                            if complete:
                                if pending.strip():
                                    reason = await dispatch(pending)
                                # Dispatch before draining so TTS can start immediately.
                                await drain_tail(lines)
                            break
                        if kind in (
                            "error",
                            "response.failed",
                            "response.incomplete",
                            "response.refusal.delta",
                        ):
                            break
                        if kind != "response.output_text.delta":
                            continue
                        delta = event["delta"]
                        if first and delta:
                            if turn and "first-delta" not in turn.values:
                                turn.measure("first-delta", requested)
                            log(f"First text delta {duration(requested)} · client TTFT proxy")
                            first = False
                        pending += delta
                        while True:
                            clause, pending = split_clause(pending)
                            if not clause:
                                break
                            reason = await dispatch(clause)
                            if reason:
                                break
                        if reason:
                            break
                if reason:
                    status = "rejected clause"
                    if sent or attempt:
                        break
                    log("Rejected before speech · one correction with history")
                    system += "\n" + reason
                    continue
                status = (
                    "ok"
                    if complete and sent
                    else "empty reply"
                    if complete
                    else "incomplete stream"
                )
                break
    except StaleTurn:
        status = "stale"
    except (TimeoutError, httpx.TimeoutException):
        status = "timeout"
    except httpx.HTTPStatusError as exc:
        status = f"HTTP {exc.response.status_code}"
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        status = "stream error"
    except asyncio.CancelledError:
        status = "cancelled"
        raise
    finally:
        if trace and turn:
            turn.measure("LLM", started)
        log(f"{status} · {sent} units dispatched · {duration(started)}")
    return sent, status


class StaleTurn(Exception):
    pass
