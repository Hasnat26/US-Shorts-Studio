from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from PIL import Image, ImageDraw
    import sheet_cut
    HAVE_IMAGE = True
except ImportError:
    HAVE_IMAGE = False


@unittest.skipUnless(HAVE_IMAGE, "numpy, Pillow and scipy are needed")
class DefringeTests(unittest.TestCase):
    def test_paper_fringe_goes_and_inked_art_stays(self):
        img = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((17, 17, 83, 83), fill=(250, 244, 231, 255))  # paper left outside the outline
        d.ellipse((20, 20, 80, 80), fill=(250, 244, 231, 255), outline=(110, 70, 50, 255), width=4)
        out = sheet_cut.defringe(img)
        self.assertEqual(out.getpixel((18, 50))[3], 0)  # fringe gone
        self.assertGreater(out.getpixel((22, 50))[3], 200)  # ink outline kept
        self.assertEqual(out.getpixel((50, 50)), (250, 244, 231, 255))  # pale fill inside kept


if __name__ == "__main__":
    unittest.main()
