"""Planner independence: a shot list is required, the library is offered, and tags are written."""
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

CAST = {"pip": {}}
CFG = {"cast": CAST, "llm": {}}
SHOT = {"setting": "riverbank", "weather": "clear", "time": "day", "objects": [], "mentions": []}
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
        self.assertEqual(out, {**GOOD, "model": "fake"})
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
        self.assertNotIn("forest-clearing", prompt)

    def test_without_a_library_the_prompt_is_as_before(self):
        prompt = self.prompt(EMPTY)
        self.assertIn("Prefer these settings: forest-clearing.", prompt)
        self.assertNotIn("Prefer these objects", prompt)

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


class TagsNeverFailThePlanTests(PlanCase):
    BAD = {**GOOD, "tags": ["#germs"]}

    def quiet(self, *replies):
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            out, _ = self.plan(*replies)
        return out, err.getvalue()

    def test_bad_or_missing_tags_are_dropped_with_a_warning(self):
        for name, reply in {"bad": self.BAD, "missing": without("tags")}.items():
            with self.subTest(name):
                out, err = self.quiet(reply, reply, reply)
                self.assertEqual(out, {**without("tags"), "model": "fake"})
                self.assertIn("Warning: no tags saved", err)

    def test_a_good_story_survives_a_worse_retry(self):
        worse = {"not json": "oops", "broken story": {**GOOD, "lines": []}}
        for name, reply in worse.items():
            with self.subTest(name), mock.patch.object(studio, "save_raw_reply", lambda a, c: studio.ROOT / "x"):
                out, _ = self.quiet(self.BAD, reply, reply)
                self.assertEqual(out, {**without("tags"), "model": "fake"})

    def test_a_good_story_survives_the_model_going_away_on_a_retry(self):
        replies = [json.dumps(self.BAD)]

        def fake_chat(llm, messages, max_tokens=1400):
            if replies:
                return replies.pop(), "fake"
            raise ValueError("LLM request failed")

        with mock.patch.object(studio, "chat", fake_chat), mock.patch.object(studio, "list_backgrounds", lambda c: []), \
                mock.patch.object(story, "load_library", lambda root=None: EMPTY), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(studio.plan(CFG, "x", studio.load_profile({})), {**without("tags"), "model": "fake"})

    def test_a_broken_story_still_fails(self):
        with self.assertRaises(ValueError), mock.patch("sys.stderr", io.StringIO()):
            self.plan(without("shows"), without("shows"))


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


PLACES = {"backgrounds": [
    {"file": "a", "setting": "garden", "place": "outdoor", "objects": ["flower"]},
    {"file": "b", "setting": "bedroom", "place": "indoor"}],
    "props": [{"objects": ["stepping stone"]}, {"objects": ["firefly"]}, {"objects": ["bush"]},
              {"objects": ["watering can"]}]}


def errors(text, library=PLACES, cast=("pip", "mimi"), **shot):
    shot = {"setting": "garden", "weather": "clear", "time": "day", "objects": [], **shot}
    data = {"lines": [["hook", "pip", text, "Look!", 0.5]], "shows": {"hook": shot}}
    return " ".join(story.shows_errors(data, {c: {} for c in cast}, library))


class MentionTests(unittest.TestCase):
    def test_a_mention_that_is_not_shown_is_named(self):
        self.assertIn("'roots'", errors("Tiny roots drink.", mentions=["roots"]))
        self.assertEqual(errors("Tiny roots drink.", mentions=["roots"], objects=["roots"]), "")

    def test_a_mention_must_be_a_word_of_the_line(self):
        self.assertIn("does not say", errors("Hello.", mentions=["soap"], objects=["soap"]))

    def test_cast_weather_and_setting_count_as_shown(self):
        self.assertEqual(errors("Mimi, rain on the garden!", weather="rain", mentions=["Mimi", "rain", "garden"]), "")
        self.assertIn("'mimi'", errors("Hi Mimi!", mentions=["mimi"], on=["pip"]).lower())

    def test_mentions_must_be_a_list_of_names(self):
        self.assertIn("mentions", errors("Hi.", mentions="roots"))

    def test_the_planner_asks_for_mentions(self):
        data = {"lines": [["hook"]], "shows": {"hook": {"objects": []}}}
        self.assertIn("mentions", " ".join(studio.shot_list_errors(data)))


class TextScanTests(unittest.TestCase):
    def test_library_names_and_their_plurals_must_be_shown(self):
        for text, word in {"Two fireflies!": "firefly", "Green bushes.": "bush",
                           "Hop on the stepping stones.": "stepping stone",
                           "Fill the watering cans.": "watering can"}.items():
            with self.subTest(text):
                self.assertIn(repr(word), errors(text))
                self.assertEqual(errors(text, objects=[word]), "")


class IndoorOutdoorTests(unittest.TestCase):
    def test_indoor_things_are_refused_outdoors(self):
        for thing in ("cozy bed", "pillows", "blanket", "glowing nightlight", "stuffed bear"):
            with self.subTest(thing):
                self.assertIn("indoor", errors("Hi.", objects=[thing]))
                self.assertEqual(errors("Hi.", objects=[thing], setting="bedroom"), "")

    def test_a_flower_bed_is_outdoor(self):
        self.assertEqual(errors("Hi.", objects=["flower bed"]), "")

    def test_the_prompt_says_which_settings_are_outdoor(self):
        with mock.patch.object(story, "load_library", lambda root=None: PLACES):
            prompt = studio.plan_prompt({"cast": CAST}, studio.load_profile({}))
        self.assertIn("garden (outdoor), bedroom (indoor)", prompt)
        self.assertIn('"mentions"', prompt)


class ModelNameTests(PlanCase):
    def test_the_writing_model_is_saved_in_metadata(self):
        out, _ = self.plan({**GOOD, "model": "claimed"})
        self.assertEqual(out["model"], "fake")
        with tempfile.TemporaryDirectory() as t, mock.patch.object(studio, "EPISODES", Path(t) / "e"):
            folder = studio.save_episode("a", out)
            meta = studio.read_json(folder / "metadata.json")
        self.assertEqual(meta["model"], "fake")
        self.assertEqual(studio.metadata_errors(meta), [])


if __name__ == "__main__":
    unittest.main()
