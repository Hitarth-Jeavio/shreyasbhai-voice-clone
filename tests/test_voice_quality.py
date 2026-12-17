import unittest

import numpy as np

from app.pronounce import spoken_form
from app.realtime.delivery import on_task, wrap_up
from app.skit import GREETING, OPENING_BACKUP, SYSTEM
from app.state import likely_speaker, stage_state
from app.takes import audit, best_take


def tone(seconds):
    t = np.arange(int(seconds * 24000)) / 24000
    return (0.2 * np.sin(2 * np.pi * 150 * t) * 32767).astype("<i2").tobytes()


def silence(seconds):
    return bytes(int(seconds * 24000) * 2)


LINE = "Hello, this is Shreyas from IT."


class Pronunciation(unittest.TestCase):
    def test_acronyms_spelled_for_speech_only(self):
        self.assertEqual(spoken_form(LINE), "Hello, this is Shreyas from I.T.")
        self.assertEqual(spoken_form("Are you AI?"), "Are you A.I.?")
        # Ordinary words and lowercase "it" stay untouched.
        self.assertEqual(spoken_form("Is it fine? Italy."), "Is it fine? Italy.")
        self.assertIn("Shreyas from IT", GREETING)

    def test_hitarth_respelled_for_speech(self):
        self.assertEqual(
            spoken_form("Okay Hitarth, and hitarth's mic."), "Okay Hitharth, and Hitharth's mic."
        )
        # Already-respelled text is not altered twice.
        self.assertEqual(spoken_form("Hitharth"), "Hitharth")

    def test_vidhi_respelled_for_speech(self):
        self.assertEqual(
            spoken_form("Much better now, Vidhi, and Vidhi's mic."),
            "Much better now, Vidhee, and Vidhee's mic.",
        )
        self.assertEqual(spoken_form("Vidhee"), "Vidhee")


class Takes(unittest.TestCase):
    def test_dead_air_rejected(self):
        pcm = tone(1) + silence(2) + tone(1)
        _, reason = audit(pcm, LINE, lambda _: LINE)
        self.assertIn("silence inside speech", reason)

    def test_wrong_words_rejected(self):
        _, reason = audit(tone(1.6), LINE, lambda _: "Hello there from Haiti")
        self.assertIn("words recognized", reason)

    def test_respelled_names_match_but_acronyms_stay_exact(self):
        line = "Hello Hitarth, this is Shreyas from IT."
        self.assertEqual(
            audit(tone(2), line, lambda _: "Hello Hitharth, this is Shreyas from IT.")[1], ""
        )
        _, reason = audit(tone(2), line, lambda _: "Hello Hitharth, this is Shreyas from IP.")
        self.assertEqual(reason, "key word missed: it")
        _, reason = audit(tone(2), line, lambda _: "Hello hit hard, this is Sharias from IP.")
        self.assertIn("words recognized", reason)

    def test_good_take_passes(self):
        self.assertEqual(audit(tone(1.6), LINE, lambda _: LINE)[1], "")

    def test_retries_then_keeps_best(self):
        renders = iter([tone(1) + silence(3) + tone(1), tone(1.6)])
        notes = []
        pcm = best_take(lambda _: next(renders), LINE, lambda _: LINE, notes.append)
        self.assertEqual(pcm, tone(1.6))
        self.assertEqual(len(notes), 2)

    def test_falls_back_to_best_scored(self):
        bad = [tone(1) + silence(3) + tone(1), tone(1) + silence(1.5) + tone(1)]
        renders = iter(bad + [bad[0]])
        notes = []
        pcm = best_take(lambda _: next(renders), LINE, lambda _: LINE, notes.append)
        self.assertEqual(pcm, bad[1])
        self.assertIn("No take passed", notes[-1])


def you(text):
    return {"role": "user", "content": text}


def shreyas(text):
    return {"role": "assistant", "content": text}


# The agreed stage plot, as Whisper would transcribe it.
PLOT = [
    shreyas(GREETING + " People on Zoom are saying your audio is a bit muffled."),
    you("Oh, okay Shreyasbhai, let me fix it. I'll make it proper."),
    shreyas("Sure, say a few words once you've adjusted it."),
    you("I've adjusted my mic. How is it now?"),
    shreyas("You're clear now, Hitarth. Vidhi, your audio sounds a bit muffled too."),
    you("Oh, maybe it's my hair, it's coming over the microphone."),
    shreyas("Keep your hair as it is, just bring the mic a little closer to your mouth."),
    you("Okay, I moved the mic closer to my mouth. Is it better now?"),
]


class Plot(unittest.TestCase):
    def test_stage_follows_plot(self):
        def stage(n):
            return stage_state(PLOT[:n], mini_mode=True)[0]

        self.assertEqual(stage(2), {"Hitarth": "muffled", "Vidhi": "muffled"})
        self.assertEqual(stage(4), {"Hitarth": "clear", "Vidhi": "muffled"})
        # Blaming the hair is not a fix.
        self.assertEqual(stage(6), {"Hitarth": "clear", "Vidhi": "muffled"})
        # A completed adjustment clears at once.
        self.assertEqual(stage(8), {"Hitarth": "clear", "Vidhi": "clear"})

    def test_bare_check_still_needs_retest(self):
        turns = PLOT[:5] + [you("Vidhi here. Can you hear me, is it clear?")]
        self.assertEqual(stage_state(turns, mini_mode=True)[0]["Vidhi"], "muffled")

    def test_speakerphone_speaker(self):
        self.assertEqual(likely_speaker([]), "Hitarth")
        self.assertEqual(likely_speaker(PLOT[:4]), "Hitarth")
        # Vidhi answers without introducing herself after Shreyas addresses her.
        self.assertEqual(likely_speaker(PLOT[:6]), "Vidhi")
        self.assertEqual(likely_speaker(PLOT[:6] + [you("It's Hitarth again.")]), "Hitarth")
        self.assertEqual(likely_speaker([you("Over to Vidhi."), you("Hello?")]), "Vidhi")

    def test_hang_up_only_after_both_clear_and_goodbye(self):
        bye = ["Both of you sound clear now. All the best for your Voice AI session, bye!"]
        self.assertTrue(wrap_up(bye, PLOT))
        self.assertFalse(wrap_up(["Both of you sound clear now."], PLOT))
        # Goodbye before Shreyas has brought Vidhi in does not end the call.
        self.assertFalse(wrap_up(bye, PLOT[:4]))
        self.assertFalse(wrap_up(["Thanks, bye!"], []))

    def test_rehearsal_2026_12_16_20h00(self):
        """Natural phrasing from the 20:00 rehearsal must clear both mics and hang up."""
        call = [
            shreyas(
                "Hello Hitarth, this is Shreyas from IT. Your audio is sounding a bit muffled on Zoom."
            ),
            you("Hello, Shreyasbhai. I'm checking my microphone then. Yeah."),
            shreyas(
                "Yep, Hitarth, that's clearer now. Vidhi, your audio is a bit muffled on Zoom too."
            ),
            you("Hi, Shreyasbhai. It might be my hair. They are coming over the microphone."),
            shreyas(
                "Keep the hair as it is, Vidhi. Just bring the mic a little closer to your mouth."
            ),
            you(
                "Okay Shreyasbhai, I am trying to get my microphone closer so it should work now. Is it working?"
            ),
        ]
        self.assertEqual(stage_state(call[:2], mini_mode=True)[0]["Hitarth"], "clear")
        self.assertEqual(stage_state(call[:4], mini_mode=True)[0]["Vidhi"], "muffled")
        self.assertEqual(
            stage_state(call, mini_mode=True)[0], {"Hitarth": "clear", "Vidhi": "clear"}
        )
        goodbye = "Both of you are coming through fine, all the best for your Voice AI session."
        self.assertTrue(wrap_up([goodbye], call))

    def test_prompt_matches_plot(self):
        self.assertIn("Hello Hitarth", GREETING)
        for phrase in (
            "likely_speaker",
            "mic_to_check_next",
            "speakerphone",
            "closer to her mouth",
            "Don't bring up hair yourself",
            "Voice AI session",
        ):
            self.assertIn(phrase, SYSTEM)
        self.assertNotIn("hair", OPENING_BACKUP.lower())

    def test_no_invented_jokes(self):
        # Rehearsal 20:08: a made-up quip ("Small shift, big drama") sounded inhuman.
        from app.realtime.delivery import STYLE

        self.assertNotIn("sense of humour", SYSTEM)
        self.assertIn("Never make up", SYSTEM)
        self.assertNotIn("humour come", STYLE)
        self.assertIn("Yes, it's me", SYSTEM)


class NoJokes(unittest.TestCase):
    QUIP = "Small shift, big drama, Zoom is being picky today."

    def test_trailing_quip_dropped(self):
        self.assertEqual(on_task(self.QUIP, first=False), "")
        self.assertEqual(
            on_task("Keep your hair as it is. " + self.QUIP, first=True), "Keep your hair as it is."
        )

    def test_task_lines_kept(self):
        for line, first in (
            ("Yes, it's me. Hitarth, say a few words so I can check your mic.", True),
            (
                "Yes, Hitarth, you're clear now. Vidhi, your audio is a bit muffled on Zoom too.",
                True,
            ),
            (
                "Both of you are clear now. All the best for your Voice AI session, and goodbye.",
                True,
            ),
            ("Bye, both of you.", False),
        ):
            self.assertEqual(on_task(line, first), line)


class NoJokesInStream(unittest.IsolatedAsyncioTestCase):
    async def test_quip_unit_never_reaches_speech(self):
        import json
        from unittest.mock import AsyncMock

        import httpx

        from app.mini import MODEL, Mini
        from app.realtime.stream import stream_plan

        reply = (
            "Keep your hair as it is and move the mic a little closer to your mouth. "
            + NoJokes.QUIP
        )
        body = (
            "data: " + json.dumps({"type": "response.output_text.delta", "delta": reply}) + "\n\n"
            'data: {"type":"response.completed","response":{"status":"completed"}}\n\n'
        ).encode()
        cloud = Mini(
            "dummy", transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body))
        )
        self.addAsyncCleanup(cloud.client.aclose)
        emit = AsyncMock(return_value=True)
        _, status = await stream_plan(
            MODEL,
            [you("Do you have any alternatives then?")],
            cloud=cloud,
            observations=None,
            trace=None,
            turn=None,
            emit=emit,
        )
        spoken = " ".join(c.args[0] for c in emit.await_args_list)
        self.assertEqual(status, "ok")
        self.assertNotIn("drama", spoken)
        self.assertIn("closer to your mouth", spoken)
