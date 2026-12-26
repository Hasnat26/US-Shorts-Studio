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
                                            "width": 160, "float": False}])


class PropTests(unittest.TestCase):
    def test_two_names_for_one_prop_draw_it_once(self):
        lib = {**LIB, "props": [{**LIB["props"][0], "objects": ["red ball", "ball"]}]}
        data = draft(("A red ball.", shot(objects=["red ball", "ball"])))
        line = story.add_shots({"lines": [{"id": "l0"}]}, data["shows"], CAST, lib,
                               {"riverbank": "bg/r.png", "red-ball": "props/b.png"})["lines"][0]
        self.assertEqual(len(line["props"]), 1)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        patch = mock.patch.object(studio, "EPISODES", self.root / "episodes")
        patch.start()
        self.addCleanup(patch.stop)

    def render(self, data):
        folder = studio.save_episode("bird", data)
        cfg = {"cast": {"ducky": {"voice": "af_nicole", "rig": {"file": "demo/blob.png"}}},
               "background": "riverbank"}
        with mock.patch.object(studio, "run", side_effect=AssertionError("rendering started")), \
                mock.patch.object(story, "load_library", return_value=LIB), \
                mock.patch.object(studio, "list_backgrounds", return_value=["riverbank"]):
            studio.render(cfg, folder.name.removeprefix("studio-"))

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


if __name__ == "__main__":
    unittest.main()
