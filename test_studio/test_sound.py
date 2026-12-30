"""Generated sound effects and music: when they play, how loud, and that they stay off unless asked for."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import sound  # noqa: E402
import studio  # noqa: E402

try:
    import numpy as np
    import soundfile as sf
except ImportError:  # the voice venv has both; a bare Python may not
    np = sf = None

FPS, RATE = 30, 24000
RIGS = {"pip": {"default": "standing", "lift": {"jumping": 0.07}},
        "ducky": {"default": "standing", "lift": {}}}
BALL = {"src": "props/ball.png", "cx": 700, "bottom": 1400, "width": 160, "float": False}
GLIDING = {**BALL, "enter": "glide-right", "flying": "props/ball-flying.png", "flyingWidth": 160}


def line(i, speaker, pose=None, **extra):
    out = {"id": f"l{i}", "speaker": speaker, "from": i * 60, "to": i * 60 + 45,
           "bg": "bg/forest.jpeg", "weather": "clear", "time": "day", "props": [], **extra}
    if pose:
        out["pose"] = pose
    return out


class EventTests(unittest.TestCase):
    def test_a_pop_on_each_pose_change_and_a_hop_for_a_lift(self):
        lines = [line(0, "pip"), line(1, "pip", "waving"), line(2, "pip", "waving"), line(3, "pip", "jumping"),
                 line(4, "ducky", "sad"), line(5, "pip")]
        self.assertEqual(sound.events(lines, RIGS, FPS), [(60, "pop"), (180, "hop"), (240, "pop"), (300, "pop")])

    def test_a_character_without_a_pose_rig_makes_no_sound(self):
        self.assertEqual(sound.events([line(0, "owl", "waving")], RIGS, FPS), [])

    def test_a_gliding_prop_whooshes_at_its_scene_start_and_lands_after_the_glide(self):
        lines = [line(0, "pip"), line(1, "pip", props=[GLIDING]), line(2, "pip", props=[GLIDING])]
        self.assertEqual(sound.events(lines, RIGS, FPS), [(60, "whoosh"), (60 + sound.GLIDE, "land")])

    def test_a_prop_that_only_stands_there_is_silent(self):
        self.assertEqual(sound.events([line(0, "pip", props=[BALL])], RIGS, FPS), [])

    def test_scenes_start_where_backdrop_tsx_starts_them(self):
        lines = [line(0, "pip"), line(1, "pip", weather="rain"), line(2, "pip", weather="rain")]
        self.assertEqual([f for f, _ in sound.scene_starts(lines)], [0, 60])


@unittest.skipIf(np is None, "numpy and soundfile are in the voice venv")
class LevelTests(unittest.TestCase):
    def test_every_effect_is_short_quiet_and_starts_without_a_click(self):
        for kind in ("pop", "hop", "land", "whoosh"):
            x = sound.effect(kind, RATE)
            self.assertLessEqual(float(abs(x).max()), 0.1 + 1e-6, kind)
            self.assertLess(len(x), RATE, kind)
            self.assertLess(abs(float(x[0])), 1e-3, kind)

    def test_effects_sit_on_their_frames_and_nowhere_else(self):
        lines = [line(0, "pip"), line(1, "pip", "waving")]
        t = sound.effects_track(lines, RIGS, 4 * RATE, FPS, RATE)
        at = int(60 / FPS * RATE)
        self.assertEqual(float(abs(t[:at]).max()), 0.0)
        self.assertGreater(float(abs(t[at:at + RATE // 10]).max()), 0.03)
        self.assertEqual(float(abs(t[at + RATE // 2:]).max()), 0.0)

    def test_the_music_is_the_same_for_the_same_episode_and_differs_between_episodes(self):
        a, b = sound.music_loop(1, RATE), sound.music_loop(1, RATE)
        self.assertTrue(np.array_equal(a, b))
        self.assertFalse(np.array_equal(a, sound.music_loop(2, RATE)))

    def test_the_music_stays_under_its_volume_fades_in_and_dips_under_speech(self):
        lines = [{"speaker": "pip", "from": 120, "to": 210}]  # speech from 4 s to 7 s
        m = sound.music_track(lines, 12 * RATE, FPS, RATE, seed=5, volume=0.05)
        self.assertLessEqual(float(abs(m).max()), 0.05 + 1e-6)
        self.assertLess(float(abs(m[:RATE // 20]).max()), 0.01)  # starts from silence
        rms = lambda a, b: float(np.sqrt(np.mean(m[int(a * RATE):int(b * RATE)] ** 2)))
        self.assertLess(rms(4.5, 6.5), 0.6 * rms(8.0, 10.0))

    def test_the_volume_is_capped(self):
        m = sound.music_track([], 4 * RATE, FPS, RATE, seed=5, volume=0.5)
        self.assertLessEqual(float(abs(m).max()), sound.MUSIC_MAX + 1e-6)

    def test_the_music_can_be_heard_on_a_phone_speaker(self):
        m = sound.music_loop(3, RATE)
        spectrum = np.abs(np.fft.rfft(m)) ** 2
        freq = np.fft.rfftfreq(len(m), 1 / RATE)
        self.assertGreater(spectrum[freq > 150].sum() / spectrum.sum(), 0.5)


@unittest.skipIf(np is None, "numpy and soundfile are in the voice venv")
class MixTests(unittest.TestCase):
    def wav(self, tmp):
        path = Path(tmp) / "narration.wav"
        sf.write(path, np.zeros(4 * RATE, dtype="float32"), RATE)
        return path

    def test_off_only_when_the_settings_turn_both_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.wav(tmp)
            before = path.read_bytes()
            sound.mix_sound(path, [line(0, "pip"), line(1, "pip", "waving")], FPS,
                            {"effects": False, "music": False}, RIGS, "ep")
            self.assertEqual(path.read_bytes(), before)

    def test_on_by_default(self):
        for settings in (None, {}):
            with tempfile.TemporaryDirectory() as tmp:
                path = self.wav(tmp)
                sound.mix_sound(path, [line(0, "pip"), line(1, "pip", "waving")], FPS, settings, RIGS, "ep")
                mixed, _ = sf.read(path, dtype="float32")
                self.assertGreater(float(abs(mixed).max()), 0.03, settings)

    def test_music_alone_when_effects_are_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.wav(tmp)
            sound.mix_sound(path, [], FPS, {"effects": False}, RIGS, "ep")
            mixed, _ = sf.read(path, dtype="float32")
            self.assertGreater(float(abs(mixed).max()), 0.01)

    def test_mixed_in_at_the_same_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.wav(tmp)
            sound.mix_sound(path, [line(0, "pip"), line(1, "pip", "waving")], FPS,
                            {"effects": True, "music": True}, RIGS, "ep")
            mixed, rate = sf.read(path, dtype="float32")
            self.assertEqual((len(mixed), rate), (4 * RATE, RATE))
            self.assertGreater(float(abs(mixed).max()), 0.03)
            self.assertLessEqual(float(abs(mixed).max()), 0.2)


class SettingsTests(unittest.TestCase):
    BASE = {"voice": "af_sky", "rig": {"file": "x.png"}, "cx": 1, "bottom": 2, "width": 3}

    def load(self, snd):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "studio.json"
            path.write_text(json.dumps({"cast": {"pip": self.BASE}, "sound": snd}), encoding="utf-8")
            return studio.load_config(path)

    def test_good_sound_settings_load(self):
        self.assertTrue(self.load({"effects": True, "music": True, "music_volume": 0.04})["sound"]["music"])

    def test_bad_sound_settings_are_refused(self):
        for snd in ({"music": "yes"}, {"music_volume": 0.5}, {"music_volume": 0}, {"loud": True}, "on"):
            with self.assertRaises(ValueError, msg=str(snd)):
                self.load(snd)


if __name__ == "__main__":
    unittest.main()
