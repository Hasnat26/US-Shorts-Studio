import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location("studio", Path(__file__).resolve().parents[1] / "scripts/studio.py")
studio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(studio)


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.data = {"title": "Three Seeds", "description": "Count seeds.",
                     "lines": [["one", "pip", "One seed!", "One seed!", 0.5]]}

    def test_valid(self):
        self.assertEqual(studio.validate_episode(self.data, {"pip": {}}), self.data)

    def test_the_caption_is_an_optional_key_word_marker(self):
        self.data["lines"][0][3] = ""
        self.assertEqual(studio.validate_episode(self.data, {"pip": {}}), self.data)
        for bad in (None, 5, "x" * 46):
            self.data["lines"][0][3] = bad
            with self.assertRaises(ValueError, msg=repr(bad)):
                studio.validate_episode(self.data, {"pip": {}})

    def test_unknown_speaker(self):
        with self.assertRaises(ValueError):
            studio.validate_episode(self.data, {"other": {}})

    def test_duplicate_ids(self):
        self.data["lines"] *= 2
        with self.assertRaises(ValueError):
            studio.validate_episode(self.data, {"pip": {}})

    def test_invalid_pause(self):
        self.data["lines"][0][4] = -1
        with self.assertRaises(ValueError):
            studio.validate_episode(self.data, {"pip": {}})

    def test_paths(self):
        self.assertEqual(studio.safe_slug("red-apple"), "studio-red-apple")
        for bad in ("../secret", "A", "a/b", ""):
            with self.assertRaises(ValueError):
                studio.safe_slug(bad)

    def test_endpoint(self):
        self.assertEqual(studio.endpoint({"base_url": "http://127.0.0.1:11434/v1"}),
                         "http://127.0.0.1:11434/v1/chat/completions")
        with self.assertRaises(ValueError):
            studio.endpoint({"base_url": "https://example.org/v1"})
        self.assertEqual(studio.endpoint({"base_url": "https://example.org/v1", "allow_remote": True}),
                         "https://example.org/v1/chat/completions")


GOOD = {"title": "Three Seeds", "description": "Count seeds.",
        "lines": [["hook", "pip", "Look, seeds!", "Look, *seeds*!", 0.5],
                  ["count", "pip", "One, two, three!", "*1, 2, 3*!", 0.4],
                  ["end", "pip", "Three seeds!", "Three *seeds*!", 0]]}
SHOT = {"setting": "garden", "weather": "clear", "time": "day", "objects": [], "mentions": []}
PLANNED = {**GOOD, "tags": ["seeds", "counting", "kids"], "shows": {line[0]: SHOT for line in GOOD["lines"]}}
CFG = {"llm": {"base_url": "http://127.0.0.1:31415/v1", "model": "auto"}, "cast": {"pip": {}}}


class ProfileTests(unittest.TestCase):
    def test_default_profile_without_config_key(self):
        prof = studio.load_profile({})
        self.assertTrue(prof["made_for_kids"])
        self.assertEqual(prof["format"]["max_lines"], 8)

    def test_example_profiles_load(self):
        kids = studio.load_profile({"channel_profile": "config/channels/example-kids/profile.json"})
        adult = studio.load_profile({"channel_profile": "config/channels/example-explainer/profile.json"})
        self.assertTrue(kids["made_for_kids"])
        self.assertFalse(adult["made_for_kids"])
        self.assertTrue((kids["dir"] / "voice.md").is_file())

    def test_profile_outside_repo_refused(self):
        with self.assertRaises(ValueError):
            studio.load_profile({"channel_profile": "../outside.json"})

    def test_profile_cannot_exceed_hard_limits(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", dir=studio.ROOT, delete=False) as f:
            json.dump({"id": "x", "made_for_kids": False, "category_id": "27",
                       "format": {"max_caption_chars": 80}}, f)
        try:
            with self.assertRaises(ValueError):
                studio.load_profile({"channel_profile": Path(f.name).name})
        finally:
            Path(f.name).unlink()

    def test_made_for_kids_required(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", dir=studio.ROOT, delete=False) as f:
            json.dump({"id": "x", "category_id": "27"}, f)
        try:
            with self.assertRaises(ValueError):
                studio.load_profile({"channel_profile": Path(f.name).name})
        finally:
            Path(f.name).unlink()


class ErrorListTests(unittest.TestCase):
    def test_all_problems_listed_with_line_numbers(self):
        bad = json.loads(json.dumps(GOOD))
        bad["lines"][1][1] = "ghost"
        bad["lines"][2][3] = "x" * 50
        errors = studio.episode_errors(bad, {"pip": {}}, studio.DEFAULT_PROFILE["format"])
        self.assertEqual(len(errors), 2)
        self.assertIn("line 2", errors[0])
        self.assertIn("line 3", errors[1])

    def test_profile_format_is_stricter(self):
        fmt = {**studio.DEFAULT_PROFILE["format"], "min_lines": 4}
        self.assertTrue(studio.episode_errors(GOOD, {"pip": {}}, fmt))
        self.assertEqual(studio.episode_errors(GOOD, {"pip": {}}), [])

    def test_metadata(self):
        self.assertEqual(studio.metadata_errors({"title": "A", "tags": ["one"],
                                                  "thumbnail": {"text": "ONE TWO", "idea": "x"}}), [])
        self.assertTrue(studio.metadata_errors({"thumbnail": {"text": "one two three four"}}))
        self.assertTrue(studio.metadata_errors({"tags": ["t"] * 16}))
        self.assertTrue(studio.metadata_errors({"description": "<b>no</b>"}))
        self.assertTrue(studio.metadata_errors({"privacy": "public"}))


class ModelReplyTests(unittest.TestCase):
    def test_extract_json(self):
        reply = "<think>plan</think>Sure!\n```json\n" + json.dumps(GOOD) + "\n```"
        self.assertEqual(studio.extract_json(reply), GOOD)
        with self.assertRaises(ValueError):
            studio.extract_json("no json here")

    def test_extract_json_tolerates_prose_fences_and_reports_cut_off(self):
        obj = json.dumps(GOOD)
        for reply in ("Here is the script:\n" + obj + "\nHope it helps {smile}",
                      "```json\n" + obj + "\n```\nNote: {not json}",
                      "<think>{draft: maybe}</think>" + obj,
                      "Sure {x} then " + obj):
            self.assertEqual(studio.extract_json(reply), GOOD, reply)
        with self.assertRaisesRegex(ValueError, "cut off"):
            studio.extract_json(obj[: len(obj) // 2])
        with self.assertRaisesRegex(ValueError, "empty"):
            studio.extract_json("<think>long thinking that never ends")
        with self.assertRaisesRegex(ValueError, "empty"):
            studio.extract_json(None)

    def test_plan_retries_with_problems(self):
        bad = json.loads(json.dumps(PLANNED))
        bad["lines"][0][1] = "ghost"
        replies = iter([("not json", "m"), (json.dumps(bad), "m"), (json.dumps(PLANNED), "m")])
        seen = []

        def fake_chat(llm, messages, max_tokens=1400):
            seen.append([m["content"] for m in messages])
            return next(replies)

        with tempfile.TemporaryDirectory() as t, mock.patch.object(studio, "ROOT", Path(t)), \
                mock.patch.object(studio, "chat", fake_chat), mock.patch("sys.stderr", io.StringIO()), \
                mock.patch.object(studio.story, "load_library", return_value={"backgrounds": [], "props": []}):
            self.assertEqual(studio.plan(CFG, "seeds", studio.load_profile({}), retries=2), {**PLANNED, "model": "m"})
            self.assertEqual((Path(t) / "src/private/plan-debug/attempt-1.txt").read_text(encoding="utf-8"), "not json")
        self.assertEqual(len(seen), 3)
        self.assertIn("speaker", seen[2][-1])

    def test_plan_gives_up(self):
        with mock.patch.object(studio, "chat", lambda *a, **k: ("{}", "m")), mock.patch("sys.stderr", io.StringIO()):
            with self.assertRaises(ValueError):
                studio.plan(CFG, "seeds", studio.load_profile({}), retries=1)


class ImportTests(unittest.TestCase):
    def test_import_validates_then_saves(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "draft.json"
            bad = dict(GOOD, title="")
            draft.write_text(json.dumps(bad))
            with mock.patch.object(studio, "EPISODES", Path(tmp) / "episodes"), \
                    mock.patch.object(studio, "ROOT", Path(tmp)), mock.patch("sys.stdout", io.StringIO()) as out:
                self.assertEqual(studio.import_draft(CFG, studio.load_profile({}), "seeds", draft), 2)
                self.assertIn("INVALID", out.getvalue())
                draft.write_text(json.dumps(GOOD))
                self.assertEqual(studio.import_draft(CFG, studio.load_profile({}), "seeds", draft), 0)
                folder = Path(tmp) / "episodes" / "studio-seeds"
                self.assertEqual(json.loads((folder / "script.json").read_text())["lines"], GOOD["lines"])
                meta = Path(tmp) / "meta.json"
                meta.write_text(json.dumps({"tags": ["seeds"], "thumbnail": {"text": "SEEDS", "idea": "a seed"}}))
                self.assertEqual(studio.merge_metadata("seeds", meta), 0)
                merged = json.loads((folder / "metadata.json").read_text())
                self.assertEqual(merged["title"], "Three Seeds")
                self.assertEqual(merged["tags"], ["seeds"])
                self.assertEqual(studio.validate_saved(CFG, studio.load_profile({}), "seeds"), 0)


if __name__ == "__main__":
    unittest.main()
