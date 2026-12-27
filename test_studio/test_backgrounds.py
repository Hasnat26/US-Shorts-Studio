"""Tests for the background library: per-line backgrounds in scripts, staging and the web rows."""
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("studio_web", ROOT / "scripts/studio_web.py")
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)
studio = web.studio

LIB = ["forest-clearing", "garden", "riverbank"]
CAST = {"pip": {}, "mimi": {}, "tito": {}}
POSES = {"pip": ["happy", "sad"]}
LINES = [["hook", "pip", "Hello friends!", "Hello!", 0.5, None, "forest-clearing"],
         ["two", "mimi", "Look at the flowers.", "Flowers!", 0.5],
         ["three", "pip", "Let's go to the river!", "To the river!", 0.5, "happy", "riverbank"],
         ["four", "tito", "Splash!", "Splash!", 0.5, None],
         ["end", "pip", "Bye bye!", "Bye!", 0, "sad"]]


def episode(lines):
    return {"title": "A walk", "description": "Pip walks.", "lines": json.loads(json.dumps(lines))}


def planned(lines):
    """A reply the planner accepts: the script plus its shot list and tags."""
    shot = {"setting": "garden", "weather": "clear", "time": "day", "objects": ["flower"], "mentions": []}
    return {**episode(lines), "tags": ["walk", "flowers", "river"], "shows": {line[0]: shot for line in lines}}


class LibraryTests(unittest.TestCase):
    def test_folder_is_scanned_when_config_has_no_list(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            self.assertEqual(studio.list_backgrounds({}, root), [])
            folder = root / studio.BG_DIR
            folder.mkdir(parents=True)
            for f in ("garden.png", "riverbank.JPG", "owl-tree.webp", "Bad Name.png", "notes.txt"):
                (folder / f).write_bytes(b"x")
            self.assertEqual(studio.list_backgrounds({}, root), ["garden", "owl-tree", "riverbank"])
            self.assertEqual(studio.background_file("riverbank", root).name, "riverbank.JPG")
            with self.assertRaises(ValueError):
                studio.background_file("pips-house", root)
            with self.assertRaises(ValueError):
                studio.background_file("../garden", root)

    def test_config_list_is_used_and_checked(self):
        self.assertEqual(studio.list_backgrounds({"backgrounds": ["garden"]}), ["garden"])
        for bad in ("garden", ["Garden"], ["a", "a"], [5]):
            with self.assertRaises(ValueError):
                studio.list_backgrounds({"backgrounds": bad})


class ScriptTests(unittest.TestCase):
    def test_seventh_item_accepted_and_old_lines_still_valid(self):
        self.assertEqual(studio.episode_errors(episode(LINES), CAST, poses=POSES, backgrounds=LIB), [])
        old = [line[:6] if line_pose_ok else line[:5] for line, line_pose_ok in
               ((l, studio.line_pose(l) is not None) for l in LINES)]
        self.assertEqual(studio.episode_errors(episode(old), CAST, poses=POSES), [])

    def test_unknown_background_and_empty_library(self):
        data = episode(LINES)
        data["lines"][0][6] = "moon"
        msg = " ".join(studio.episode_errors(data, CAST, poses=POSES, backgrounds=LIB))
        self.assertIn('background "moon" is not one of: forest-clearing, garden, riverbank', msg)
        msg = " ".join(studio.episode_errors(episode(LINES), CAST, poses=POSES))
        self.assertIn("no backgrounds are set up", msg)

    def test_pose_slot_must_be_null_for_poseless_speaker(self):
        data = episode(LINES)
        data["lines"][3] = data["lines"][3][:5] + ["happy", "garden"]  # tito has no poses
        self.assertIn("use null as the sixth item", " ".join(studio.episode_errors(data, CAST, poses=POSES, backgrounds=LIB)))
        data["lines"][3] = data["lines"][3][:5] + ["", "garden"]  # empty string counts as no pose
        self.assertEqual(studio.episode_errors(data, CAST, poses=POSES, backgrounds=LIB), [])
        data["lines"][3].append("extra")
        self.assertIn("line 4 must be", " ".join(studio.episode_errors(data, CAST, poses=POSES, backgrounds=LIB)))

    def test_place_given_as_pose_gets_a_clear_fix(self):
        data = episode(LINES)
        data["lines"][2] = data["lines"][2][:5] + ["riverbank"]  # pip has poses
        data["lines"][3] = data["lines"][3][:5] + ["garden"]     # tito has none
        msg = " ".join(studio.episode_errors(data, CAST, poses=POSES, backgrounds=LIB))
        self.assertIn('line 3: "riverbank" is a place, not a pose; put it as the seventh item', msg)
        self.assertIn('line 4: "garden" is a place, not a pose', msg)

    def test_plan_prints_every_problem_and_gives_room_for_thinking(self):
        cfg = {"cast": CAST, "backgrounds": LIB, "llm": {}}
        bad = planned(LINES)
        bad["lines"][0][1] = "ghost"
        sizes = []

        def fake_chat(llm, messages, max_tokens=1400):
            sizes.append(max_tokens)
            return json.dumps(bad), "m"

        err = io.StringIO()
        with mock.patch.object(studio, "chat", fake_chat), mock.patch.object(studio, "cast_poses", return_value=POSES), \
                mock.patch.object(studio.story, "load_library", return_value={"backgrounds": [], "props": []}), \
                mock.patch("sys.stderr", err), tempfile.TemporaryDirectory() as t, mock.patch.object(studio, "ROOT", Path(t)):
            with self.assertRaises(ValueError):
                studio.plan(cfg, "a walk", studio.load_profile({}), retries=1)
        out = err.getvalue()
        self.assertEqual(out.count('speaker "ghost" is not allowed'), 2)
        self.assertIn("Attempt 2: 1 problem(s).", out)
        self.assertEqual(sizes, [4096, 4096])

    def test_prompt_lists_backgrounds(self):
        with mock.patch.object(studio.story, "load_library", return_value={"backgrounds": [], "props": []}):
            prompt = studio.plan_prompt({"cast": CAST}, studio.load_profile({}), POSES, LIB)
        self.assertIn("forest-clearing, garden, riverbank", prompt)
        self.assertNotIn("seventh", prompt)  # render takes places from "shows"
        self.assertNotIn("null as the sixth item", prompt)

    def test_plan_sends_library_to_model_and_validator(self):
        cfg = {"cast": CAST, "backgrounds": LIB, "llm": {}}
        bad = planned(LINES)
        bad["lines"][2][6] = "beach"
        replies = iter([json.dumps(bad), json.dumps(planned(LINES))])
        with mock.patch.object(studio, "chat", side_effect=lambda *a, **k: (next(replies), "m")) as chat, \
                mock.patch.object(studio, "cast_poses", return_value=POSES), mock.patch("sys.stderr"), \
                mock.patch.object(studio.story, "load_library", return_value={"backgrounds": [], "props": []}):
            out = studio.plan(cfg, "a walk", studio.load_profile({}))
        self.assertEqual(out["lines"][2][6], "riverbank")
        self.assertIn("garden", chat.call_args_list[0][0][1][0]["content"])
        self.assertIn('background "beach"', chat.call_args_list[1][0][1][-1]["content"])


class RenderPartsTests(unittest.TestCase):
    def test_each_line_keeps_the_place_before_it(self):
        tl = {"lines": [{"id": l[0]} for l in LINES]}
        staged = {"forest-clearing": "bg/forest-clearing.png", "riverbank": "bg/riverbank.png"}
        out = studio.add_backgrounds(tl, LINES, "demo/bg.png", staged)
        self.assertEqual([i["bg"] for i in out["lines"]],
                         ["bg/forest-clearing.png", "bg/forest-clearing.png", "bg/riverbank.png",
                          "bg/riverbank.png", "bg/riverbank.png"])
        out = studio.add_backgrounds({"lines": [{"id": "two"}]}, LINES, "demo/bg.png", staged)
        self.assertEqual(out["lines"][0]["bg"], "demo/bg.png")  # no own background: config background

    def test_used_and_staged(self):
        cfg = {"background": "garden"}
        self.assertEqual(studio.used_backgrounds(cfg, LINES, LIB), ["garden", "forest-clearing", "riverbank"])
        self.assertEqual(studio.used_backgrounds({"background": "demo/bg.png"}, LINES, LIB),
                         ["forest-clearing", "riverbank"])
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / studio.BG_DIR).mkdir(parents=True)
            (root / studio.BG_DIR / "garden.jpg").write_bytes(b"jpg")
            with mock.patch.object(studio, "ROOT", root):
                self.assertEqual(studio.stage_backgrounds(["garden"]), {"garden": "bg/garden.jpg"})
                with self.assertRaises(ValueError):
                    studio.stage_backgrounds(["riverbank"])
            self.assertEqual((root / "public/bg/garden.jpg").read_bytes(), b"jpg")

    def test_recast_keeps_backgrounds(self):
        with tempfile.TemporaryDirectory() as t:
            episodes = Path(t) / "episodes"
            (episodes / "studio-old").mkdir(parents=True)
            (episodes / "studio-old" / "script.json").write_text(json.dumps({"lines": LINES}), encoding="utf-8")
            (episodes / "studio-old" / "metadata.json").write_text('{"title": "T", "description": ""}', encoding="utf-8")
            with mock.patch.object(studio, "EPISODES", episodes), mock.patch.object(studio, "ROOT", Path(t)), \
                    mock.patch("sys.stdout"):
                studio.recast({"cast": CAST}, "old", "new", "mimi")
            lines = json.loads((episodes / "studio-new" / "script.json").read_text(encoding="utf-8"))["lines"]
        self.assertEqual(lines[0], ["hook", "mimi", "Hello friends!", "Hello!", 0.5, None, "forest-clearing"])
        self.assertEqual(len(lines[1]), 5)


class WebTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        cfg = self.tmp / "studio.test.json"
        cfg.write_text(json.dumps({
            "llm": {"base_url": "http://127.0.0.1:9/v1", "model": "auto"}, "background": "demo/bg.png",
            "backgrounds": LIB,
            "cast": {k: {"voice": "af_sky", "cx": 540, "bottom": 1560, "width": 520, "rig": {"file": "demo/blob.png"}}
                     for k in CAST}}), encoding="utf-8")
        p = mock.patch.object(studio, "EPISODES", self.tmp / "episodes")
        p.start()
        self.addCleanup(p.stop)
        self.app = web.StudioApp(cfg, render_runner=mock.Mock(), planner=mock.Mock(return_value=episode(LINES)))
        self.app.poses = dict(POSES)

    def test_info_lists_backgrounds(self):
        info = self.app.info()
        self.assertEqual(info["backgrounds"], LIB)
        self.assertEqual(info["default_background"], "demo/bg.png")

    def test_rows_round_trip(self):
        studio.save_episode("walk", episode(LINES))
        ep = self.app.episode("walk")
        self.assertEqual(ep["lines"][0]["background"], "forest-clearing")
        self.assertNotIn("pose", ep["lines"][0])
        self.assertEqual(ep["lines"][2]["pose"], "happy")
        self.assertNotIn("background", ep["lines"][1])
        saved = self.app.save("walk", {"title": ep["title"], "description": ep["description"],
                                       "lines": ep["lines"], "approve": True})
        self.assertTrue(saved["approved"], saved["errors"])
        script = studio.read_json(self.app.folder("walk") / "script.json")["lines"]
        self.assertEqual(script, LINES[:3] + [LINES[3][:5], LINES[4]])

    def test_unknown_background_is_reported_not_approved(self):
        studio.save_episode("walk", episode(LINES))
        rows = self.app.episode("walk")["lines"]
        rows[1]["background"] = "moon"
        saved = self.app.save("walk", {"title": "A walk", "description": "", "lines": rows, "approve": True})
        self.assertFalse(saved["approved"])
        self.assertIn('background "moon"', " ".join(saved["errors"]))


if __name__ == "__main__":
    unittest.main()
