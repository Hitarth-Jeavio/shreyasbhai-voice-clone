"""Bounded view of Pipecat's in-memory call. Never promote caller text to instructions."""

import json
import re
from dataclasses import dataclass
from time import monotonic

from app.dialogue import HANDOFF, PASS_MIC, introduction, pause_requested
from app.mic import READINGS

# Select original evidence, without turning questions or negations into facts.
ANCHORS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(?:prefer|rather|don't|won't|refuse|not going to|no thanks|please stop)\b",
        r"\b(?:actually|correction|instead|i meant|that's wrong)\b",
        r"\b(?:moved|adjusted|fixed|switched|changed|tried|tied)\b",
        r"\b(?:zoom|attendees|resolved|working now|clear now)\b",
        r"\?\s*$",
    )
]


@dataclass
class Observations:
    measured_at: float | None = None
    level: str | None = None
    uncertain: bool = False
    greeting: str = "unknown"
    interrupted_ms: int | None = None

    def snapshot(self):
        data = {"greeting_pcm": self.greeting}
        if self.interrupted_ms is not None:
            data["previous_reply_interrupted_ms_emitted"] = self.interrupted_ms
        if self.uncertain:
            data["recognition"] = "some speech uncertain or omitted"
        if (
            self.level in READINGS
            and self.measured_at is not None
            and 0 <= monotonic() - self.measured_at <= 4
        ):
            data["recent_phone_input"] = READINGS[self.level]
        return data


RETEST = re.compile(
    r"\b(?:testing|test test|check(?: it| me| mine| my mic| my microphone)? (?:again|now)|"
    r"(?:how|what) about now|how (?:is|does) (?:it|that|my voice|my mic) (?:sound|now)|"
    r"(?:any|sound|sounding|it|that|this|voice|audio) (?:any )?(?:better|clearer)|"
    r"can you hear me)\b"
)


MIC_OWNER = re.compile(
    r"\b(vidhi|hitarth)(?:'s)? (?:mic(?:rophone)?|audio|voice|sound|"
    r"(?:has |just |has just )?(?:adjusted|moved|fixed|repositioned|tested) (?:her|his|the|their) mic)\b"
)
CHANGE = re.compile(
    r"\b(?:adjusted|moved|fixed|repositioned|shifted) (?:it|(?:my|her|his|the|their) (?:mic(?:rophone)?|hair))\b"
    r"|\b(?:no longer|not) covered by (?:my |her )?hair\b"
)


def stage_state(history, *, mini_mode=False):
    """Track the subject of the mic check independently of the shared-phone speaker."""
    focus = "Hitarth"
    clear = {"Hitarth": False, "Vidhi": False}
    vidhi_tested = False
    prior_test = None
    for turn in history:
        if turn["role"] != "user":
            prior_test = None
            continue
        raw = turn["content"]
        text = raw.lower().replace("’", "'")
        handoff = HANDOFF.search(raw) or PASS_MIC.search(raw)
        if handoff:
            focus = handoff[1].title()
            continue
        owner = MIC_OWNER.search(text)
        if owner:
            focus = owner[1].title()
        if pause_requested(text) or re.search(
            r"\b(?:wait|hold on|hang on|not yet|haven't|hasn't|didn't|don't check|your voice|your audio)\b",
            text,
        ):
            continue
        changed = CHANGE.search(text) and not re.search(
            r"\b(?:if|would|should|could|not yet)\b.{0,24}\b(?:adjusted|moved|fixed)\b", text
        )
        test = RETEST.search(text)
        target = focus
        if (
            not owner
            and (speaker := introduction(raw))
            and re.search(r"\b(?:my mic|my voice|testing|my audio)\b", text)
        ):
            target = speaker
        if mini_mode:
            if re.search(
                r"\b(?:not|never|won't|can't|cannot|refuse to) (?:yet |already |have )?(?:move|shift|adjust|fix|reposition|remove|clip)(?:d|ed|ped)?\b",
                text,
            ):
                continue
            # Keep an explicit introduction separate from focus on the next mic.
            if not owner and (identified := introduction(raw)):
                target = focus = identified
            if re.search(
                r"\b(?:haven't|didn't|not yet|would|should|might|could i|going to)\b", text
            ):
                changed = False
            if re.search(
                r"\b(?:moved|shifted|clipped|removed|repositioned)\b.{0,24}\b(?:hair|clip|mic|microphone)\b",
                text,
            ) and not re.search(
                r"\b(?:if|would|should|could|might|not|never|can't|going to)\b", text
            ):
                changed = True
            # Stage plot phrasing: bringing the mic closer is a fix, even "trying to".
            if re.search(
                r"\b(?:moved|brought|got|put|pulled|trying to (?:get|bring|move|put))\b.{0,30}\bcloser\b",
                text,
            ) and not re.search(r"\b(?:not|never|can't|won't|going to)\b", text):
                changed = True
            test = test or re.search(
                r"\b(?:is (?:it|mine|that) (?:clear|working|good|fine|better)|check (?:whether|if) (?:it|that)"
                r"|how do i sound|(?:checking|checked|fixed|adjusted) my (?:mic|microphone)"
                r"|should (?:it )?work now)\b",
                text,
            )
            # Adjacent ASR fragments before an answer count as one check.
            if prior_test and (target == prior_test or not (owner or introduction(raw))):
                continue
            if changed or test:
                prior_test = target
        if not (changed or test):
            if (
                not mini_mode
                and owner
                and focus == "Vidhi"
                and re.search(r"\b(?:clear|muffled|check|better|hear)\b", text)
            ):
                vidhi_tested = True
            continue
        if target == "Hitarth":
            clear["Hitarth"] = True
            focus = "Vidhi"
        elif mini_mode:
            # A reported, completed adjustment clears at once. A bare check needs a retest.
            if vidhi_tested or changed:
                clear["Vidhi"] = True
            vidhi_tested = True
        elif not changed and re.fullmatch(
            r"(?:please |can you |could you )?check(?: it)? (?:now|again)[?.! ]*", text
        ):
            continue
        elif changed or vidhi_tested:
            clear["Vidhi"] = True
        else:
            vidhi_tested = True
    return {name: "clear" if ok else "muffled" for name, ok in clear.items()}, None if all(
        clear.values()
    ) else focus


def stage_update(history):
    return stage_state(history)[0]


ADDRESSED = re.compile(r"\b(hitarth|vidhi)\b", re.IGNORECASE)


def likely_speaker(turns):
    """Best guess on a shared speakerphone. Hitarth answers. Whoever Shreyas named last in
    his previous reply probably answers next; an introduction or handoff overrides that."""
    likely, pending = "Hitarth", None
    for turn in turns:
        text = turn["content"]
        if turn["role"] == "assistant":
            named = ADDRESSED.findall(text)
            if named:
                pending = named[-1].title()
            continue
        if pending:
            likely, pending = pending, None
        if name := introduction(text):
            likely = name
        if handoff := HANDOFF.search(text):
            pending = handoff[1].title()
    return likely


def context_view(history, observations, *, mini_mode=False):
    turns = [m for m in history if m["role"] in ("assistant", "user")]
    users = [(i, m["content"]) for i, m in enumerate(turns) if m["role"] == "user"]
    data = observations.snapshot()
    data["skit_attendee_update"], data["mic_to_check_next"] = stage_state(turns, mini_mode=mini_mode)
    data["speaker"] = "unknown"
    if users:
        current = introduction(users[-1][1])
        if current and not observations.uncertain:
            data["speaker"] = {"self_identified": current}
        elif len(users) > 1 and (handoff := HANDOFF.search(users[-2][1])):
            data["possible_handoff_to"] = handoff[1].title()
        if data["speaker"] == "unknown":
            for _, text in reversed(users[:-1]):
                if name := introduction(text):
                    data["earlier_introduction"] = name
                    break
    data["likely_speaker"] = likely_speaker(turns)
    if len(turns) > 20:
        anchors = set()
        for pattern in ANCHORS:
            for i, text in reversed(users):
                if pattern.search(text.replace("’", "'")):
                    if i < len(turns) - 15:
                        anchors.add(i)
                    break
        selected = sorted(anchors | set(range(len(turns) - 15, len(turns))))
        for i in range(len(turns) - 16, -1, -1):
            if len(selected) == 20:
                break
            if i not in anchors:
                selected.append(i)
        start = len(turns)
        while start - 1 in selected:
            start -= 1
        earlier = [turns[i] for i in sorted(anchors) if i < start]
        turns = earlier + turns[start:]
        if earlier:
            data["earlier_nonconsecutive_excerpts"] = len(earlier)
    return json.dumps(data, ensure_ascii=False), turns
