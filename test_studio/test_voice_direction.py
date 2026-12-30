"""Voice direction (plan item 1.3): a line's own speed and stressed words, in shows[<id>]["say"]."""
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import story  # noqa: E402

try:
    import make_episode_audio as audio
    import numpy as np
except ImportError:
    audio = None

TEXT = "Look, my seed grew!"
EMPTY = {"backgrounds": [], "props": []}


def errors(say):
    data = {"lines": [["hook", "pip", TEXT, TEXT, 0.4]],
            "shows": {"hook": {"setting": "garden", "weather": "clear", "time": "day", "objects": [], "say": say}}}
    return story.shows_errors(data, {"pip": {}}, EMPTY)


class ValidateTests(unittest.TestCase):
    def test_good_say_values_are_accepted(self):
        for say in ({}, {"speed": 0.8}, {"speed": 1.2, "stress": ["seed"]}, {"stress": ["look", "grew"]}):
            self.assertEqual(errors(say), [], say)

    def test_bad_say_values_are_refused(self):
        for say in ("slow", None, {"speed": 0.79}, {"speed": 1.21}, {"speed": "1"}, {"speed": True},
                    {"speed": float("nan")}, {"stress": "seed"}, {"stress": [1]}, {"stress": ["plant"]},
                    {"stress": ["see"]}, {"stress": ["my seed"]}, {"volume": 1}):
            self.assertTrue(errors(say), say)


class MarkupTests(unittest.TestCase):
    def test_stress_words_become_markup_and_the_rest_is_kept(self):
        self.assertEqual(story.mark_stress(TEXT, ["seed"]), "Look, my [seed](+2) grew!")
        self.assertEqual(story.mark_stress(TEXT, ["look", "Seed"]), "[Look](+2), my [seed](+2) grew!")
        self.assertEqual(story.mark_stress("A bee's bee.", ["bee"]), "A bee's [bee](+2).")
        self.assertEqual(story.mark_stress(TEXT, []), TEXT)

    def test_misaki_keeps_markup_out_of_the_text_and_the_phonemes(self):
        try:
            from misaki import en
        except ImportError:
            self.skipTest("misaki is in the voice venv")
        g2p = en.G2P(trf=False, british=False, fallback=None)
        _, tokens = g2p(story.mark_stress(TEXT, ["my", "seed"]))
        self.assertEqual("".join(t.text + t.whitespace for t in tokens), TEXT)
        self.assertFalse(set("[]()+2") & set("".join(t.phonemes or "" for t in tokens)))


@unittest.skipIf(audio is None, "numpy and soundfile are in the voice venv")
class SynthTests(unittest.TestCase):
    def calls(self, say):
        fake = mock.Mock(return_value=(np.full(2400, 0.5, dtype=np.float32), []))
        with mock.patch.object(audio, "synth_timed", fake):
            audio.render(TEXT, "pip", say)
        return fake.call_args

    def test_a_line_without_say_is_voiced_as_before(self):
        for say in (None, {}):
            self.assertEqual(self.calls(say), mock.call("pip", TEXT))

    def test_speed_and_stress_reach_the_synth_call(self):
        self.assertEqual(self.calls({"speed": 0.9, "stress": ["seed"]}),
                         mock.call("pip", "Look, my [seed](+2) grew!", 0.9))

    def test_the_line_speed_multiplies_the_speakers_own(self):
        table = ROOT / "test_studio" / "_voices.json"
        table.write_text('{"pip": {"voice": "af_sky", "speed": 1.1, "pitch": 2}}', encoding="utf-8")
        self.addCleanup(table.unlink)
        with mock.patch.dict(os.environ, {"STUDIO_VOICES_FILE": str(table)}):
            sys.modules.pop("studio_voices", None)
            import studio_voices
        with mock.patch.object(studio_voices, "synth_voice_timed") as synth:
            studio_voices.synth_timed("pip", TEXT, 0.9)
            studio_voices.synth_timed("pip", TEXT)
        self.assertAlmostEqual(synth.call_args_list[0].args[2], 0.99)
        self.assertEqual(synth.call_args_list[1].args, ("af_sky", TEXT, 1.1, 2.0))


if __name__ == "__main__":
    unittest.main()
