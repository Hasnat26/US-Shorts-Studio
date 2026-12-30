"""The hook advice on the first line (docs/STORY-FIRST.md step 1). Advice only: nothing is blocked."""
import io
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import story  # noqa: E402
import studio  # noqa: E402


def episode(text, objects=(), pose=None, enter=None):
    line = ["hook", "pip", text, text, 0.4] + ([pose] if pose else [])
    shot = {"setting": "forest", "weather": "clear", "time": "day", "objects": list(objects)}
    if enter:
        shot["enter"] = enter
    return {"lines": [line, ["end", "pip", "Bye now.", "Bye now.", 0.4]], "shows": {"hook": shot, "end": {}}}


class HookNoteTests(unittest.TestCase):
    def test_a_short_question_with_something_to_see_needs_no_note(self):
        self.assertEqual(story.hook_notes(episode("Where did my seed go?", ["seed"])), [])
        self.assertEqual(story.hook_notes(episode("Look, a bird!", pose="pointing"), {"pip": "standing"}), [])
        self.assertEqual(story.hook_notes(episode('"Whoa!"', enter={"ball": "glide-right"})), [])

    def test_too_long(self):
        notes = story.hook_notes(episode("Today we are going to learn all about how little seeds grow!", ["seed"]))
        self.assertEqual(len(notes), 1)
        self.assertIn("12 words", notes[0])

    def test_neither_question_nor_exclamation(self):
        notes = story.hook_notes(episode("This is a seed.", ["seed"]))
        self.assertEqual(len(notes), 1)
        self.assertIn("question", notes[0])

    def test_nothing_to_see_and_the_default_pose_is_no_action(self):
        notes = story.hook_notes(episode("Hello friends!", pose="standing"), {"pip": "standing"})
        self.assertEqual(len(notes), 1)
        self.assertIn("nothing happens", notes[0])

    def test_an_empty_script_gets_no_note(self):
        self.assertEqual(story.hook_notes({"lines": []}), [])


class HookAdviceStaysAdviceTests(unittest.TestCase):
    def test_validate_stays_ok_and_prints_the_note(self):
        data = episode("This is a seed.", ["seed"])
        out = io.StringIO()
        with mock.patch.object(studio, "default_poses", return_value={}), mock.patch("sys.stdout", out):
            studio.print_hook_notes(data, {"cast": {}})
        self.assertIn("NOTE hook:", out.getvalue())

    def test_the_planner_is_told_the_hook_rule(self):
        cfg = {"cast": {"pip": {}}}
        prompt = studio.plan_prompt(cfg, {**studio.DEFAULT_PROFILE, "frame": "9x16"})
        self.assertIn("The first line is the hook", prompt)


if __name__ == "__main__":
    unittest.main()
