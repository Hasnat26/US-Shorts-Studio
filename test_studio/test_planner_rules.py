"""Tests for planner rules: minimum length, what "objects" may hold, lesson words and preferred models."""
import io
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

EMPTY = {"backgrounds": [], "props": []}
SHOT = {"setting": "garden", "weather": "clear", "time": "day", "objects": [], "mentions": []}
GOOD = {"title": "Hands", "description": "Washing.", "tags": ["soap", "hands", "kids"],
        "lines": [[i, "pip", "Soap, scrub, rinse.", "Wash!", 0.5] for i in ("a", "b", "c")],
        "shows": {i: SHOT for i in ("a", "b", "c")}}
CFG = {"cast": {"pip": {}}, "llm": {}}


class PlanTests(unittest.TestCase):
    def plan(self, *replies, **kwargs):
        seen, queue = [], iter(replies)

        def fake_chat(llm, messages, max_tokens=1400):
            seen.append([m["content"] for m in messages])
            return json.dumps(next(queue)), "m"

        with tempfile.TemporaryDirectory() as t, mock.patch.object(studio, "ROOT", Path(t)), \
                mock.patch.object(studio, "chat", fake_chat), mock.patch("sys.stderr", io.StringIO()), \
                mock.patch.object(studio.story, "load_library", return_value=EMPTY):
            profile = studio.load_profile({})
            return studio.plan(CFG, "x", profile, retries=len(replies) - 1, **kwargs), seen

    def test_a_short_script_is_sent_back_and_not_padded(self):
        short = {**GOOD, "lines": GOOD["lines"][:2]}
        _, seen = self.plan(short, GOOD)
        self.assertIn("minimum is 3", seen[1][-1])
        self.assertIn("do not pad", seen[1][-1])
        with self.assertRaisesRegex(ValueError, "minimum is 3"):
            self.plan(short)

    def test_lesson_words_are_asked_for_and_enforced(self):
        silent = {**GOOD, "lines": [[i, "pip", "Hello.", "Hi!", 0.5] for i in ("a", "b", "c")]}
        _, seen = self.plan(silent, GOOD, must=["soap", "scrub", "rinse"])
        self.assertIn("soap, scrub, rinse", seen[0][0])
        self.assertIn("soap, scrub, rinse", seen[1][-1])


class ProfileTests(unittest.TestCase):
    def profile(self, **extra):
        folder = Path(tempfile.mkdtemp(dir=ROOT / "test_studio"))
        try:
            (folder / "profile.json").write_text(json.dumps(
                {"id": "t", "made_for_kids": True, "category_id": "27", **extra}), encoding="utf-8")
            return studio.load_profile({"channel_profile": str(folder / "profile.json")})
        finally:
            (folder / "profile.json").unlink()
            folder.rmdir()

    def test_long_form_has_a_minimum_of_8_unless_the_profile_says_otherwise(self):
        self.assertEqual(self.profile(frame="16x9", format={"max_lines": 40})["format"]["min_lines"], 8)
        self.assertEqual(self.profile(frame="16x9", format={"min_lines": 12, "max_lines": 40})["format"]["min_lines"], 12)
        self.assertEqual(self.profile()["format"]["min_lines"], 3)


class ObjectTests(unittest.TestCase):
    def errors(self, objects, text="Hi.", mentions=(), setting="garden"):
        data = {"lines": [["a", "pip", text, "x", 0]],
                "shows": {"a": {**SHOT, "setting": setting, "objects": objects, "mentions": list(mentions)}}}
        return " ".join(story.shows_errors(data, {"pip": {}}, EMPTY))

    def test_setting_sky_day_and_night_are_not_objects(self):
        for bad in ("garden", "sky", "night sky", "blue sky", "day", "night"):
            self.assertIn("setting, time and weather", self.errors([bad]), bad)
        for fine in ("night lamp", "garden gate", "flower"):
            self.assertEqual(self.errors([fine]), "", fine)

    def test_a_mentioned_sky_needs_no_object(self):
        self.assertEqual(self.errors([], text="Look at the sky today.", mentions=["sky"]), "")


class ModelTests(unittest.TestCase):
    def chat(self, llm, failing):
        asked = []

        def fake_one(llm, model, messages, max_tokens):
            asked.append(model)
            if model in failing:
                raise OSError("down")
            return "ok", model

        with mock.patch.object(studio, "chat_model", fake_one), mock.patch("sys.stderr", io.StringIO()):
            return studio.chat(llm, []), asked

    def test_preferred_models_in_order_then_the_configured_choice(self):
        llm = {"model": "auto", "models": ["one", "two"]}
        self.assertEqual(self.chat(llm, ()), (("ok", "one"), ["one"]))
        self.assertEqual(self.chat(llm, ("one",))[1], ["one", "two"])
        self.assertEqual(self.chat(llm, ("one", "two"))[1], ["one", "two", "auto"])
        self.assertEqual(self.chat({"model": "auto"}, ())[1], ["auto"])
        with self.assertRaises(OSError):
            self.chat(llm, ("one", "two", "auto"))

    def test_bad_list_is_refused(self):
        for bad in ("one", [1], [""]):
            with self.assertRaisesRegex(ValueError, "llm.models"):
                self.chat({"model": "auto", "models": bad}, ())


if __name__ == "__main__":
    unittest.main()
