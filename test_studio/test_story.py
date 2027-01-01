"""Story first: the shot list, the asset library and the render block. No art, voice or renderer needed."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import story  # noqa: E402
import studio  # noqa: E402
import studio_web as web  # noqa: E402

CAST = {"ducky": {}, "bruno": {}, "mimi": {}}
LIB = {"backgrounds": [{"name": "riverbank", "file": "backgrounds/riverbank.png", "setting": "riverbank",
                        "weather": "clear", "time": "day", "objects": ["bridge", "flowers"]}],
       "props": [{"name": "red-ball", "file": "props/red-ball.png", "objects": ["red ball"],
                  "cx": 700, "bottom": 1400, "width": 160}]}


def shot(setting="riverbank", weather="clear", when="day", objects=(), **more):
    return {"setting": setting, "weather": weather, "time": when, "objects": list(objects), **more}


def draft(*pairs):
    """draft(("text", shot), ...) -> an episode draft with a shot list."""
    lines = [[f"l{i}", "ducky", text, "Look!", 0.5] for i, (text, _) in enumerate(pairs)]
    return {"title": "T", "description": "D", "lines": lines,
            "shows": {f"l{i}": s for i, (_, s) in enumerate(pairs) if s is not None}}


class ShotListTests(unittest.TestCase):
    def test_bird_line_needs_a_bird_in_its_shot(self):
        errors = " ".join(story.shows_errors(draft(("Look, a pretty blue bird!", shot())), CAST, LIB))
        self.assertIn("line 1", errors)
        self.assertIn("bird", errors)

    def test_listed_bird_with_no_bird_prop_is_missing(self):
        data = draft(("Look, a pretty blue bird!", shot(objects=["blue bird"])))
        self.assertEqual(story.shows_errors(data, CAST, LIB), [])
        rows = story.asset_table(data, CAST, LIB)
        self.assertIn(("prop", "blue bird", "new"), [(r["kind"], r["item"], r["status"]) for r in rows])
        self.assertIn("blue bird", " ".join(story.missing(data, CAST, LIB)))

    def test_storm_line_with_a_clear_background_is_refused(self):
        errors = " ".join(story.shows_errors(draft(("Here comes the storm.", shot())), CAST, LIB))
        self.assertIn("storm", errors)
        self.assertEqual(story.shows_errors(draft(("Here comes the storm.", shot(weather="storm"))), CAST, LIB), [])

    def test_night_and_rain_words_need_the_matching_shot(self):
        self.assertTrue(story.shows_errors(draft(("Good night, moon.", shot())), CAST, LIB))
        self.assertTrue(story.shows_errors(draft(("I hear the rain.", shot())), CAST, LIB))

    def test_absent_silences_a_word_the_line_only_denies(self):
        data = draft(("No rain today!", shot(absent=["rain"])))
        self.assertEqual(story.shows_errors(data, CAST, LIB), [])

    def test_a_two_word_tag_does_not_make_its_last_word_a_thing(self):
        lib = {"backgrounds": [{**LIB["backgrounds"][0], "objects": ["watering can"]}], "props": []}
        self.assertEqual(story.shows_errors(draft(("I can see you.", shot())), CAST, lib), [])

    def test_four_settings_are_too_many(self):
        data = draft(*[("Hello.", shot(setting=s)) for s in ("riverbank", "garden", "pips-house", "owl-tree")])
        self.assertIn("3 settings", " ".join(story.shows_errors(data, CAST, LIB)))
        self.assertIn("3 settings", " ".join(studio.episode_errors(data, CAST)))

    def test_every_line_needs_a_well_formed_shot(self):
        errors = " ".join(story.shows_errors(draft(("Hi.", shot()), ("Bye.", None)), CAST, LIB))
        self.assertIn("line 2", errors)
        self.assertTrue(story.shows_errors(draft(("Hi.", shot(weather="hurricane"))), CAST, LIB))
        self.assertTrue(story.shows_errors(draft(("Hi.", shot(when="noon"))), CAST, LIB))


class ListenTests(unittest.TestCase):
    def test_listen_may_only_be_still(self):
        line = "Look at me."
        self.assertEqual(story.shows_errors(draft((line, shot())), CAST, LIB), [])
        self.assertEqual(story.shows_errors(draft((line, shot(listen="still"))), CAST, LIB), [])
        for bad in ("nod", "", None, True):
            self.assertIn("listen", " ".join(story.shows_errors(draft((line, shot(listen=bad))), CAST, LIB)), bad)

    def test_move_may_only_be_plain(self):
        line = "Look at me."
        self.assertEqual(story.shows_errors(draft((line, shot(move="plain"))), CAST, LIB), [])
        for bad in ("on", "", None, False):
            self.assertIn("move", " ".join(story.shows_errors(draft((line, shot(move=bad))), CAST, LIB)), bad)

    def test_move_reaches_the_timeline(self):
        data = draft(("Look at me.", shot(move="plain")), ("Bye.", shot()))
        timeline = {"lines": [{"id": line[0]} for line in data["lines"]]}
        staged = {b["name"]: "bg.png" for b in LIB["backgrounds"]}
        first, second = story.add_shots(timeline, data["shows"], CAST, LIB, staged)["lines"]
        self.assertEqual(first["move"], "plain")
        self.assertNotIn("move", second)

    def test_listen_reaches_the_timeline(self):
        data = draft(("Look at me.", shot(listen="still")), ("Bye.", shot()))
        timeline = {"lines": [{"id": line[0]} for line in data["lines"]]}
        staged = {b["name"]: "bg.png" for b in LIB["backgrounds"]}
        first, second = story.add_shots(timeline, data["shows"], CAST, LIB, staged)["lines"]
        self.assertEqual(first["listen"], "still")
        self.assertNotIn("listen", second)


class AssetTableTests(unittest.TestCase):
    def test_reuse_variant_and_new(self):
        data = draft(("Hi.", shot(objects=["bridge", "red ball", "mimi"])),
                     ("A storm!", shot(weather="storm")),
                     ("Hi.", shot(setting="beach")))
        got = {(r["kind"], r["item"]): r["status"] for r in story.asset_table(data, CAST, LIB)}
        self.assertEqual(got[("background", "riverbank clear day")], "reuse")
        self.assertEqual(got[("background", "riverbank storm day")], "variant")
        self.assertEqual(got[("background", "beach clear day")], "new")
        self.assertEqual(got[("background object", "bridge")], "reuse")
        self.assertEqual(got[("prop", "red ball")], "reuse")
        self.assertEqual(got[("cast", "mimi")], "reuse")

    def test_timeline_gets_weather_and_props_line_by_line(self):
        data = draft(("Hi.", shot()), ("A storm and my red ball!", shot(weather="storm", objects=["red ball"])))
        timeline = {"lines": [{"id": "l0"}, {"id": "l1"}]}
        staged = {"riverbank": "bg/riverbank.png", "red-ball": "props/red-ball.png"}
        first, second = story.add_shots(timeline, data["shows"], CAST, LIB, staged)["lines"]
        self.assertEqual((first["bg"], first["weather"], first["props"]), ("bg/riverbank.png", "clear", []))
        self.assertEqual((second["weather"], second["time"]), ("storm", "day"))
        self.assertEqual(second["props"], [{"src": "props/red-ball.png", "cx": 700, "bottom": 1400,
                                            "width": 160, "float": False, "objects": ["red ball"]}])


class PropTests(unittest.TestCase):
    def test_a_second_place_takes_the_size_of_the_first_and_may_not_differ(self):
        ball = {"name": "ball", "file": "props/ball.png", "width": 150}
        other = {"name": "ball-by-mimi", "file": "props/ball.png"}
        self.assertEqual(story.one_size([ball, other])[1]["width"], 150)
        with self.assertRaisesRegex(ValueError, "write it once"):
            story.one_size([ball, {**other, "width": 90}])

    def test_two_names_for_one_prop_draw_it_once(self):
        lib = {**LIB, "props": [{**LIB["props"][0], "objects": ["red ball", "ball"]}]}
        data = draft(("A red ball.", shot(objects=["red ball", "ball"])))
        line = story.add_shots({"lines": [{"id": "l0"}]}, data["shows"], CAST, lib,
                               {"riverbank": "bg/r.png", "red-ball": "props/b.png"})["lines"][0]
        self.assertEqual(len(line["props"]), 1)

    def test_a_sky_prop_can_say_it_casts_no_shadow(self):
        lib = {**LIB, "props": [{**LIB["props"][0], "shadow": False}]}
        data = draft(("A red ball.", shot(objects=["red ball"])))
        line = story.add_shots({"lines": [{"id": "l0"}]}, data["shows"], CAST, lib,
                               {"riverbank": "bg/r.png", "red-ball": "props/b.png"})["lines"][0]
        self.assertIs(line["props"][0]["shadow"], False)


class GlideTests(unittest.TestCase):
    def glide(self, thing="red ball", how="glide-right", objects=("red ball",)):
        return draft(("Here it comes.", shot(objects=objects, enter={thing: how})))

    def test_enter_names_a_listed_object_and_a_known_motion(self):
        self.assertEqual(story.shows_errors(self.glide(), CAST, LIB), [])
        self.assertIn("enter", " ".join(story.shows_errors(self.glide(thing="kite"), CAST, LIB)))
        self.assertIn("enter", " ".join(story.shows_errors(self.glide(how="teleport"), CAST, LIB)))
        self.assertTrue(story.shows_errors(draft(("Hi.", shot(enter=["red ball"]))), CAST, LIB))

    def test_a_glide_without_a_flying_picture_is_missing_art(self):
        self.assertIn("red ball flying", " ".join(story.missing(self.glide(), CAST, LIB)))
        self.assertEqual(story.missing(self.glide(), CAST, self.flying_lib()), [])

    def flying_lib(self):
        return {**LIB, "props": [{**LIB["props"][0], "flying": "props/ball-flying.png", "flying_width": 240}]}

    def test_the_line_gets_the_motion_and_the_flying_picture(self):
        data = self.glide()
        staged = {"riverbank": "bg/r.png", "red-ball": "props/b.png", "red-ball:flying": "props/ball-flying.png"}
        line = story.add_shots({"lines": [{"id": "l0"}]}, data["shows"], CAST, self.flying_lib(), staged)["lines"][0]
        self.assertEqual({k: line["props"][0][k] for k in ("enter", "flying", "flyingWidth")},
                         {"enter": "glide-right", "flying": "props/ball-flying.png", "flyingWidth": 240})

    def test_the_flying_picture_is_staged_with_the_prop(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(studio, "ROOT", Path(tmp)):
            for f in ("backgrounds/riverbank.png", "props/red-ball.png", "props/ball-flying.png"):
                path = Path(tmp) / "assets" / f
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"x")
            staged = studio.stage_art(self.glide()["shows"], CAST, self.flying_lib())
            self.assertEqual(staged["red-ball:flying"], "props/ball-flying.png")
            self.assertTrue((Path(tmp) / "public/props/ball-flying.png").is_file())


class WeatherSoundTests(unittest.TestCase):
    FPS, RATE = 30, 24000
    # one second per line: clear, rain, storm, storm, clear
    LINES = [{"from": i * 30, "to": i * 30 + 30, "weather": w}
             for i, w in enumerate(("clear", "rain", "storm", "storm", "clear"))]

    def track(self):
        return story.weather_track(self.LINES, 5 * self.RATE, self.FPS, self.RATE)

    def second(self, track, n):
        return track[n * self.RATE:(n + 1) * self.RATE]

    def test_silent_when_dry_and_raining_through_the_wet_lines(self):
        t = self.track()
        self.assertEqual(float(abs(self.second(t, 0)).max()), 0.0)
        self.assertEqual(float(abs(t[int(4.9 * self.RATE):]).max()), 0.0)  # the rumble tail ends by 4.8 s
        for n in (1, 2, 3):
            self.assertGreater(float(abs(self.second(t, n)).mean()), 0.002)

    def test_one_distant_rumble_as_the_storm_starts_and_everything_stays_quiet(self):
        t = self.track()
        loud = [float(abs(self.second(t, n)).max()) for n in range(5)]
        self.assertGreater(loud[2], 2 * loud[1])  # thunder on the first storm line
        self.assertLessEqual(max(loud), 0.2)      # narration peaks near 0.7

    def test_the_rumble_can_be_heard_on_a_phone_speaker(self):
        import numpy as np
        rain_only = [{**l, "weather": "rain" if l["weather"] == "storm" else l["weather"]} for l in self.LINES]
        rumble = self.track() - story.weather_track(rain_only, 5 * self.RATE, self.FPS, self.RATE)
        spectrum = np.abs(np.fft.rfft(rumble)) ** 2
        freq = np.fft.rfftfreq(len(rumble), 1 / self.RATE)
        self.assertGreater(spectrum[freq > 100].sum() / spectrum.sum(), 0.3)  # phones drop what is below

    def test_mixed_into_the_narration_only_when_it_is_wet(self):
        import numpy as np
        import soundfile as sf
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "narration.wav"
            sf.write(wav, np.zeros(5 * self.RATE, dtype="float32"), self.RATE)
            story.mix_weather(wav, self.LINES, self.FPS)
            mixed, _ = sf.read(wav, dtype="float32")
            self.assertEqual(len(mixed), 5 * self.RATE)
            self.assertGreater(float(abs(mixed).max()), 0.02)
            dry = Path(tmp) / "dry.wav"
            story.mix_weather(dry, [{"from": 0, "to": 30, "weather": "clear"}], self.FPS)  # nothing to open
            self.assertFalse(dry.exists())


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        patch = mock.patch.object(studio, "EPISODES", self.root / "episodes")
        patch.start()
        self.addCleanup(patch.stop)

    def render(self, data, approved=False, edit=None):
        folder = studio.save_episode("bird", data)
        if approved:
            studio.record_approval(folder)
        if edit:
            studio.write_json(folder / "script.json", edit)
        cfg = {"cast": {"ducky": {"voice": "af_nicole", "rig": {"file": "demo/blob.png"}}},
               "background": "riverbank"}
        with mock.patch.object(studio, "run", side_effect=AssertionError("rendering started")), \
                mock.patch.object(studio, "ROOT", self.root), \
                mock.patch.object(studio.shutil, "which", return_value="npm"), \
                mock.patch.object(studio, "stage_art", side_effect=AssertionError("rendering started")), \
                mock.patch.object(story, "load_library", return_value=LIB), \
                mock.patch.object(studio, "list_backgrounds", return_value=["riverbank"]):
            studio.render(cfg, folder.name.removeprefix("studio-"))

    def test_render_is_blocked_without_approval(self):
        data = draft(("Hi.", shot()), ("Hi.", shot()), ("Hi.", shot()))
        with self.assertRaisesRegex(ValueError, "Not approved.*approve bird"):
            self.render(data)

    def test_approved_episode_renders(self):
        data = draft(("Hi.", shot()), ("Hi.", shot()), ("Hi.", shot()))
        with self.assertRaisesRegex(AssertionError, "rendering started"):
            self.render(data, approved=True)

    def test_a_changed_line_withdraws_approval(self):
        data = draft(("Hi.", shot()), ("Hi.", shot()), ("Hi.", shot()))
        edited = draft(("Hi.", shot()), ("Bye.", shot()), ("Hi.", shot()))
        with self.assertRaisesRegex(ValueError, "Not approved"):
            self.render(data, approved=True, edit={k: edited[k] for k in ("lines", "shows")})

    def test_a_changed_shot_list_withdraws_approval(self):
        data = draft(("Hi.", shot()), ("Hi.", shot()), ("Hi.", shot()))
        edited = draft(("Hi.", shot()), ("Hi.", shot(time="night")), ("Hi.", shot()))
        with self.assertRaisesRegex(ValueError, "Not approved"):
            self.render(data, approved=True, edit={k: edited[k] for k in ("lines", "shows")})

    def test_render_is_blocked_without_a_shot_list(self):
        data = draft(("Hi.", shot()), ("Hi.", shot()), ("Hi.", shot()))
        del data["shows"]
        with self.assertRaisesRegex(ValueError, "shot list"):
            self.render(data)

    def test_render_is_blocked_while_an_asset_is_missing(self):
        data = draft(("Hi.", shot()), ("Look, a bird!", shot(objects=["blue bird"])), ("Hi.", shot()))
        with self.assertRaisesRegex(ValueError, "blue bird"):
            self.render(data)

    def test_shot_list_survives_save_recast_and_web_edit(self):
        data = draft(("Hi.", shot()), ("Hi.", shot()), ("Hi.", shot()))
        folder = studio.save_episode("bird", data)
        self.assertEqual(studio.read_json(folder / "script.json")["shows"], data["shows"])
        with mock.patch.object(studio, "ROOT", self.root):
            studio.recast({"cast": CAST}, "bird", "bird2", "bruno")
        self.assertEqual(studio.read_json(studio.EPISODES / "studio-bird2/script.json")["shows"], data["shows"])
        cfg = self.root / "studio.test.json"
        cfg.write_text(json.dumps({"llm": {"base_url": "http://127.0.0.1:9/v1", "model": "auto"},
                                   "background": "demo/bg.png",
                                   "cast": {"ducky": {"voice": "af_nicole", "cx": 540, "bottom": 1420, "width": 400,
                                                      "rig": {"file": "demo/blob.png"}}}}),
                       encoding="utf-8")
        app = web.StudioApp(cfg, render_runner=mock.Mock(), planner=mock.Mock())
        rows = app.episode("bird")["lines"]
        app.save("bird", {"title": "T", "description": "D", "lines": rows})
        self.assertEqual(studio.read_json(folder / "script.json")["shows"], data["shows"])

    def test_planner_is_asked_for_a_shot_list(self):
        prompt = studio.plan_prompt({"cast": CAST}, studio.load_profile({}))
        self.assertIn('"shows"', prompt)
        self.assertIn("3 settings", prompt)


class HoldingPoseTests(unittest.TestCase):
    def cast(self, idle=True):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "rig.json"
        path.write_text(json.dumps({"default_pose": "standing",
                                    "poses": {"standing": {}, "holding": {"holds": "red ball"}}}), encoding="utf-8")
        return {"pip": {"rig": {"pose_rig": str(path)}, "idle_default": idle}, "mimi": {}}

    def data(self, pose):
        ball = shot(objects=["red ball"])
        return {"lines": [["a", "pip", "A ball!", "Ball", 0.5, pose], ["b", "mimi", "Oh!", "Oh", 0.5]],
                "shows": {"a": ball, "b": ball}}

    def test_held_only_while_the_pose_is_on_screen(self):
        data = self.data("holding")
        self.assertEqual(story.held_by_line(data, self.cast()), {"a": {"red ball"}, "b": set()})
        self.assertEqual(story.held_by_line(data, self.cast(idle=False)), {"a": {"red ball"}, "b": {"red ball"}})

    def test_a_listener_can_keep_holding(self):
        data = self.data("holding")
        data["shows"]["b"] = shot(objects=["red ball"], rest={"pip": "holding"})
        self.assertEqual(story.held_by_line(data, self.cast())["b"], {"red ball"})

    def test_rest_and_from_are_checked_and_reach_the_timeline(self):
        lines = draft(("Bye.", shot(objects=["red ball"], rest={"ducky": "waving"}, **{"from": {"red ball": [1, 2]}})))
        self.assertEqual(story.shows_errors(lines, CAST, LIB), [])
        line = story.add_shots({"lines": [{"id": "l0"}]}, lines["shows"], CAST, LIB,
                               {"riverbank": "bg/r.png", "red-ball": "props/b.png"})["lines"][0]
        self.assertEqual((line["rest"], line["props"][0]["from"]), ({"ducky": "waving"}, {"cx": 1, "bottom": 2}))
        bad = draft(("Bye.", shot(objects=["red ball"], rest={"nobody": "x"}, **{"from": {"red ball": [1]}})))
        self.assertEqual(len(story.shows_errors(bad, CAST, LIB)), 2)
        self.assertTrue(studio.rest_errors(lines, {"ducky": ["standing"]}))

    def test_a_held_object_counts_as_shown(self):
        no_art = {**LIB, "props": []}  # such as a 16x9 frame the prop has no place in
        cast = self.cast(idle=False)
        self.assertEqual(story.missing(self.data("holding"), cast, no_art), [])
        self.assertTrue(story.missing(self.data("standing"), cast, no_art))
        self.assertEqual(story.art_names(self.data("holding")["shows"], cast, no_art)[1], [])
        rows = story.asset_table(self.data("holding"), cast, LIB)
        self.assertIn(("held in paw", "red ball", "reuse"), [(r["kind"], r["item"], r["status"]) for r in rows])

    def test_a_pose_without_holds_changes_nothing(self):
        cast = self.cast()
        self.assertEqual(story.asset_table(self.data("standing"), cast, LIB),
                         story.asset_table(self.data("standing"), {"pip": {}, "mimi": {}}, LIB))


if __name__ == "__main__":
    unittest.main()
