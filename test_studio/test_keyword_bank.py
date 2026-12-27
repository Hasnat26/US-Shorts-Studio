"""Tests for the keyword bank: picking a topic and marking it used once an episode is planned from it."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import keyword_bank  # noqa: E402
import studio  # noqa: E402


def entry(keyword, overall, setting="garden", status="unused", props=(), must=()):
    return {"keyword": keyword, "volume": 1000, "competition": 30.5, "overall": overall,
            "story_idea": "Pip tries " + keyword, "setting": setting, "source": "vidIQ",
            "checked": "2026-12-27", "status": status, "episode": None, "must_include": list(must),
            "needs": {"settings": [setting], "props": list(props)}}


BANK = [entry("used one", 90, status="used"), entry("no art", 80, setting="moon"),
        entry("no prop", 75, props=["soap"]), entry("first best", 70, props=["flower", "red ball"]),
        entry("second best", 70), entry("low", 50, must=["soap", "rinse"])]
STORY = {"lines": [["a", "pip", "Hi.", "Hi.", 0]],
         "shows": {"a": {"setting": "garden", "weather": "clear", "time": "day", "objects": []}}}
LIBRARY = {"backgrounds": [{"name": "garden", "file": "backgrounds/garden.jpeg", "setting": "garden", "objects": ["flower"]}],
           "props": [{"name": "red-ball", "objects": ["red ball"]}]}


class PickTests(unittest.TestCase):
    def test_highest_unused_with_a_library_setting_wins_and_ties_keep_bank_order(self):
        best, skipped = keyword_bank.pick(BANK, LIBRARY)
        self.assertEqual(best["keyword"], "first best")
        self.assertEqual([(e["keyword"], gone) for e, gone in skipped],
                         [("no art", ["setting moon"]), ("no prop", ["prop soap"])])

    def test_a_typed_topic_is_matched_to_keywords_by_their_words(self):
        bank = [entry(k, 1) for k in ("washing hands for kids", "brushing teeth for kids", "sharing for kids",
                                      "taking turns for kids", "clean up song", "bedtime story for kids")]
        for topic, want in (("Why we wash our hands before we eat", ["washing hands for kids"]),
                            ("Pip brushes their teeth", ["brushing teeth for kids"]),
                            ("Mimi shares berries", ["sharing for kids"]),
                            ("Take turns with the ball", ["taking turns for kids"]),
                            ("Time to clean up", ["clean up song"]),
                            ("A walk in the garden", [])):
            self.assertEqual([e["keyword"] for e in keyword_bank.matching(bank, topic)], want, topic)

    def test_lesson_words_must_be_spoken(self):
        lines = [["a", "pip", "Soaps first!", "x", 0], ["b", "pip", "Now scrubbing.", "x", 0]]
        self.assertEqual(keyword_bank.lesson_errors(lines, ["soap"]), [])
        errors = keyword_bank.lesson_errors(lines, ["soap", "scrub", "rinse"])
        self.assertEqual(len(errors), 1)
        self.assertIn("scrub, rinse", errors[0])

    def test_blocked_entries_of_the_committed_bank(self):
        bank = {e["keyword"]: e for e in json.loads((ROOT / "data/keyword-bank.json").read_text(encoding="utf-8"))}
        for keyword, room in (("brushing teeth for kids", "bathroom"), ("clean up song", "bedroom"),
                              ("bedtime routine for kids", "bedroom"), ("bedtime routine for kids", "bathroom")):
            self.assertIn(room, bank[keyword]["needs"]["settings"])
        washing = bank["washing hands for kids"]
        self.assertEqual(washing["must_include"], ["soap", "scrub", "rinse", "germs"])
        self.assertEqual(washing["needs"]["props"], ["water basin", "soap", "towel"])
        self.assertEqual(washing["status"], "unused")
        self.assertTrue(all(e["must_include"] for e in bank.values()))

    def test_nothing_left_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "No unused keyword"):
            keyword_bank.pick(BANK, {"backgrounds": [], "props": []})

    def test_the_committed_bank_is_complete(self):
        bank = json.loads((ROOT / "data/keyword-bank.json").read_text(encoding="utf-8"))
        self.assertEqual(len(bank), 20)
        self.assertEqual(len({e["keyword"] for e in bank}), 20)
        for e in bank:
            self.assertEqual(set(e), set(entry("x", 1)))
            self.assertIn(e["status"], ("unused", "used"))


class CommandTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.bank = self.root / "keyword-bank.json"
        self.bank.write_text(json.dumps(BANK), encoding="utf-8")
        self.plan = mock.Mock(return_value={"title": "T", **STORY})
        for patch in (mock.patch.object(keyword_bank, "BANK", self.bank),
                      mock.patch.object(studio, "EPISODES", self.root / "episodes"),
                      mock.patch.object(studio, "load_config", return_value={"cast": {"pip": {}}}),
                      mock.patch.object(studio.story, "load_library", return_value=LIBRARY),
                      mock.patch.object(studio, "plan", self.plan)):
            patch.start()
            self.addCleanup(patch.stop)

    def run_cli(self, *argv):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["studio.py", *argv]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = studio.main()
        return code, out.getvalue()

    def keyword_of(self, name):
        return json.loads((self.root / "episodes" / ("studio-" + name) / "keyword.json").read_text("utf-8"))["keyword"]

    def test_approve_marks_the_keyword_used_once(self):
        self.run_cli("plan", "ep-one")
        for _ in range(2):
            code, out = self.run_cli("approve", "ep-one")
            self.assertEqual(code, 0, out)
        used = self.entries()["first best"]
        self.assertEqual((used["status"], used["episode"]), ("used", "ep-one"))

    def test_approve_refuses_a_story_that_lost_its_lesson(self):
        self.run_cli("plan", "ep-one", "my topic", "--keyword", "low")
        code, out = self.run_cli("approve", "ep-one")
        self.assertEqual(code, 2, out)
        self.assertIn("soap, rinse", out)
        self.assertEqual(self.entries()["low"]["status"], "unused")

    def test_only_a_successful_approve_records_approval(self):
        self.run_cli("plan", "ep-one", "my topic", "--keyword", "low")
        folder = self.root / "episodes" / "studio-ep-one"
        self.run_cli("approve", "ep-one")  # lesson words missing
        self.assertFalse(studio.approved(folder))
        self.run_cli("plan", "ep-two", "my own topic")
        self.assertFalse(studio.approved(self.root / "episodes" / "studio-ep-two"))
        self.assertEqual(self.run_cli("approve", "ep-two")[0], 0)
        self.assertTrue(studio.approved(self.root / "episodes" / "studio-ep-two"))

    def test_approve_without_a_keyword_leaves_the_bank_alone(self):
        self.run_cli("plan", "ep-one", "my own topic")
        before = self.bank.read_bytes()
        self.assertEqual(self.run_cli("approve", "ep-one")[0], 0)
        self.assertEqual(self.bank.read_bytes(), before)

    def test_a_keyword_without_its_art_cannot_be_planned(self):
        code, out = self.run_cli("plan", "ep-one", "my topic", "--keyword", "no prop")
        self.assertEqual(code, 1, out)
        self.assertIn("prop soap", out)
        self.plan.assert_not_called()

    def entries(self):
        return {e["keyword"]: e for e in json.loads(self.bank.read_text(encoding="utf-8"))}

    def test_topic_prints_the_pick_without_using_it(self):
        code, out = self.run_cli("topic")
        self.assertEqual(code, 0, out)
        self.assertIn("first best", out)
        self.assertIn("prop soap", out)
        self.assertIn("setting moon", out)
        self.assertEqual(self.entries()["first best"]["status"], "unused")

    def test_plan_without_a_topic_plans_from_the_bank_and_marks_it_used(self):
        code, out = self.run_cli("plan", "ep-one")
        self.assertEqual(code, 0, out)
        topic = self.plan.call_args.args[1]
        for part in ("first best", "Pip tries first best", "garden"):
            self.assertIn(part, topic)
        self.assertEqual(self.entries()["first best"]["status"], "unused")
        self.assertEqual(self.keyword_of("ep-one"), "first best")

    def test_a_failed_plan_leaves_the_keyword_unused(self):
        self.plan.side_effect = ValueError("model failed")
        self.assertEqual(self.run_cli("plan", "ep-one")[0], 1)
        self.assertEqual(self.entries()["first best"]["status"], "unused")

    def test_plan_with_a_typed_topic_leaves_the_bank_alone(self):
        before = self.bank.read_bytes()
        self.assertEqual(self.run_cli("plan", "ep-one", "my own topic")[0], 0)
        self.assertEqual(self.bank.read_bytes(), before)

    def test_import_with_a_keyword_records_it(self):
        def saved(*args):
            (self.root / "episodes/studio-ep-two").mkdir(parents=True)
            return 0

        with mock.patch.object(studio, "import_draft", saved):
            code, out = self.run_cli("import", "ep-two", "draft.json", "--keyword", "low")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.keyword_of("ep-two"), self.entries()["low"]["status"]), ("low", "unused"))

    def test_import_that_is_invalid_marks_nothing(self):
        with mock.patch.object(studio, "import_draft", return_value=2):
            self.assertEqual(self.run_cli("import", "ep-two", "draft.json", "--keyword", "low")[0], 2)
        self.assertEqual(self.entries()["low"]["status"], "unused")

    def test_plan_with_a_keyword_keeps_the_typed_topic_and_passes_the_lesson(self):
        code, out = self.run_cli("plan", "ep-one", "my topic", "--keyword", "low")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.plan.call_args.args[1], "my topic")
        self.assertEqual(self.plan.call_args.kwargs["must"], ["soap", "rinse"])
        self.assertEqual(self.keyword_of("ep-one"), "low")

    def test_import_with_a_keyword_refuses_a_draft_without_the_lesson(self):
        draft = self.root / "draft.json"
        draft.write_text(json.dumps({"title": "T", "description": "d",
                                     "lines": [[i, "pip", "Hi.", "Hi.", 0] for i in ("a", "b", "c")]}), encoding="utf-8")
        code, out = self.run_cli("import", "ep-two", str(draft), "--keyword", "low")
        self.assertEqual(code, 2, out)
        self.assertIn("soap, rinse", out)
        self.assertFalse((self.root / "episodes").exists())

    def test_import_refuses_a_used_or_unknown_keyword_before_saving(self):
        for keyword in ("used one", "nonsense"):
            with mock.patch.object(studio, "import_draft") as save:
                self.assertEqual(self.run_cli("import", "ep-two", "draft.json", "--keyword", keyword)[0], 1)
            save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
