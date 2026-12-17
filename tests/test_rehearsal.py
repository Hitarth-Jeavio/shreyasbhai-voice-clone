import unittest
from threading import Event
from unittest.mock import Mock

import numpy as np

from app.dialogue import clean, names
from app.synthesis import QwenVoice


class Checks(unittest.TestCase):
    def test_names(self):
        self.assertIn("Vidhi", names("I'm VD."))
        self.assertEqual(clean("<think>hidden</think> [nods] All clear!"), "All clear!")
        self.assertEqual(clean("Okay , then."), "Okay, then.")

    def test_unspliced_reference_conditioning(self):
        voice = QwenVoice.__new__(QwenVoice)
        voice.model = Mock()
        voice.reference = "voices/reference.wav"
        voice.transcript = "Exact words in the reference."

        audio = np.linspace(-0.5, 0.5, 5760)
        voice.model.generate.return_value = [Mock(sample_rate=24000, audio=audio)] * 2
        pcm = b"".join(voice.stream("Hello", Event()))
        self.assertEqual(pcm, (audio.astype(np.float32) * 32767).astype("<i2").tobytes() * 2)
        args = voice.model.generate.call_args.kwargs
        self.assertEqual(args["ref_audio"], "voices/reference.wav")
        self.assertEqual(args["ref_text"], "Exact words in the reference.")
        self.assertEqual(args["temperature"], 0.7)
