"""Export only static application prompts and a synthetic example."""

from pathlib import Path

from app import dialogue
from app.mic import READINGS
from app.planning import conversation_messages
from app.realtime import delivery
from app.skit import GREETING, OPENING_BACKUP, OPENING_TASK, SYSTEM
from app.state import Observations


def fictional(text):
    for real, alias in (("Shreyas", "Rohan"), ("Hitarth", "Arun"), ("Vidhi", "Mira")):
        text = text.replace(real, alias)
    return text


def render(anonymous=False):
    sample = "Vidhi here. What if we change the topic?"
    prompt = conversation_messages(
        [{"role": "user", "content": sample}], observations=Observations(greeting="emitted")
    )[0]["content"]
    sections = [
        "# VoiceTwin conversation prompts",
        "Names are fictional aliases."
        if anonymous
        else "Configured names. Use PROMPTS-REVIEW.md for external review.",
        "## System instructions shared by Gemma and Mini",
        "~~~text\n" + SYSTEM + "\n~~~",
        "## Mini V3 style and conditional corrections",
        delivery.STYLE,
        delivery.LANGUAGE,
        delivery.IDENTITY,
        "## Opening generation",
        OPENING_TASK,
        "Spoken greeting",
        "> " + GREETING,
        "Backup report",
        "> " + OPENING_BACKUP,
        "## Example runtime addition",
        "Synthetic caller turn",
        "> " + sample,
        "~~~text\n" + prompt.removeprefix(SYSTEM).strip() + "\n~~~",
        "Other fields may indicate an earlier introduction, a possible handoff, omitted or uncertain speech, earlier excerpts, interrupted audio duration or a recent phone level. Only emitted PCM is tracked. Up to 20 original user and assistant messages follow, including selected older caller statements.",
        "Possible phone level values",
        *READINGS.values(),
        "## One optional revision with history intact",
        dialogue.IDENTITY,
        dialogue.ROLE,
        dialogue.STAGE,
        dialogue.EVIDENCE,
        dialogue.RECALL,
        "## Whisper vocabulary",
        dialogue.NAMES,
        "Qwen receives cleaned speech and the local reference. There is no acting prompt. Explicit pauses and clear asides can bypass generation.",
    ]
    result = "\n\n".join(sections) + "\n"
    return fictional(result) if anonymous else result


if __name__ == "__main__":
    for anonymous, filename in [(False, "PROMPTS.md"), (True, "PROMPTS-REVIEW.md")]:
        (Path("docs") / filename).write_text(render(anonymous), encoding="utf-8")
