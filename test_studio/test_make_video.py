import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import studio  # noqa: E402
import youtube_private_upload as yt  # noqa: E402

CHANNEL = "UC" + "a" * 22
META = {"title": "T", "description": "D", "tags": ["a"]}
PROFILE = {"made_for_kids": True, "category_id": "27"}


class Refused(Exception):
    class resp:
        status = 400


class Call:
    def __init__(self, result):
        self.result = result

    def execute(self):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    def next_chunk(self, num_retries=0):
        return None, self.execute()


class FakeApi:
    def __init__(self, insert=None, thumb=None, states=("processing", "succeeded"), channel=CHANNEL):
        self.insert_result = insert or {"id": "vid1", "status": {"privacyStatus": "public"}}
        self.thumb, self.states, self.channel = thumb or {}, list(states), channel
        self.inserted, self.thumbs = [], []

    def channels(self):
        return type("C", (), {"list": lambda _, **k: Call({"items": [{"id": self.channel}]})})()

    def videos(self):
        def insert(_, **kw):
            self.inserted.append(kw["body"])
            return Call(self.insert_result)

        def listing(_, **kw):
            return Call({"items": [{"processingDetails": {"processingStatus": self.states.pop(0)}}]})

        return type("V", (), {"insert": insert, "list": listing})()

    def thumbnails(self):
        def put(_, **kw):
            self.thumbs.append(kw["videoId"])
            return Call(self.thumb)

        return type("T", (), {"set": put})()


class Upload(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def go(self, api, thumb="jpg"):
        return yt.upload(api, self.folder, META, PROFILE, CHANNEL, "public", "mp4", thumb, sleep=lambda s: None)

    def receipt(self):
        return json.loads((self.folder / "upload-receipt.json").read_text())

    def test_sets_fields_and_thumbnail_once(self):
        api = FakeApi()
        self.go(api)
        self.assertEqual(api.inserted[0]["status"], {"privacyStatus": "public", "selfDeclaredMadeForKids": True,
                                                     "containsSyntheticMedia": False})
        self.assertEqual(api.inserted[0]["snippet"]["tags"], ["a"])
        self.assertEqual((api.thumbs, self.receipt()["thumbnail"]), (["vid1"], True))
        with self.assertRaises(ValueError):
            self.go(api)
        self.assertEqual(len(api.inserted), 1)

    def test_refused_thumbnail_keeps_the_upload(self):
        self.assertEqual(self.go(FakeApi(thumb=Refused("no"))), "vid1")
        self.assertEqual((self.receipt()["state"], self.receipt()["thumbnail"]), ("uploaded", False))

    def test_interrupted_upload_blocks_a_retry_but_a_refused_one_does_not(self):
        with self.assertRaises(Refused):
            self.go(FakeApi(insert=Refused("bad title")))
        self.assertFalse((self.folder / "upload-receipt.json").exists())
        with self.assertRaises(OSError):
            self.go(FakeApi(insert=OSError("network")))
        with self.assertRaises(ValueError):
            self.go(FakeApi())

    def test_wrong_channel_uploads_nothing(self):
        api = FakeApi(channel="UC" + "b" * 22)
        with self.assertRaises(ValueError):
            self.go(api)
        self.assertEqual(api.inserted, [])


class Paste(unittest.TestCase):
    def test_a_fenced_chatbot_reply_is_read_and_needs_a_shot_list(self):
        cfg = {"cast": {"bird": {}}}
        with tempfile.TemporaryDirectory() as temp:
            draft = Path(temp) / "d.json"
            draft.write_text('Sure!\n```json\n{"title": "T", "lines": []}\n```\n', encoding="utf-8-sig")
            with mock.patch.object(studio, "episode_errors", return_value=[]) as check, \
                    mock.patch.object(studio, "cast_poses"), mock.patch.object(studio, "list_backgrounds"), \
                    mock.patch("builtins.print"):
                self.assertEqual(studio.import_draft(cfg, {"format": {}}, "x", draft, planned=True), 2)
            self.assertEqual(check.call_args.args[0]["title"], "T")


SHELL = shutil.which("pwsh") or shutil.which("powershell")


@unittest.skipUnless(os.name == "nt" and SHELL, "needs Windows PowerShell")
class Script(unittest.TestCase):
    def run_script(self, answers):
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "calls.txt"
            fake = Path(temp) / "python.cmd"  # records each call; prints an episode name for the naming call
            fake.write_text(f'@echo off\nif "%1"=="-c" (echo zz-test& exit /b 0)\necho %*>>"{log}"\n')
            subprocess.run([SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "make-video.ps1"),
                            "sharing toys", "-Config", "x.json"], input=answers, text=True, capture_output=True,
                           env={**os.environ, "STUDIO_PYTHON": str(fake)}, timeout=60, check=True)
            return log.read_text()

    def test_no_means_no_render(self):
        calls = self.run_script("n\n")
        self.assertIn('plan zz-test "sharing toys" --any-topic', calls)
        self.assertIn("shots zz-test", calls)
        self.assertNotIn("approve", calls)

    def test_upload_needs_a_second_yes(self):
        calls = self.run_script("y\nn\n")
        self.assertIn("render zz-test", calls)
        self.assertNotIn("youtube_private_upload", calls)
        self.assertIn("--privacy public --confirm-upload", self.run_script("y\ny\n"))


if __name__ == "__main__":
    unittest.main()
