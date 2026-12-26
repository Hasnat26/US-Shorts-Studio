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


def entry(keyword, overall, setting="garden", status="unused"):
    return {"keyword": keyword, "volume": 1000, "competition": 30.5, "overall": overall,
            "story_idea": "Pip tries " + keyword, "setting": setting, "source": "vidIQ",
            "checked": "2026-12-27", "status": status, "episode": None}


BANK = [entry("used one", 90, status="used"), entry("no art", 80, setting="moon"),
        entry("first best", 70), entry("second best", 70), entry("low", 50)]
LIBRARY = {"backgrounds": [{"name": "garden", "file": "backgrounds/garden.jpeg", "setting": "garden"}], "props": []}


class PickTests(unittest.TestCase):
    def test_highest_unused_with_a_library_setting_wins_and_ties_keep_bank_order(self):
        self.assertEqual(keyword_bank.pick(BANK, LIBRARY)["keyword"], "first best")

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
        self.plan = mock.Mock(return_value={"title": "T", "lines": []})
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

    def entries(self):
        return {e["keyword"]: e for e in json.loads(self.bank.read_text(encoding="utf-8"))}

    def test_topic_prints_the_pick_without_using_it(self):
        code, out = self.run_cli("topic")
        self.assertEqual(code, 0, out)
        self.assertIn("first best", out)
        self.assertEqual(self.entries()["first best"]["status"], "unused")

    def test_plan_without_a_topic_plans_from_the_bank_and_marks_it_used(self):
        code, out = self.run_cli("plan", "ep-one")
        self.assertEqual(code, 0, out)
        topic = self.plan.call_args.args[1]
        for part in ("first best", "Pip tries first best", "garden"):
            self.assertIn(part, topic)
        used = self.entries()["first best"]
        self.assertEqual((used["status"], used["episode"]), ("used", "ep-one"))

    def test_a_failed_plan_leaves_the_keyword_unused(self):
        self.plan.side_effect = ValueError("model failed")
        self.assertEqual(self.run_cli("plan", "ep-one")[0], 1)
        self.assertEqual(self.entries()["first best"]["status"], "unused")

    def test_plan_with_a_typed_topic_leaves_the_bank_alone(self):
        before = self.bank.read_bytes()
        self.assertEqual(self.run_cli("plan", "ep-one", "my own topic")[0], 0)
        self.assertEqual(self.bank.read_bytes(), before)

    def test_import_with_a_keyword_marks_it_used(self):
        with mock.patch.object(studio, "import_draft", return_value=0):
            code, out = self.run_cli("import", "ep-two", "draft.json", "--keyword", "low")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.entries()["low"]["status"], self.entries()["low"]["episode"]), ("used", "ep-two"))

    def test_import_that_is_invalid_marks_nothing(self):
        with mock.patch.object(studio, "import_draft", return_value=2):
            self.assertEqual(self.run_cli("import", "ep-two", "draft.json", "--keyword", "low")[0], 2)
        self.assertEqual(self.entries()["low"]["status"], "unused")

    def test_import_refuses_a_used_or_unknown_keyword_before_saving(self):
        for keyword in ("used one", "nonsense"):
            with mock.patch.object(studio, "import_draft") as save:
                self.assertEqual(self.run_cli("import", "ep-two", "draft.json", "--keyword", keyword)[0], 1)
            save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
