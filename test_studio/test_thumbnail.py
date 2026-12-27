"""Thumbnails: frame choice, face-free text placement and the output file. No ffmpeg or video needed."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import studio  # noqa: E402
import thumbnail  # noqa: E402
from PIL import Image  # noqa: E402

POSE = {"w": 400, "h": 600, "face": [200, 200, 1.0]}
RIG = {"kind": "poses", "default_pose": "standing", "head": {"w": 300, "h": 300}, "ref": [150, 150],
       "poses": {"standing": POSE}}


def props(fmt="16x9", bottom=900, cx=960):
    lines = [{"speaker": "pip", "from": 0, "to": 30, "on": ["pip"]},
             {"speaker": "pip", "from": 90, "to": 120, "on": ["pip"]}]
    return {"format": fmt, "timeline": {"fps": 30, "durationInFrames": 180, "lines": lines},
            "cast": {"pip": {"rig": RIG, "cx": cx, "bottom": bottom, "width": 400}}}


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class ThumbnailTests(unittest.TestCase):
    def test_words_come_from_the_plan_or_else_the_title(self):
        title = "Pip's Strawberry Seed | Learning to Wait"
        self.assertEqual(thumbnail.words_for({"title": title}), ["PIP'S", "STRAWBERRY", "SEED"])
        self.assertEqual(thumbnail.words_for({"title": title, "thumbnail": {"text": "so long"}}), ["SO", "LONG"])
        with self.assertRaisesRegex(ValueError, "3 words"):
            thumbnail.words_for({}, "one two three four")

    def test_candidates_are_the_quiet_gaps_with_the_camera_applied(self):
        found = thumbnail.candidates(props())
        self.assertEqual(len(found), 2)
        for c, line in zip(found, props()["timeline"]["lines"]):
            self.assertGreater(c["frame"], line["to"])
        # line 1 is zoom 1.0: head 300x300 centred on the face, 400 px above the feet
        self.assertEqual([round(v) for v in found[0]["faces"][0]], [540, 233, 740, 433])
        self.assertGreater(found[1]["faces"][0][2] - found[1]["faces"][0][0], 200)  # line 2 pushes in

    def test_text_is_inside_the_safe_area_and_off_the_face(self):
        for fmt, face in (("16x9", (340, 30, 940, 400)), ("9x16", (200, 200, 880, 800))):
            size, rows = thumbnail.layout(["MY", "STRAWBERRY", "SEED"], [face], fmt)
            left, top, right, bottom = thumbnail.FORMATS[fmt]["safe"]
            self.assertGreaterEqual(size, thumbnail.FORMATS[fmt]["sizes"][0])
            for _, box in rows:
                self.assertTrue(box[0] >= left and box[1] >= top and box[2] <= right and box[3] <= bottom, box)
                self.assertFalse(overlap(box, face), box)

    def test_no_room_means_no_thumbnail(self):
        self.assertIsNone(thumbnail.layout(["HI"], [(0, 0, 1280, 720)], "16x9"))

    def test_make_writes_the_right_size_under_2mb_and_keeps_an_existing_file(self):
        for fmt, size, frame in (("16x9", (1280, 720), (1920, 1080)), ("9x16", (1080, 1920), (1080, 1920))):
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                studio.write_json(tmp / "props.json", props(fmt, 900 if fmt == "16x9" else 1440,
                                                            960 if fmt == "16x9" else 540))
                studio.write_json(tmp / "metadata.json", {"title": "Little Seed"})
                (tmp / "video.mp4").write_bytes(b"x")
                noise = Image.effect_noise(frame, 100).convert("RGB")  # hardest picture to compress
                with mock.patch.object(thumbnail, "grab", return_value=noise):
                    out = thumbnail.make(tmp, tmp / "video.mp4", tmp / "thumb.jpg")
                    with self.assertRaisesRegex(ValueError, "exists"):
                        thumbnail.make(tmp, tmp / "video.mp4", tmp / "thumb.jpg")
                with Image.open(out) as img:
                    self.assertEqual(img.size, size)
                self.assertLess(out.stat().st_size, 2_000_000)


if __name__ == "__main__":
    unittest.main()
