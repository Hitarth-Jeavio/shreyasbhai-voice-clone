import re

NAMES = "Hitarth, Vidhi, Shreyas, Shreyasbhai."


def names(text):
    # Only normalize a name in an explicit introduction.
    return re.sub(r"(?i)\b(i'm|this is|i am) (?:vd|vidi|vidhee)\b", r"\1 Vidhi", text)


def clean(text):
    if "<think>" in (text or "") and "</think>" not in text:
        return ""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL)
    text = re.sub(
        r"^\s*(?:shreyas(?:\s*bhai)?|it|agent|assistant)\s*:\s*", "", text, flags=re.IGNORECASE
    )
    text = re.sub(
        r"(?i)<[^>]+>|\[[^\]]*\]|\([^)]*\)|\*+(?:laughs?|chuckles?|sighs?|pauses?)\*+", "", text
    )
    text = text.replace("*", "")
    text = re.sub(
        r"^(?:the )?latest (?:attendee )?update(?: says(?: that)? |[:,] +)(?=\w)",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\bshreyas\s*bhai\b", "Shreyas", text, flags=re.IGNORECASE)
    text = re.sub(r"[;；]\s*", ". ", text).replace("…", "...")
    text = re.sub(r"(?<!\d):\s*", ", ", text)
    text = text.replace("’", "'").replace("—", ", ").replace("–", ", ")
    text = re.sub(r"[^a-zA-Z0-9.,?!' :\-]+", " ", text)
    text = re.sub(r"([!?])\1+", r"\1", text)
    text = re.sub(r" +([.,?!])", r"\1", " ".join(text.split())).strip(" -,")
    return text[:1].upper() + text[1:]


INTRO = re.compile(
    r"\b(?:this is|i am|i['’]m|it['’]s) (vidhi|hitarth)\b|\b(vidhi|hitarth) (?:here|speaking)\b",
    re.IGNORECASE,
)
HANDOFF = re.compile(
    r"\b(?:passing (?:it|the (?:mic|phone)) to|over to|handing (?:it|the phone) to) (vidhi|hitarth)\b",
    re.IGNORECASE,
)


def introduction(text):
    found = {(m[1] or m[2]).title() for m in INTRO.finditer(text)}
    return found.pop() if len(found) == 1 else None


def unsupported_recall(line, turns):
    """Catch newly invented topics attributed to the caller, ignoring agent guesses."""
    recall = re.search(
        r"\b(?:you (?:mentioned|said|were (?:saying|talking|discussing))|"
        r"we were (?:discussing|talking about))\s*([^?.!]+)",
        line,
        re.IGNORECASE,
    )
    if not recall:
        return False
    words = set(re.findall(r"[a-z]{4,}", recall[1].lower())) - {
        "about",
        "that",
        "what",
        "were",
        "your",
        "right",
        "earlier",
        "just",
        "before",
    }
    evidence = " ".join(m["content"].lower() for m in turns if m["role"] == "user")
    return bool(words and words.isdisjoint(re.findall(r"[a-z]+", evidence)))


ROLE = "Reply briefly as Shreyas from IT. Skip unsolicited assistant introductions. Answer any identity question truthfully."
IDENTITY = "Use Shreyas as your given name. Answer identity questions honestly without guessing whose recording was used."
EVIDENCE = (
    "That observation or action lacks evidence. Use only the available reports and phone input."
)
RECALL = "Check the attribution against what the callers actually said. Keep the conversation in context."


STAGE = "Use the supplied skit attendee update for the mic check. Relay the result briefly without discussing access."


def correction(line, turns, *, stage=None):
    text = line.lower().replace("’", "'")
    if re.search(
        r"\b(?:shreyas is (?:the |my |a )?nick ?name|my nick ?name is shreyas|"
        r"(?:ai|digital) (?:version|copy|clone) of shreyas|"
        r"i(?:'m| am) (?:the real shreyas|(?:a )?(?:real )?human|not (?:an? )?ai)|"
        r"no[, ]+i(?:'m| am) (?:the )?real|(?:using|cloned) shreyas's voice)\b",
        text,
    ):
        return IDENTITY
    latest = next((m["content"] for m in reversed(turns) if m["role"] == "user"), "")
    if (
        latest
        and re.search(
            r"\b(?:as (?:an? |your )?|i(?:'m| am) (?:just )?(?:an? |your )?)"
            r"(?:ai|artificial intelligence|language model|virtual assistant|digital assistant|assistant)\b"
            r"|\bthis is an ai voice demo\b|\bi(?:'m| am) here to assist you\b",
            text,
        )
        and not re.search(
            r"\b(?:ai|a\.i|artificial intelligence|bot|human|real|person|actually|assistant|"
            r"clone[d]?|robot|synthetic|automated|pretending|who are you|whose voice|your identity)\b",
            latest,
            re.IGNORECASE,
        )
    ):
        return ROLE
    if (
        stage
        and stage.get("Vidhi") == "clear"
        and re.search(
            r"\bvidhi(?:'s)?(?: (?:mic|voice|audio))? (?:is |sounds? )?(?:still )?muffled\b", text
        )
        and not re.search(r"\b(?:vidhi|still)\b.*\bmuffled\b", latest, re.IGNORECASE)
    ):
        return STAGE
    if (
        stage
        and re.search(
            r"\b(?:check|mic|microphone|muffled|testing|clear|better|now|adjusted)\b",
            latest,
            re.IGNORECASE,
        )
        and not re.search(
            r"\b(?:real|actual|actually|really|integrated|connected|simulated|pretend|integration)\b",
            latest,
            re.IGNORECASE,
        )
        and re.search(
            r"\b(?:can't|cannot|don't|no|unable to)\b[^.!?]{0,48}\b(?:zoom|feed|access)\b", text
        )
    ):
        return STAGE
    if re.search(
        r"\bi(?:'m| am) (?:just |still )?(?:monitoring|learning the flow)|"
        r"\bi (?:can see (?:you|your|the stage|both)|can hear (?:you |it )?(?:clearly )?on zoom|(?:just )?(?:checked|muted|adjusted|fixed) (?:your|the) (?:mic|zoom))\b|"
        r"\bi've (?:just )?(?:checked|verified) (?:the |your )?zoom",
        text,
    ):
        return EVIDENCE
    if not (stage and all(value == "clear" for value in stage.values())) and re.search(
        r"(?:^|[.!] +)(?:(?:great|yes|good)[, ]+)?(?:everyone on zoom can hear (?:you|both)|zoom (?:audio |sound )?is (?:now )?(?:clear|fixed|fine))\b[^?]*?(?:[.!]|$)",
        text,
    ):
        report = next(
            (
                m["content"].lower().replace("’", "'")
                for m in reversed(turns)
                if m["role"] == "user"
                and re.search(r"\b(?:zoom|attendees|audience)\b", m["content"], re.IGNORECASE)
            ),
            "",
        )
        if not re.search(r"\b(?:clear|fixed|fine|can hear)\b", report) or re.search(
            r"\?|\b(?:not|never|isn't|aren't|can't|muffled|unclear)\b", report
        ):
            return EVIDENCE
    if unsupported_recall(line, turns):
        return RECALL
    return ""


PASS_MIC = re.compile(
    r"\b(vidhi|hitarth)[, ]+(?:(?:can|could|would) you |please )?(?:check|test|try|adjust) (?:it|yours|your (?:mic|microphone))\b",
    re.IGNORECASE,
)


def pause_requested(text):
    s = text.lower().replace("’", "'").strip()
    return bool(
        re.search(
            r"\b(?:give (?:me|us)|wait(?: for)?) (?:a|one) (?:sec(?:ond)?|minute|moment)"
            r"(?:[, ]+(?:please|shreyas(?:bhai)?))*[.!?… ]*$",
            s,
        )
    )


def yield_floor(text):
    """High confidence asides only. Leave ambiguous requests to the conversational model."""
    s = text.lower().replace("’", "'").strip()
    if pause_requested(s) or (PASS_MIC.search(s) and "shreyas" not in s):
        return True
    s = re.sub(r"^(?:hey )?shreyas(?:bhai)?[, ]+", "", s)
    s = re.sub(r"[, ]+(?:please|shreyas(?:bhai)?)[.! ]*$", "", s)
    if re.fullmatch(r"(?:ok(?:ay)?[ ,]*)?(?:uh+|um+|hmm+)[.!… ]*", s):
        return True
    if re.fullmatch(
        r"(?:ok(?:ay)?[ ,]*)?(?:just a minute|one moment|give (?:me|us) a (?:second|minute|moment)|hold on|hang on|(?:please )?(?:be quiet|stay silent|wait|stop talking)(?: for (?:a )?(?:bit|moment|second|minute))?)[.!… ]*",
        s,
    ):
        return True
    return bool(
        re.match(
            r"^(?:(?:hey|ok|okay|well)[ ,]+)?(?:vidhi|hitarth|attendees|audience|everyone on zoom)[, ]+(?:please|can you|could you|would you|keep|stop|tell|try|move|tie|say|you're|you are)\b",
            s,
        )
    )
