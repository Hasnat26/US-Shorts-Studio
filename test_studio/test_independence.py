"""Planner independence: a shot list is required, the library is offered, and tags are written."""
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

CAST = {"pip": {}}
CFG = {"cast": CAST, "llm": {}}
SHOT = {"setting": "riverbank", "weather": "clear", "time": "day", "objects": []}
GOOD = {"title": "T", "description": "D", "tags": ["washing hands", "germs", "kids"],
        "lines": [["hook", "pip", "Look up!", "Look *up*!", 0.5], ["middle", "pip", "Hello.", "*Hello*", 0.5],
                  ["end", "pip", "Bye!", "*Bye*", 0]],
        "shows": {"hook": SHOT, "middle": SHOT, "end": SHOT}}
EMPTY = {"backgrounds": [], "props": []}
LIB = {"backgrounds": [{"name": "rb", "file": "a.png", "setting": "riverbank", "weather": "clear", "time": "day"},
                       {"name": "rb2", "file": "b.png", "setting": "riverbank", "weather": "clear", "time": "night"},
                       {"name": "g", "file": "c.png", "setting": "garden", "weather": "clear", "time": "day"}],
       "props": [{"name": "red-ball", "file": "d.png", "objects": ["red ball", "ball"]}]}


def without(key):
    return {k: v for k, v in GOOD.items() if k != key}


class PlanCase(unittest.TestCase):
    def plan(self, *replies, retries=None):
        """Run the planner on canned model replies. Returns (result, the messages of each request)."""
        sent, queue = [], [json.dumps(r) for r in replies]

        def fake_chat(llm, messages, max_tokens=1400):
            sent.append(list(messages))
            return queue.pop(0), "fake"

        with mock.patch.object(studio, "chat", fake_chat), mock.patch.object(studio, "list_backgrounds", lambda c: []), \
                mock.patch.object(story, "load_library", lambda root=None: EMPTY):
            out = studio.plan(CFG, "x", studio.load_profile({}), retries=len(replies) - 1 if retries is None else retries)
        return out, sent


class ShotListRequiredTests(PlanCase):
    def test_a_reply_without_shows_is_sent_back_with_the_line_ids(self):
        out, sent = self.plan(without("shows"), GOOD)
        self.assertEqual(out, GOOD)
        retry = sent[1][-1]["content"]
        self.assertIn('"shows"', retry)
        self.assertIn("hook, middle, end", retry)

    def test_a_shot_missing_for_one_line_is_named(self):
        _, sent = self.plan({**GOOD, "shows": {"hook": SHOT, "end": SHOT}}, GOOD)
        self.assertIn("no shot in shows for id 'middle'", sent[1][-1]["content"])

    def test_the_plan_fails_when_the_model_never_adds_shows(self):
        with self.assertRaisesRegex(ValueError, "shows"):
            self.plan(without("shows"), without("shows"))

    def test_a_hand_written_draft_without_shows_is_still_accepted(self):
        self.assertEqual(studio.episode_errors(without("shows"), CAST), [])


class LibraryInPromptTests(unittest.TestCase):
    def prompt(self, library, frame="9x16"):
        profile = {**studio.load_profile({}), "frame": frame}
        with mock.patch.object(story, "load_library", lambda root=None: library):
            return studio.plan_prompt({"cast": CAST}, profile, {}, ["forest-clearing"])

    def test_lists_each_setting_once_and_one_name_per_prop(self):
        prompt = self.prompt(LIB)
        self.assertIn("Prefer these settings: riverbank, garden.", prompt)
        self.assertIn("Prefer these objects: red ball.", prompt)
        self.assertNotIn("prefer the places listed above", prompt)

    def test_without_a_library_the_prompt_is_as_before(self):
        prompt = self.prompt(EMPTY)
        self.assertIn("prefer the places listed above", prompt)
        self.assertNotIn("Prefer these", prompt)

    def test_16x9_offers_only_what_has_wide_art(self):
        lib = {"backgrounds": [LIB["backgrounds"][0], {**LIB["backgrounds"][2], "wide": "w.png"}],
               "props": LIB["props"]}
        prompt = self.prompt(lib, "16x9")
        self.assertIn("Prefer these settings: garden.", prompt)
        self.assertNotIn("Prefer these objects", prompt)

    def test_a_large_library_is_cut_short(self):
        lib = {"backgrounds": [{"file": "a", "setting": f"place-{i}"} for i in range(40)], "props": []}
        self.assertNotIn("place-20", self.prompt(lib))


class TagTests(PlanCase):
    def test_the_prompt_asks_for_tags(self):
        with mock.patch.object(story, "load_library", lambda root=None: EMPTY):
            prompt = studio.plan_prompt({"cast": CAST}, studio.load_profile({}))
        self.assertIn("title, description, tags, lines", prompt)
        self.assertIn("3 to 5", prompt)

    def test_bad_tags_are_sent_back(self):
        bad = {"missing": None, "too few": ["a", "b"], "too many": list("abcdef"), "not a list": "a, b, c",
               "hashtag": ["#germs", "soap", "kids"], "punctuation": ["germs, soap", "a", "b"],
               "30 characters": ["x" * 30, "a", "b"], "blank": [" ", "a", "b"], "number": [1, "a", "b"]}
        for name, tags in bad.items():
            with self.subTest(name):
                reply = without("tags") if tags is None else {**GOOD, "tags": tags}
                _, sent = self.plan(reply, GOOD)
                self.assertIn("tags", sent[1][-1]["content"])

    def test_plain_words_in_any_language_pass(self):
        tags = ["x" * 29, "children's song", "hand-washing", "হাত ধোয়া"]
        out, _ = self.plan({**GOOD, "tags": tags})
        self.assertEqual(out["tags"], tags)


class SavedTagTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        for name, value in (("EPISODES", self.tmp / "episodes"), ("ROOT", self.tmp)):
            patch = mock.patch.object(studio, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_tags_are_saved_in_metadata(self):
        folder = studio.save_episode("a", GOOD)
        self.assertEqual(studio.read_json(folder / "metadata.json")["tags"], GOOD["tags"])
        self.assertNotIn("tags", studio.read_json(folder / "script.json"))

    def test_import_refuses_tags_that_packaging_would_refuse(self):
        draft = self.tmp / "d.json"
        studio.write_json(draft, {**GOOD, "tags": "germs"})
        with mock.patch.object(studio, "list_backgrounds", lambda c: []):
            self.assertEqual(studio.import_draft(CFG, studio.load_profile({}), "b", draft), 2)


if __name__ == "__main__":
    unittest.main()
