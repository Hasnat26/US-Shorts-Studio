"""Tests for the sheet cutter, the pose-swap face rig and the studio's pose support.

Image tests draw their own synthetic sheets, so no character art is needed. They are skipped
when numpy, Pillow or scipy is not installed.
"""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import face_rig  # noqa: E402

spec = importlib.util.spec_from_file_location("studio", ROOT / "scripts/studio.py")
studio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(studio)

try:
    import numpy as np
    from PIL import Image, ImageDraw
    import scipy  # noqa: F401
    import sheet_cut
    HAVE_IMAGE = True
except ImportError:
    HAVE_IMAGE = False

PAPER = (250, 244, 231)
INK = (110, 70, 50)
FUR = (253, 250, 240)  # almost the paper colour, like a cream character on cream paper


def figure(draw, cx, cy, r, gap=False):
    """A round 'character': near-paper fill, ink outline (optionally with a small gap), a pale glow outside."""
    draw.ellipse((cx - r - 4, cy - r - 4, cx + r + 4, cy + r + 4), outline=(254, 252, 246), width=3)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=FUR, outline=INK, width=5)
    if gap:
        draw.rectangle((cx - 2, cy - r - 3, cx + 2, cy - r + 6), fill=FUR)
    draw.ellipse((cx - 10, cy - 10, cx + 10, cy + 10), fill=(60, 40, 30))


def sheet(path, centres, r=60, size=(700, 300), gap=False):
    img = Image.new("RGB", size, PAPER)
    rng = np.random.default_rng(1)
    noise = rng.integers(-1, 2, (size[1], size[0], 3))
    img = Image.fromarray(np.clip(np.asarray(img).astype(int) + noise, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    for cx, cy in centres:
        figure(d, cx, cy, r, gap)
    img.save(path)


@unittest.skipUnless(HAVE_IMAGE, "numpy, Pillow and scipy are needed")
class SheetCutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = self.dir / "sheet.png"

    def tearDown(self):
        self.tmp.cleanup()

    def test_finds_figures_in_reading_order(self):
        sheet(self.src, [(500, 150), (120, 150), (310, 150)])
        paths = sheet_cut.cut(self.src, self.dir / "out", ["a", "b", "c"], margin=6)
        self.assertEqual([p.name for p in paths], ["a.png", "b.png", "c.png"])
        sizes = []
        for p in paths:
            with Image.open(p) as im:  # closed at once, so Windows can delete the temp folder
                sizes.append(im.size)
        for w, h in sizes:
            self.assertAlmostEqual(w, 2 * 60 + 2 * 6 + 6, delta=8)

    def test_background_clear_and_near_paper_fill_kept(self):
        sheet(self.src, [(150, 150)], gap=True)
        (path,) = sheet_cut.cut(self.src, self.dir / "out", ["one"], margin=10)
        a = np.asarray(Image.open(path).getchannel("A"))
        h, w = a.shape
        self.assertEqual(a[2, 2], 0)                     # corner: paper is gone
        self.assertEqual(a[h // 2 + 30, w // 2], 255)    # fill inside the outline stays, though it is paper-coloured
        self.assertEqual(a[h // 2 - 40, w // 2], 255)    # also just inside the small outline gap
        self.assertLess(a[5, w // 2], 10)                # the pale glow outside the ink is cleared

    def test_name_count_must_match(self):
        sheet(self.src, [(120, 150), (310, 150)])
        with self.assertRaises(ValueError):
            sheet_cut.cut(self.src, self.dir / "out", ["only-one"])

    def test_skip_and_grid(self):
        sheet(self.src, [(120, 80), (500, 80), (120, 220), (500, 220)], r=50, size=(640, 300))
        paths = sheet_cut.cut(self.src, self.dir / "out", ["a", "-", "c", "d"], grid=(2, 2))
        self.assertEqual([p.name for p in paths], ["a.png", "c.png", "d.png"])

    def test_touching_row_split_at_thinnest_columns(self):
        sheet(self.src, [(100, 150), (222, 150), (344, 150)], r=60, size=(450, 300))
        paths = sheet_cut.cut(self.src, self.dir / "out", ["a", "b", "c"], margin=0)
        self.assertEqual(len(paths), 3)

    def test_match_height(self):
        sheet(self.src, [(150, 150)], r=40)
        (small,) = sheet_cut.cut(self.src, self.dir / "s", ["small"], margin=0)
        big = self.dir / "big.png"
        sheet(big, [(150, 150)], r=100, size=(320, 320))
        (scaled,) = sheet_cut.cut(big, self.dir / "b", ["big"], margin=0, match_height=small)
        self.assertAlmostEqual(sheet_cut.trimmed_height(Image.open(scaled)),
                               sheet_cut.trimmed_height(Image.open(small)), delta=2)


def draw_head(mouth="rest", eyes_open=True, size=(300, 240)):
    """A plain cartoon head on transparency: outline, two eyes, a mouth that changes shape."""
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((20, 20, 280, 230), fill=FUR + (255,), outline=INK + (255,), width=5)
    for ex in (105, 195):
        if eyes_open:
            d.ellipse((ex - 13, 100, ex + 13, 130), fill=(50, 35, 28, 255))
        else:
            d.arc((ex - 16, 105, ex + 16, 125), 200, 340, fill=(50, 35, 28, 255), width=4)
    d.polygon([(140, 140), (160, 140), (150, 152)], fill=(240, 160, 160, 255))
    shapes = {"rest": (130, 165, 170, 172), "ah": (125, 160, 175, 200), "ee": (120, 162, 180, 182),
              "oh": (135, 158, 165, 198), "oo": (140, 165, 160, 185), "m": (128, 168, 172, 171)}
    x0, y0, x1, y1 = shapes[mouth]
    d.ellipse((x0, y0, x1, y1), fill=(120, 50, 50, 255), outline=(60, 30, 25, 255), width=3)
    return img


@unittest.skipUnless(HAVE_IMAGE, "numpy, Pillow and scipy are needed")
class FaceRigBuildTests(unittest.TestCase):
    def test_build_finds_face_and_scale(self):
        with tempfile.TemporaryDirectory() as t:
            cut = Path(t)
            for s in face_rig.SHAPES:
                draw_head(s).save(cut / f"head-{s}.png")
            draw_head(eyes_open=False).save(cut / "head-blink.png")
            # two poses: the same head on a body, at 0.8 and 1.0 scale, at known places
            for name, k, (hx, hy) in (("stand", 0.8, (90, 40)), ("big", 1.0, (60, 30))):
                pose = Image.new("RGBA", (420, 600), (0, 0, 0, 0))
                d = ImageDraw.Draw(pose)
                d.rounded_rectangle((110, 250, 310, 580), 40, fill=(120, 160, 200, 255), outline=INK + (255,), width=5)
                head = draw_head().resize((round(300 * k), round(240 * k)), Image.LANCZOS)
                pose.alpha_composite(head, (hx, hy))
                pose.save(cut / f"{name}.png")
            face_rig.build(cut, ["stand", "big"], lift={"big": 0.05}, shake=["big"])
            rig = face_rig.load_rig(cut / "rig.json")
            self.assertTrue((cut / "calibration.png").is_file())
            for s in face_rig.SHAPES:
                self.assertTrue((cut / f"mouth-{s}.png").is_file())
            # mouth patch must sit on the drawn mouth (head pixels 150, ~172)
            self.assertAlmostEqual(rig["mouth"]["cx"], 150, delta=8)
            self.assertAlmostEqual(rig["mouth"]["cy"], 178, delta=12)
            self.assertAlmostEqual(rig["eyes"]["cy"], 115, delta=8)
            for name, k, (hx, hy) in (("stand", 0.8, (90, 40)), ("big", 1.0, (60, 30))):
                p = rig["poses"][name]
                self.assertAlmostEqual(p["face"][2], k, delta=0.06)
                x, y, *_ = face_rig.patch_place(p, rig["mouth"], rig["ref"], "mouth")
                self.assertAlmostEqual(x, hx + 150 * k, delta=6)
                self.assertAlmostEqual(y, hy + rig["mouth"]["cy"] * k, delta=6)
            self.assertEqual(rig["poses"]["big"]["lift"], 0.05)
            self.assertTrue(rig["poses"]["big"]["shake"])
            # a hand-tuned pose survives a rebuild
            rig["poses"]["stand"].update({"face": [1, 2, 0.5], "manual": True})
            rig["poses"]["big"]["faces"] = "left"
            (cut / "rig.json").write_text(json.dumps(rig), encoding="utf-8")
            face_rig.build(cut, ["stand", "big"])
            self.assertEqual(face_rig.load_rig(cut / "rig.json")["poses"]["stand"]["face"], [1, 2, 0.5])
            self.assertEqual(face_rig.load_rig(cut / "rig.json")["poses"]["big"]["faces"], "left")


@unittest.skipUnless(HAVE_IMAGE, "needs numpy, Pillow and scipy")
class FlapBuildTests(unittest.TestCase):
    def test_flap_frames_found_and_looped_on_pose(self):
        with tempfile.TemporaryDirectory() as t:
            cut = Path(t)
            for s in face_rig.SHAPES:
                draw_head(s).save(cut / f"head-{s}.png")
            draw_head(eyes_open=False).save(cut / "head-blink.png")
            # wings up adds height above the head, wings down below it: the head sits at different PNG spots
            for name, (hx, hy), wing in (("flying", (60, 60), None), ("flap-up", (60, 160), (20, 0, 400, 120)),
                                         ("flap-down", (60, 60), (20, 400, 400, 560))):
                pose = Image.new("RGBA", (420, 600), (0, 0, 0, 0))
                d = ImageDraw.Draw(pose)
                if wing:
                    d.ellipse(wing, fill=(230, 200, 90, 255), outline=INK + (255,), width=5)
                pose.alpha_composite(draw_head(), (hx, hy))
                pose.save(cut / f"{name}.png")
            face_rig.build(cut, ["flying"], flap={"flying": ["flap-up", "flap-down"]})
            rig = face_rig.load_rig(cut / "rig.json")
            self.assertEqual(rig["poses"]["flying"]["flap"], ["flap-up", "flap-down"])
            self.assertEqual(face_rig.flap_frames(rig), {"flap-up", "flap-down"})
            self.assertAlmostEqual(rig["poses"]["flap-up"]["face"][1] - rig["poses"]["flap-down"]["face"][1], 100, delta=6)
            fly, up, down = rig["poses"]["flying"], rig["poses"]["flap-up"], rig["poses"]["flap-down"]
            for q, head in ((up, (60, 160)), (down, (60, 60))):  # pinned to the flying pose's head at (60, 60)
                self.assertAlmostEqual(q["face"][0] - fly["face"][0], head[0] - 60, delta=3)
                self.assertAlmostEqual(q["face"][1] - fly["face"][1], head[1] - 60, delta=3)
                self.assertAlmostEqual(q["face"][2] / fly["face"][2], 1, delta=0.03)
                self.assertAlmostEqual(q.get("rot", 0), fly.get("rot", 0), delta=2)
            with Image.open(cut / "calibration.png") as sheet:  # closed at once, so Windows can delete the temp folder
                self.assertGreater(sheet.height, 3 * 520)  # three pose rows plus the overlaid flap check
            # a rebuild without --flap keeps the loop
            face_rig.build(cut, ["flying", "flap-up", "flap-down"])
            self.assertEqual(face_rig.load_rig(cut / "rig.json")["poses"]["flying"]["flap"], ["flap-up", "flap-down"])


class FlapRigTests(unittest.TestCase):
    def example(self):
        return json.loads((ROOT / "config/rigs/example-pose-rig.json").read_text(encoding="utf-8"))

    def test_flap_checked(self):
        rig = self.example()
        rig["poses"]["jumping"]["flap"] = ["standing", "waving"]
        self.assertEqual(face_rig.rig_errors(rig), [])
        for bad, word in ((["standing"], "2 to 8"), (["standing", "ghost"], "ghost is not one of"),
                          (["standing", "jumping"], "must not flap itself")):
            rig["poses"]["jumping"]["flap"] = bad
            if word == "must not flap itself":
                rig["poses"]["standing"]["flap"] = ["waving", "jumping"]
            self.assertIn(word, " ".join(face_rig.rig_errors(rig)))
        rig = self.example()
        rig["poses"]["jumping"].update(flap=["standing", "waving"], flap_fps=60)
        self.assertIn("flap_fps", " ".join(face_rig.rig_errors(rig)))

    def test_flap_frames_are_not_poses_to_pick(self):
        rig = self.example()
        rig["poses"]["jumping"]["flap"] = ["waving", "standing"]
        with mock.patch.object(face_rig, "load_rig", return_value=rig), \
                mock.patch.object(studio, "pose_rig_path", return_value=Path("rig.json")):
            poses = studio.cast_poses({"hero": {"rig": {"pose_rig": "x"}}})
        self.assertNotIn("waving", poses["hero"])
        self.assertIn("jumping", poses["hero"])

    def test_cast_idle_default_and_flap_fps_checked(self):
        base = {"voice": "af_sky", "rig": {"file": "x.png"}, "cx": 1, "bottom": 2, "width": 3}
        for extra, ok in (({"idle_default": True, "flap_fps": 3}, True), ({"idle_default": "yes"}, False),
                          ({"flap_fps": 0}, False), ({"flap_fps": 60}, False)):
            with tempfile.TemporaryDirectory() as t:
                path = Path(t) / "studio.json"
                path.write_text(json.dumps({"cast": {"mimi": {**base, **extra}}}), encoding="utf-8")
                if ok:
                    self.assertTrue(studio.load_config(path)["cast"]["mimi"]["idle_default"])
                else:
                    with self.assertRaises(ValueError):
                        studio.load_config(path)

    def test_cli_flap_pose_must_be_in_poses(self):
        with mock.patch("sys.stderr") as err:
            self.assertEqual(face_rig.main(["build", "x", "--poses", "waving", "--flap", "flying=a,b"]), 1)
        self.assertIn("not in --poses", "".join(c.args[0] for c in err.write.call_args_list))


@unittest.skipUnless(HAVE_IMAGE, "numpy, Pillow and scipy are needed")
class MoodMouthAndPerchTests(unittest.TestCase):
    def cut_folder(self, t):
        cut = Path(t)
        for s in face_rig.SHAPES:
            draw_head(s).save(cut / f"head-{s}.png")
            # the sad set: the same head, each mouth one shape "along", so its patches differ
            draw_head("m" if s == "rest" else s).save(cut / f"head-sad-{s}.png")
        draw_head(eyes_open=False).save(cut / "head-blink.png")
        for name in ("stand", "sad"):
            pose = Image.new("RGBA", (420, 600), (0, 0, 0, 0))
            ImageDraw.Draw(pose).rectangle((120, 250, 300, 560), fill=(90, 120, 200, 255))
            pose.alpha_composite(draw_head("rest"), (60, 30))
            pose.save(cut / f"{name}.png")
        return cut

    def test_mood_pose_gets_its_own_mouths_and_perch_survives_a_rebuild(self):
        with tempfile.TemporaryDirectory() as t:
            cut = self.cut_folder(t)
            face_rig.build(cut, ["stand", "sad"], moods={"sad": ["sad"]})
            rig = json.loads((cut / "rig.json").read_text())
            self.assertEqual(rig["poses"]["sad"]["mouth"], "sad")
            self.assertNotIn("mouth", rig["poses"]["stand"])
            self.assertEqual(set(rig["mouths"]["sad"]["files"]), set(face_rig.SHAPES))
            for f in rig["mouths"]["sad"]["files"].values():
                self.assertTrue((cut / f).is_file(), f)
            Image.new("RGBA", (50, 10)).save(cut / "branch.png")
            rig["perch"] = {"file": "branch.png", "cx": 210, "cy": 560, "w": 400, "h": 80}
            (cut / "rig.json").write_text(json.dumps(rig))
            face_rig.build(cut, ["stand", "sad"], moods={"sad": ["sad"]})
            self.assertEqual(face_rig.load_rig(cut / "rig.json")["perch"]["file"], "branch.png")

            root = Path(t) / "repo"
            with mock.patch.object(studio, "ROOT", root), mock.patch.object(studio, "pose_rig_path", lambda rel: cut / "rig.json"):
                out = studio.stage_rig("owl", {"pose_rig": "x"})
            staged = [out["perch"]["file"], *out["mouths"]["sad"]["files"].values()]
            for f in staged:
                self.assertTrue(f.startswith("cast/owl/") and (root / "public" / f).is_file(), f)

    def test_a_hand_set_mouth_box_survives_a_rebuild(self):
        with tempfile.TemporaryDirectory() as t:
            cut = self.cut_folder(t)
            face_rig.build(cut, ["stand", "sad"], moods={"sad": ["sad"]})
            rig = json.loads((cut / "rig.json").read_text())
            by_hand = {"cx": 150, "cy": 180, "w": 90, "h": 50, "manual": True}
            rig["mouth"].update(by_hand)
            rig["mouths"]["sad"].update(by_hand)
            (cut / "rig.json").write_text(json.dumps(rig))
            face_rig.build(cut, ["stand", "sad"], moods={"sad": ["sad"]})
            after = json.loads((cut / "rig.json").read_text())
            for box in (after["mouth"], after["mouths"]["sad"]):
                self.assertEqual({k: box[k] for k in by_hand}, by_hand)
            with Image.open(cut / "mouth-sad-ah.png") as patch:
                self.assertEqual(patch.size, (90, 50))

    def test_the_blink_patch_never_paints_over_the_mouth(self):
        with tempfile.TemporaryDirectory() as t:
            cut = self.cut_folder(t)
            face_rig.build(cut, ["stand"])
            rig = json.loads((cut / "rig.json").read_text())
            eyes = rig["eyes"]
            # a mouth that reaches up between the eyes, as on a duckling seen from the side
            down = 35
            rig["mouth"].update(cx=eyes["cx"], cy=eyes["cy"] + down, w=60, h=60, manual=True)
            (cut / "rig.json").write_text(json.dumps(rig))
            face_rig.build(cut, ["stand"])
            with Image.open(cut / "eyes-closed.png") as patch:
                alpha = patch.getchannel("A")
                self.assertEqual(alpha.getpixel((patch.width // 2, patch.height // 2 + down)), 0)
                self.assertGreater(np.asarray(alpha).max(), 200)

    def test_a_pose_can_keep_its_eyes_open(self):
        with tempfile.TemporaryDirectory() as t:
            cut = self.cut_folder(t)
            face_rig.build(cut, ["stand", "sad"])
            rig = json.loads((cut / "rig.json").read_text())
            rig["poses"]["sad"]["blink"] = False
            (cut / "rig.json").write_text(json.dumps(rig))
            face_rig.build(cut, ["stand", "sad"])
            self.assertIs(face_rig.load_rig(cut / "rig.json")["poses"]["sad"]["blink"], False)
            rig["poses"]["sad"]["blink"] = "no"
            self.assertIn("blink", " ".join(face_rig.rig_errors(rig)))

    def test_unknown_mouth_set_and_bad_perch_reported(self):
        rig = json.loads((ROOT / "characters/pip/cut/rig.json").read_text(encoding="utf-8"))
        rig["poses"]["sad"]["mouth"] = "gloomy"
        rig["perch"] = {"file": "branch.png", "cx": 1, "cy": 1, "w": 0, "h": 1}
        errors = " ".join(face_rig.rig_errors(rig))
        self.assertIn("gloomy", errors)
        self.assertIn("perch", errors)


class RigValidationTests(unittest.TestCase):
    def example(self):
        return json.loads((ROOT / "config/rigs/example-pose-rig.json").read_text(encoding="utf-8"))

    def test_example_is_valid(self):
        self.assertEqual(face_rig.rig_errors(self.example()), [])

    def test_faces_is_left_or_right(self):
        rig = self.example()
        rig["poses"]["standing"]["faces"] = "left"
        rig["poses"]["waving"]["faces"] = "right"
        self.assertEqual(face_rig.rig_errors(rig), [])
        rig["poses"]["waving"]["faces"] = "front"
        self.assertIn("pose waving: faces", " ".join(face_rig.rig_errors(rig)))

    def test_parts_checked(self):
        part = {"file": "arm.png", "at": [4, 5], "pivot": [10, 2], "swing": [0, 20], "when": "speaking"}
        rig = self.example()
        rig["poses"]["waving"]["parts"] = [part]
        self.assertEqual(face_rig.rig_errors(rig), [])
        for change, word in (({"swing": [0, 60]}, "swing"), ({"swing": [20, 0]}, "swing"),
                             ({"when": "always"}, "when"), ({"at": [1]}, "at must be")):
            rig["poses"]["waving"]["parts"] = [{**part, **change}]
            self.assertIn(word, " ".join(face_rig.rig_errors(rig)))
        with tempfile.TemporaryDirectory() as t:
            png = b"\x89PNG\r\n\x1a\n" + bytes(8) + (30).to_bytes(4, "big") + (40).to_bytes(4, "big")
            rig["poses"]["waving"]["parts"] = [{**part, "pivot": [31, 2]}]
            self.assertIn("part: arm.png is missing", " ".join(face_rig.rig_errors(rig, t)))
            Path(t, "arm.png").write_bytes(png)
            self.assertIn("inside the part", " ".join(face_rig.rig_errors(rig, t)))
            pose = {"span": [10, 90], "parts": [dict(part)]}
            face_rig.add_parts(pose, Path(t))
        self.assertEqual((pose["parts"][0]["w"], pose["parts"][0]["h"], pose["span"]), (30, 40, [4, 90]))
        bare = {"span": [10, 90]}
        face_rig.add_parts(bare, Path("."))
        self.assertEqual(bare, {"span": [10, 90]})

    def test_holds_names_a_library_prop(self):
        rig = self.example()
        rig["poses"]["waving"]["holds"] = "red ball"
        self.assertEqual(face_rig.rig_errors(rig), [])
        rig["poses"]["waving"]["holds"] = "piano"
        self.assertIn("pose waving: holds", " ".join(face_rig.rig_errors(rig)))

    def test_problems_listed(self):
        rig = self.example()
        rig["default_pose"] = "flying"
        rig["mouth"]["files"].pop("oo")
        rig["poses"]["waving"]["face"] = [1, 2]
        rig["poses"]["jumping"]["file"] = "../secret.png"
        rig["poses"]["standing"]["rot"] = 90
        errors = " ".join(face_rig.rig_errors(rig))
        for word in ("default_pose", "mouth.files", "pose waving", "pose jumping", "rot"):
            self.assertIn(word, errors)

    def test_missing_file_reported(self):
        with tempfile.TemporaryDirectory() as t:
            errors = face_rig.rig_errors(self.example(), t)
        self.assertTrue(any("missing" in e for e in errors))

    def test_patch_place_scale_rotation_offset(self):
        pose = {"face": [100, 200, 2.0], "rot": 90, "mouth_offset": [5, 0]}
        x, y, w, h, rot = face_rig.patch_place(pose, {"cx": 60, "cy": 50, "w": 10, "h": 4}, [50, 50], "mouth")
        # (10, 0) * 2 rotated 90 degrees clockwise on screen is (0, 20)
        self.assertAlmostEqual(x, 105)
        self.assertAlmostEqual(y, 220)
        self.assertEqual((w, h, rot), (20.0, 8.0, 90))


class VisemeTests(unittest.TestCase):
    def test_silence_is_rest(self):
        self.assertEqual(face_rig.visemes("Hello", [0.0] * 6), ["rest"] * 6)

    def test_length_and_shapes(self):
        env = [0, 0.8, 0.8, 0.8, 0.3, 0.3, 0, 0.7, 0.7, 0.7, 0]
        vis = face_rig.visemes("Moo, bee!", env)
        self.assertEqual(len(vis), len(env))
        self.assertEqual(vis[0], "rest")
        self.assertTrue(set(vis) <= set(face_rig.SHAPES))
        self.assertIn("oo", vis)
        self.assertIn("ee", vis)

    def test_no_single_frame_flicker(self):
        env = [0.9 if i % 2 else 0.0 for i in range(40)]
        vis = face_rig.visemes("aeiou" * 5, env)
        runs, i = [], 0
        while i < len(vis):
            j = i
            while j < len(vis) and vis[j] == vis[i]:
                j += 1
            if vis[i] != "rest" and j < len(vis):  # the last run may be cut by the end of the line
                runs.append(j - i)
            i = j
        self.assertTrue(len(runs) > 3 and min(runs) >= 2, vis)


LINES = [["hook", "hero", "Look, seeds!", "Look, *seeds*!", 0.5, "waving"],
         ["end", "hero", "Three seeds!", "Three *seeds*!", 0]]


class StudioPoseTests(unittest.TestCase):
    def setUp(self):
        self.data = {"title": "Seeds", "description": "Count seeds.", "lines": json.loads(json.dumps(LINES))}
        self.poses = {"hero": ["standing", "waving"]}

    def test_pose_item_accepted(self):
        self.assertEqual(studio.episode_errors(self.data, {"hero": {}}, poses=self.poses), [])

    def test_unknown_pose_and_poseless_speaker(self):
        self.data["lines"][0][5] = "flying"
        self.assertIn("not one of", " ".join(studio.episode_errors(self.data, {"hero": {}}, poses=self.poses)))
        self.assertIn("has no poses", " ".join(studio.episode_errors(self.data, {"hero": {}})))

    def test_pose_rig_path_must_stay_in_art_folders(self):
        self.assertTrue(str(studio.pose_rig_path("assets/characters/x/cut/rig.json")).endswith("rig.json"))
        self.assertTrue(str(studio.pose_rig_path("characters/pip/cut/rig.json")).endswith("rig.json"))
        for bad in ("../rig.json", "config/rigs/rig.json", "assets/x/other.json", 5):
            with self.assertRaises(ValueError):
                studio.pose_rig_path(bad)

    def test_timeline_gets_pose_and_mouths(self):
        tl = {"lines": [{"id": "hook", "speaker": "hero", "text": "Look, seeds!", "env": [0, 0.8, 0.8, 0]},
                        {"id": "end", "speaker": "hero", "text": "Three seeds!", "env": [0, 0.5]},
                        {"id": "x", "speaker": "other", "text": "Hi", "env": [0.5]}]}
        out = studio.add_poses_and_mouths(tl, LINES, self.poses)
        self.assertEqual(out["lines"][0]["pose"], "waving")
        self.assertNotIn("pose", out["lines"][1])
        self.assertEqual(len(out["lines"][0]["vis"]), 4)
        self.assertNotIn("vis", out["lines"][2])

    def test_prompt_mentions_poses(self):
        prompt = studio.plan_prompt({"cast": {"hero": {}}}, studio.load_profile({}), self.poses)
        self.assertIn("standing, waving", prompt)

    def test_recast_and_stage(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            rig_dir = root / "assets/characters/hero/cut"
            rig_dir.mkdir(parents=True)
            rig = json.loads((ROOT / "config/rigs/example-pose-rig.json").read_text(encoding="utf-8"))
            for f in [p["file"] for p in rig["poses"].values()] + list(rig["mouth"]["files"].values()) + ["eyes-closed.png"]:
                (rig_dir / f).write_bytes(b"png")
            (rig_dir / "rig.json").write_text(json.dumps(rig), encoding="utf-8")
            episodes = root / "src/private/episodes"
            (episodes / "studio-old").mkdir(parents=True)
            (episodes / "studio-old" / "script.json").write_text(json.dumps(
                {"lines": [["a", "blob", "Hi!", "Hi!", 0.2], ["b", "bean", "Yo!", "Yo!", 0]]}), encoding="utf-8")
            (episodes / "studio-old" / "metadata.json").write_text('{"title": "T", "description": ""}', encoding="utf-8")
            cfg = {"cast": {"hero": {"rig": {"pose_rig": "assets/characters/hero/cut/rig.json"}}}}
            with mock.patch.object(studio, "ROOT", root), mock.patch.object(studio, "EPISODES", episodes):
                with mock.patch("sys.stdout"):
                    self.assertEqual(studio.recast(cfg, "old", "new", "hero", cycle_poses=True), 0)
                lines = json.loads((episodes / "studio-new" / "script.json").read_text(encoding="utf-8"))["lines"]
                staged = studio.stage_rig("hero", cfg["cast"]["hero"]["rig"])
            self.assertEqual([l[1] for l in lines], ["hero", "hero"])
            self.assertEqual([l[5] for l in lines], ["standing", "waving"])
            self.assertEqual(staged["kind"], "poses")
            self.assertEqual(staged["poses"]["standing"]["file"], "cast/hero/standing.png")
            self.assertTrue((root / "public/cast/hero/mouth-ah.png").is_file())

    def test_config_flag_and_bom(self):
        with tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False) as f:
            f.write(b"\xef\xbb\xbf" + json.dumps({"cast": {"hero": {
                "voice": "af_sky", "rig": {"file": "x.png"}, "cx": 1, "bottom": 2, "width": 3}}}).encode())
        try:
            self.assertIn("hero", studio.load_config(f.name)["cast"])
        finally:
            Path(f.name).unlink()


if __name__ == "__main__":
    unittest.main()
