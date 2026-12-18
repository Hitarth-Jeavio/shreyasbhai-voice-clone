"""Text sent only to the speech model. Transcripts and the LLM context keep the original wording."""

import re

# Name respellings, added only after a listening check shows they help.
# 2026-12-17: the presenter picked "Hitarthh" (hi-TARTH, breathy ending) by ear over "Hitharth".
# 2026-12-17: "Vidhi" is spoken as written; "Vidhee" stressed the wrong syllable (vi-DHEE).
RESPELL = {"Hitarth": "Hitarthh"}
ACRONYMS = {"IT": "I.T.", "AI": "A.I.", "PC": "P.C."}


def spoken_form(text):
    for word, spoken in ACRONYMS.items():
        # Absorb a following period so "from IT." does not become "I.T..".
        text = re.sub(rf"\b{word}\b\.?", spoken, text)
    for word, spoken in RESPELL.items():
        text = re.sub(rf"(?i)\b{word}\b", spoken, text)
    return text
