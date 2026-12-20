import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("studio", Path(__file__).resolve().parents[1] / "scripts/studio.py")
studio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(studio)


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.data = {"title": "Three Seeds", "description": "Count seeds.",
                     "lines": [["one", "pip", "One seed!", "One seed!", 0.5]]}

    def test_valid(self):
        self.assertEqual(studio.validate_episode(self.data, {"pip": {}}), self.data)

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


if __name__ == "__main__":
    unittest.main()
