"""Thumbnails: what goes in the picture, face-free text and the output files. No video or real art needed."""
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

POSE = {"file": "cast/pip/a.png", "w": 400, "h": 600, "face": [200, 200, 1.0]}
RIG = {"head": {"w": 300, "h": 300}, "ref": [150, 150],
       "poses": {name: POSE for name in ("standing", "sad", "surprised", "jumping", "waving")}}
TITLE = {"title": "Pip's Strawberry Seed | Waiting"}


def line(speaker, prop=None, pose=None, time="day", bg="bg/garden.png"):
    return {"speaker": speaker, "pose": pose, "time": time, "bg": bg,
            "props": [{"src": f"props/{prop}.png"}] if prop else []}


def props(fmt="16x9"):
    lines = [line("pip", "strawberry-seed-bag", "sad"), line("mimi", "sprout"),
             line("pip", "strawberry-plant", "surprised"), line("mimi", "strawberry-plant", time="night")]
    return {"format": fmt, "background": "bg/garden.png", "timeline": {"lines": lines},
            "cast": {"pip": {"rig": RIG}, "mimi": {"rig": RIG}}}


def fake_art(public):
    size = (1920, 1080) if public.startswith("bg/") else (400, 600)
    noise = Image.effect_noise(size, 100).convert("RGBA")  # hardest picture to compress
    return noise


class ThumbnailTests(unittest.TestCase):
    def test_words_come_from_the_plan_or_else_the_title(self):
        self.assertEqual(thumbnail.words_for(TITLE), ["PIP'S", "STRAWBERRY", "SEED"])
        self.assertEqual(thumbnail.words_for({**TITLE, "thumbnail": {"text": "so long"}}), ["SO", "LONG"])
        with self.assertRaisesRegex(ValueError, "3 words"):
            thumbnail.words_for({}, "one two three four")

    def test_the_named_object_and_clear_emotions_are_chosen(self):
        shots = thumbnail.plan(props(), TITLE, ["MY", "STRAWBERRY!"], 3)
        self.assertEqual({s["hero"] for s in shots}, {"pip"})
        self.assertEqual({s["thing"] for s in shots}, {"props/strawberry-plant.png"})
        self.assertEqual([s["pose"] for s in shots], ["jumping", "waving", "surprised"])  # happiest first, never sad
        self.assertEqual(thumbnail.plan(props(), TITLE, ["MY"], 1)[0]["pose"], "jumping")  # even if never acted
        self.assertEqual(thumbnail.plan(props(), TITLE, ["SPROUT"], 1)[0]["thing"], "props/sprout.png")

    def test_text_is_one_or_two_balanced_lines_safe_and_off_the_face(self):
        for fmt, face in (("16x9", (340, 300, 640, 600)), ("9x16", (200, 600, 700, 1100))):
            for words in (["MY", "STRAWBERRY!"], ["GROW,", "LITTLE", "SEED!"]):
                size, rows = thumbnail.layout(words, [face], fmt)
                left, top, right, bottom = thumbnail.FORMATS[fmt]["safe"]
                self.assertIn(len(rows), (1, 2))
                self.assertGreaterEqual(size, thumbnail.FORMATS[fmt]["sizes"][0])
                for _, box in rows:
                    self.assertTrue(box[0] >= left and box[1] >= top and box[2] <= right and box[3] <= bottom, box)
                    self.assertFalse(box[0] < face[2] and face[0] < box[2] and box[1] < face[3] and face[1] < box[3])
        self.assertIsNone(thumbnail.layout(["HI"], [(0, 0, 1280, 720)], "16x9"))

    def test_the_character_and_the_object_stand_side_by_side(self):
        def art(public):
            size = {"bg": (1920, 1080), "cast": (900, 600), "props": (900, 600)}[public.split("/")[0]]
            return Image.new("RGBA", size, "red")  # solid and wide: the hardest to keep apart

        for fmt in ("16x9", "9x16"):
            for option, shot in enumerate(thumbnail.plan(props(fmt), TITLE, ["MY", "STRAWBERRY!"], 3)):
                with mock.patch.object(thumbnail, "art", art), \
                        mock.patch.object(thumbnail, "place", wraps=thumbnail.place) as place, \
                        mock.patch.object(thumbnail, "layout", wraps=thumbnail.layout) as layout:
                    image = thumbnail.compose(props(fmt), shot, ["MY", "STRAWBERRY!"], option)
                thing, hero = (thumbnail.box_of(*call.args[1:]) for call in place.call_args_list)
                self.assertGreaterEqual(max(thing[0] - hero[2], hero[0] - thing[2]), 30, (fmt, option))
                for box in (thing, hero):
                    self.assertTrue(box[0] >= 0 and box[1] >= 0 and box[2] <= image.width and box[3] <= image.height)
                self.assertEqual(layout.call_args.args[1], [thing, hero])  # the words clear both

    def test_make_writes_the_right_sizes_under_2mb_and_keeps_existing_files(self):
        for fmt, size in (("16x9", (1280, 720)), ("9x16", (1080, 1920))):
            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(thumbnail, "art", fake_art):
                tmp = Path(tmp)
                studio.write_json(tmp / "props.json", props(fmt))
                studio.write_json(tmp / "metadata.json", TITLE)
                paths = thumbnail.make(tmp, tmp, "seed", "My Strawberry!", 3)
                self.assertEqual(paths[-1].name, "seed-thumbnail-options.jpg")
                for path in paths[:-1]:
                    with Image.open(path) as img:
                        self.assertEqual(img.size, size)
                    self.assertLess(path.stat().st_size, 2_000_000)
                with self.assertRaisesRegex(ValueError, "exists"):
                    thumbnail.make(tmp, tmp, "seed", "My Strawberry!", 3)
                self.assertEqual(thumbnail.make(tmp, tmp, "seed")[0].name, "studio-seed-thumbnail.jpg")


if __name__ == "__main__":
    unittest.main()
