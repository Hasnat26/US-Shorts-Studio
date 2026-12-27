"""Checker mistakes found in real runs, and a retry when the router answers 502/503/504."""
import io
from pathlib import Path
import sys
import unittest
import urllib.error
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import story  # noqa: E402
import studio  # noqa: E402

LIB = {"backgrounds": [{"name": "g", "file": "g.png", "setting": "garden", "place": "outdoor", "objects": ["flower"]}],
       "props": []}


def errors(text, objects, mentions, who="pip"):
    shot = {"setting": "garden", "weather": "clear", "time": "day", "objects": objects, "mentions": mentions}
    return story.shows_errors({"lines": [["a", who, text, "c", 0]], "shows": {"a": shot}}, [who], LIB)


class CheckerTests(unittest.TestCase):
    def test_teeth_are_part_of_the_character(self):
        self.assertEqual(errors("Brush your teeth.", [], ["teeth"]), [])
        shot = {"setting": "garden", "objects": ["teeth"]}
        self.assertEqual(story.object_kind("teeth", shot, ["pip"], LIB), ("body part", "reuse"))

    def test_a_bird_has_no_teeth(self):
        self.assertTrue(errors("Brush your teeth.", ["teeth"], ["teeth"], who="mimi"))

    def test_a_time_of_day_is_not_an_object(self):
        for word in ("morning", "evening", "afternoon"):
            self.assertEqual(errors(f"We wash every {word}.", [], [word]), [], word)
            self.assertIn("take", " ".join(errors(f"We wash every {word}.", [word], [word])))

    def test_cookies_match_cookie(self):
        self.assertEqual(errors("Two cookies.", ["cookie"], ["cookies"]), [])

    def test_a_picnic_blanket_may_be_outdoors_but_a_bed_blanket_may_not(self):
        self.assertEqual(errors("Sit on the picnic blanket.", ["picnic blanket"], ["picnic blanket"]), [])
        self.assertIn("indoor", " ".join(errors("A warm blanket.", ["blanket"], ["blanket"])))

    def test_a_flower_does_not_show_a_flower_pot(self):
        self.assertIn("flower pot", " ".join(errors("Fill the flower pot.", ["flower"], ["flower pot"])))
        self.assertEqual(errors("A red apple.", ["apple"], ["red apple"]), [])


class Reply(io.BytesIO):
    def __enter__(self):
        return self


OK = b'{"model": "m", "choices": [{"message": {"content": "OK"}}]}'
LLM = {"base_url": "http://127.0.0.1:1/v1", "model": "auto"}


class RetryTests(unittest.TestCase):
    def chat(self, *outcomes):
        queue = list(outcomes)

        def fake_open(req, timeout):
            code = queue.pop(0)
            if code == 200:
                return Reply(OK)
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)

        with mock.patch.object(studio.urllib.request, "build_opener") as opener, \
                mock.patch.object(studio.time, "sleep"), mock.patch("sys.stderr", io.StringIO()):
            opener.return_value.open.side_effect = fake_open
            try:
                return studio.chat(LLM, [], 10), queue
            except urllib.error.HTTPError as e:
                return e.code, queue

    def test_a_bad_gateway_is_tried_again(self):
        self.assertEqual(self.chat(502, 503, 200)[0], ("OK", "m"))

    def test_it_gives_up_after_three_tries(self):
        self.assertEqual(self.chat(502, 502, 504, 200), (504, [200]))

    def test_a_wrong_key_is_not_tried_again(self):
        self.assertEqual(self.chat(401, 200), (401, [200]))


if __name__ == "__main__":
    unittest.main()
