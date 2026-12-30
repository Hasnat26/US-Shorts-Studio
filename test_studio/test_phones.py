"""Lip sync from Kokoro's own word timing (plan item 3.1). No voice model is needed: Kokoro is faked."""
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import face_rig  # noqa: E402
import studio  # noqa: E402

try:
    import numpy as np
except ImportError:
    np = None

LOUD = [1.0] * 60


class VisemeTests(unittest.TestCase):
    def test_the_m_closes_the_mouth_when_it_is_heard(self):
        # "my" = m + I (eye), from 0.2 s to 0.6 s at 30 frames a second
        vis = face_rig.visemes_from_phones([[0.2, 0.6, "mI"]], LOUD)
        self.assertEqual(vis[:6], ["rest"] * 6)
        self.assertEqual(vis[6:12], ["m"] * 6)
        self.assertEqual(vis[12:18], ["ah"] * 6)
        self.assertEqual(vis[18], "rest")

    def test_rounded_words_round_the_mouth(self):
        self.assertIn("oo", face_rig.visemes_from_phones([[0.0, 0.3, "lˈʊk"]], LOUD))
        self.assertIn("oh", face_rig.visemes_from_phones([[0.0, 0.3, "nˈO"]], LOUD))
        self.assertIn("ee", face_rig.visemes_from_phones([[0.0, 0.3, "sˈid"]], LOUD))

    def test_a_consonant_takes_its_words_vowel_and_stress_marks_are_ignored(self):
        self.assertEqual(face_rig._word_shapes("sˈid"), ["ee", "ee", "ee"])

    def test_quiet_frames_and_gaps_between_words_rest(self):
        env = [1.0] * 30 + [0.0] * 30
        vis = face_rig.visemes_from_phones([[0.0, 0.5, "hˈɛlO"], [1.2, 1.6, "bˈA"]], env)
        self.assertEqual(vis[20:], ["rest"] * 40)
        self.assertNotEqual(vis[2], "rest")

    def test_shapes_hold_at_least_two_frames(self):
        vis = face_rig.visemes_from_phones([[0.0, 0.1, "mɑmɑ"]], LOUD)
        runs, i = [], 0
        while i < len(vis) and vis[i] != "rest":
            j = i
            while j < len(vis) and vis[j] == vis[i]:
                j += 1
            runs.append(j - i)
            i = j
        self.assertTrue(all(r >= 2 for r in runs), runs)

    def test_the_studio_uses_the_timing_when_the_voice_gives_it(self):
        line = ["l0", "pip", "My cat.", "My cat.", 0.4]
        with_timing = {"fps": 30, "lines": [{"id": "l0", "speaker": "pip", "text": "My cat.", "env": LOUD,
                                             "phones": [[0.0, 0.3, "mI"], [0.4, 0.8, "kˈæt"]]}]}
        without = {"fps": 30, "lines": [{"id": "l0", "speaker": "pip", "text": "My cat.", "env": LOUD}]}
        a = studio.add_poses_and_mouths(with_timing, [line], {"pip": ["standing"]})["lines"][0]["vis"]
        b = studio.add_poses_and_mouths(without, [line], {"pip": ["standing"]})["lines"][0]["vis"]
        self.assertEqual(a[:3], ["m"] * 3)
        self.assertEqual(b, face_rig.visemes("My cat.", LOUD))


@unittest.skipIf(np is None, "numpy is in the voice venv")
class KokoroTimingTests(unittest.TestCase):
    def fake(self, chunks):
        class Tok:
            def __init__(self, s, e, ph):
                self.start_ts, self.end_ts, self.phonemes = s, e, ph

        class Res:
            def __init__(self, n, toks):
                self.audio, self.tokens = np.full(n, 0.5, dtype=np.float32), [Tok(*t) for t in toks]

        return lambda text, voice, speed: [Res(n, toks) for n, toks in chunks]

    def test_times_follow_each_chunk_and_the_pitch_shift(self):
        import voices_example as v
        chunks = [(24000, [(0.1, 0.4, "lˈʊk"), (None, None, ",")]), (12000, [(0.0, 0.3, "mI")])]
        with mock.patch.object(v, "_pipeline", return_value=self.fake(chunks)):
            audio, phones = v.synth_voice_timed("af_sky", "Look, my", 1.0, 0.0)
            self.assertEqual(len(audio), 36000)
            self.assertEqual([p[2] for p in phones], ["lˈʊk", "mI"])
            self.assertAlmostEqual(phones[1][0], 1.0)  # the second chunk starts after the first second
            _, raised = v.synth_voice_timed("af_sky", "Look, my", 1.0, 12.0)  # an octave up halves the times
            self.assertAlmostEqual(raised[1][0], 0.5)

    def test_an_older_kokoro_without_tokens_gives_no_timing(self):
        import voices_example as v
        with mock.patch.object(v, "_pipeline", return_value=lambda text, voice, speed: [("g", "p", np.ones(100))]):
            self.assertEqual(v.synth_voice_timed("af_sky", "Hi", 1.0, 0.0)[1], [])

    def test_trimming_moves_the_times(self):
        try:
            import make_episode_audio as m
        except ImportError:
            self.skipTest("soundfile is in the voice venv")
        self.assertEqual(m.clip_phones([[0.1, 0.4, "a"], [0.5, 2.0, "b"]], 0.2, 1.0), [[0.0, 0.2, "a"], [0.3, 1.0, "b"]])
