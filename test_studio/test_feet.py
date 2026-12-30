"""Characters stand on their soles, not on the bottom edge of their PNG."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "test_studio"))
import face_rig  # noqa: E402
from test_rig import HAVE_IMAGE, studio  # noqa: E402

if HAVE_IMAGE:
    from PIL import Image, ImageDraw


@unittest.skipUnless(HAVE_IMAGE, "numpy, Pillow and scipy are needed")
class Feet(unittest.TestCase):
    def rig(self, lift=0, perch=False):
        """A rig whose one pose is a body with two legs, with transparent padding under the soles."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cut = self.cut = Path(tmp.name) / "characters" / "x" / "cut"
        cut.mkdir(parents=True)
        im = Image.new("RGBA", (100, 200), (0, 0, 0, 0))
        draw = ImageDraw.Draw(im)
        draw.rectangle((5, 20, 94, 140), fill=(200, 100, 50, 255))  # body, wider than the feet
        draw.rectangle((30, 141, 39, 179), fill=(200, 100, 50, 255))  # left leg
        draw.rectangle((60, 141, 74, 179), fill=(200, 100, 50, 255))  # right leg
        draw.rectangle((0, 190, 99, 199), fill=(0, 0, 0, 40))  # a faint halo is not a sole
        for name in ("stand", "eyes", *face_rig.SHAPES):
            im.save(cut / f"{name}.png")
        box = {"cx": 50, "cy": 60, "w": 10, "h": 5}
        pose = {"file": "stand.png", "w": 100, "h": 200, "face": [50, 60, 1], "lift": lift}
        extra = {"perch": {**box, "file": "eyes.png"}} if perch else {}
        (cut / "rig.json").write_text(json.dumps({**extra,
            "kind": "poses", "default_pose": "stand", "ref": [50, 60], "poses": {"stand": pose},
            "mouth": {**box, "files": {s: f"{s}.png" for s in face_rig.SHAPES}},
            "eyes": {**box, "file": "eyes.png"}}), encoding="utf-8")
        return face_rig.load_rig(cut / "rig.json")

    def test_loading_a_rig_finds_the_soles_and_the_feet_span(self):
        pose = self.rig()["poses"]["stand"]
        self.assertEqual(pose["feet"], 180)
        self.assertEqual(pose["foot"], [30, 75])
        self.assertEqual(pose["span"], [5, 95])  # the painted body, side to side

    def test_the_soles_land_on_the_ground_line(self):
        rig = self.rig()
        _, top, _, _ = studio._box(rig, "stand", {"cx": 0, "bottom": 900, "width": 50})
        self.assertAlmostEqual(top + 180 * 0.5, 900)

    def test_a_lifted_pose_keeps_its_hop(self):
        rig = self.rig(lift=0.1)
        _, top, _, _ = studio._box(rig, "stand", {"cx": 0, "bottom": 900, "width": 50})
        self.assertAlmostEqual(900 - (top + 180 * 0.5), 0.1 * 200 * 0.5)

    def test_a_perched_character_stays_where_it_was_on_its_branch(self):
        rig = self.rig(perch=True)
        _, top, _, _ = studio._box(rig, "stand", {"cx": 0, "bottom": 900, "width": 50})
        self.assertAlmostEqual(top, 900 - 200 * 0.5)

    def test_the_soles_are_measured_on_the_art_that_is_drawn(self):
        """Staging trims each pose's rim, so the drawn soles are higher than the source's."""
        import sheet_cut
        self.rig()
        root = self.cut.parents[2]

        def trim(img):
            a = img.convert("RGBA")
            a.paste((0, 0, 0, 0), (0, 179, a.width, a.height))
            return a

        with mock.patch.object(studio, "ROOT", root), mock.patch.object(sheet_cut, "defringe", trim):
            staged = studio.stage_rig("x", {"pose_rig": "characters/x/cut/rig.json"})
        self.assertEqual(staged["poses"]["stand"]["feet"], 179)

    def test_a_rig_still_loads_without_pillow(self):
        self.rig()
        with mock.patch.dict(sys.modules, {"PIL": None}):
            rig = face_rig.load_rig(self.cut / "rig.json")
        self.assertNotIn("feet", rig["poses"]["stand"])


if __name__ == "__main__":
    unittest.main()
