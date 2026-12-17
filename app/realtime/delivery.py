"""Mini V3. Keep scene evidence separate from the shared phone's speaker."""

import re

from app.dialogue import clean
from app.realtime.context import aside
from app.state import stage_state

STYLE = """Use only conversational English, with the rhythm of an Indian colleague
on a quick phone call. No Hindi, Hinglish, translated phrases or phonetic accents.
Answer the point first, in one or two short sentences. No jokes or one-liners
of your own. No written laughs, sound effects or stage directions.
Give the mic result directly. Never infer a speaker from the mic being tested.
When unclear words would change your answer, ask one short clarifying question
before claiming an improvement. Distinguish a plan from a completed change.
Remember refusals and things already tried. If hair is in the way, suggest
moving the mic closer to the mouth instead. If the greeting was interrupted, briefly fill in
missing context only if useful. If asked whether you're AI, be explicit and honest."""

RECOVERY = "Sorry, could you say that last bit again?"
BUDGET = 3.2

# A narrow guard for accidental language switches observed in rehearsal.
SWITCH = re.compile(
    r"(?i)[\u0900-\u097f]|\b(?:aapka|aapki|aapko|isliye|karlo|kijiye|raha hai|raha tha|"
    r"aa rahi|kar do|ho jayega|theek hai|kar sakte|thoda sa)\b"
)
LAUGH = re.compile(r"(?i)\b(?:ha(?:[ -]?ha)+|he(?:[ -]?he)+|lol)\b[.,! ]*")
LANGUAGE = "Rephrase the reply entirely in natural English. Omit written laughter."
IDENTITY = "Answer directly and truthfully that this is AI playing Shreyas."


def spoken(raw):
    return clean(LAUGH.sub("", raw))


def revision(raw, latest):
    if SWITCH.search(raw):
        return LANGUAGE
    if re.search(r"(?i)\b(?:not (?:an? )?ai|real shreyas here)\b", raw) and not re.search(
        r"(?i)\b(?:not the real shreyas|not a human)\b", raw
    ):
        return IDENTITY
    if re.search(
        r"(?i)\b(?:are you|is this|is it)\b.{0,50}\b(?:ai|real shreyas|bot|human)\b", latest
    ) and not re.search(
        r"(?i)\b(?:ai|artificial intelligence|synthetic|simulated|automated)\b", raw
    ):
        return IDENTITY
    return ""


def pause(text):
    # Whisper sometimes drops the article in "wait for a minute".
    return aside(re.sub(r"(?i)\bwait for (minute|moment|second)\b", r"wait for a \1", text))


def unfinished(text):
    return bool(
        re.search(
            r"(?i)\b(?:can you|could you|would you|i mean|let me|i was|i'm going to)[,.… ]*$", text
        )
    )


FAREWELL = re.compile(r"(?i)\b(?:bye|goodbye|good luck|all the best|best of luck)\b")


def wrap_up(lines, history):
    """End the call after this reply: Shreyas said goodbye at the end of the plot.

    The end is reached when both simulated mics are clear, or once Shreyas has already
    brought Vidhi in. The regex tracker can miss natural phrasing, and the prompt forbids
    an early goodbye, so a missed phrase must not leave the call open.
    """
    if not FAREWELL.search(" ".join(lines)):
        return False
    stage = stage_state(history, mini_mode=True)[0]
    if all(v == "clear" for v in stage.values()):
        return True
    return any(
        m["role"] == "assistant" and re.search(r"(?i)\bvidhi\b", m["content"]) for m in history
    )


# Words that keep a sentence on the mic-check task. Zoom alone does not count:
# "Small shift, big drama, Zoom is being picky today." must not pass.
TASK = re.compile(
    r"(?i)\b(?:mic|microphone|audio|sound|sounds|hear|clear|clearer|muffled|hair|closer|"
    r"mouth|adjust\w*|check\w*|try|move|moving|clip|say|speak|words|again|fixed|"
    r"fine|better|working|session|luck|best|bye|goodbye|thanks|thank)\b"
)
SENTENCE = re.compile(r"(?<=[.!?])\s+")


def on_task(text, first):
    """Drop invented asides. A reply's first sentence always passes; later ones need a task word."""
    kept = [
        part
        for i, part in enumerate(SENTENCE.split(text))
        if part.strip() and ((first and i == 0) or TASK.search(part))
    ]
    return " ".join(kept)
