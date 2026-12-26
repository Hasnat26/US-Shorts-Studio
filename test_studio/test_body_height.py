"""Every pose of a character must render at the same body height (top of head to soles or belly).

rig.json says where the body starts and ends in each PNG ("body": [top, bottom]). The private rigs
are checked when they are on this machine; the public Pip rig is always checked.
"""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
RIGS = sorted([*ROOT.glob("characters/*/cut/rig.json"), *ROOT.glob("assets/characters/poses/*/cut/rig.json")])


def scale(rig, name):
    """PNG-to-scene factor of a pose relative to the default pose (mirror of posePlace/framePlace)."""
    base, p = rig["poses"][rig["default_pose"]], rig["poses"][name]
    if "body" in base and "body" in p:
        return (base["body"][1] - base["body"][0]) / (p["body"][1] - p["body"][0])
    return base["face"][2] / p["face"][2]


class BodyHeightTests(unittest.TestCase):
    def test_every_pose_has_the_same_body_height(self):
        self.assertTrue(RIGS)
        for path in RIGS:
            rig = json.loads(path.read_text(encoding="utf-8-sig"))
            for name, p in rig["poses"].items():
                with self.subTest(rig=path.relative_to(ROOT).as_posix(), pose=name):
                    self.assertIn("body", p)
                    top, bottom = p["body"]
                    self.assertTrue(0 <= top < bottom <= p["h"])

            heights = {n: (p["body"][1] - p["body"][0]) * scale(rig, n) for n, p in rig["poses"].items() if "body" in p}
            if heights:
                self.assertLessEqual(max(heights.values()) / min(heights.values()), 1.05, f"{path}: {heights}")

    def test_head_size_agrees_with_body_height(self):
        """A false face match shows up as a head size that does not fit the pose's body."""
        for path in RIGS:
            rig = json.loads(path.read_text(encoding="utf-8-sig"))
            base = rig["poses"][rig["default_pose"]]
            for name, p in rig["poses"].items():
                with self.subTest(rig=path.relative_to(ROOT).as_posix(), pose=name):
                    self.assertAlmostEqual(p["face"][2] * scale(rig, name) / base["face"][2], 1.0, delta=0.12)


if __name__ == "__main__":
    unittest.main()
