import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("yu", Path(__file__).resolve().parents[1] / "scripts/youtube_upload.py")
yu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(yu)


class BuildBodyTests(unittest.TestCase):
    meta = {"title": "T", "description": "Desc."}

    def test_defaults(self):
        b = yu.build_body(self.meta)
        self.assertEqual(b["status"], {"privacyStatus": "private", "selfDeclaredMadeForKids": True,
                                       "containsSyntheticMedia": False})
        self.assertEqual(b["snippet"]["categoryId"], "27")
        self.assertTrue(b["snippet"]["description"].endswith("#shorts"))
        self.assertIn("kids learning", b["snippet"]["tags"])

    def test_no_duplicate_shorts_tag_or_tags(self):
        b = yu.build_body({"title": "T", "description": "x #Shorts", "tags": ["kids learning", "pip"]})
        self.assertEqual(b["snippet"]["description"].lower().count("#shorts"), 1)
        self.assertEqual(b["snippet"]["tags"], ["kids learning", "pip"])

    def test_privacy_flag(self):
        self.assertEqual(yu.build_body(self.meta, "unlisted")["status"]["privacyStatus"], "unlisted")


if __name__ == "__main__":
    unittest.main()
