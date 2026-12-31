"""The render check for one story object: one copy per frame, same size held or set down."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_prop  # noqa: E402

try:
    import numpy as np
    from scipy import ndimage  # noqa: F401
except ImportError:
    np = None

RED = (220, 40, 30)


class ProblemTests(unittest.TestCase):
    def test_one_copy_of_one_size_passes(self):
        self.assertEqual(check_prop.problems([[150], [154], [148]]), {})

    def test_held_copy_more_than_a_tenth_smaller_fails(self):
        self.assertEqual(list(check_prop.problems([[150]] * 3 + [[58]]).values()), [[3]])

    def test_missing_and_doubled_copies_fail(self):
        self.assertEqual(list(check_prop.problems([[150], [], [150, 150]]).values()), [[1], [2]])


@unittest.skipIf(np is None, "needs numpy and scipy")
class CopiesTests(unittest.TestCase):
    def test_finds_each_patch_of_the_colour_and_skips_others(self):
        frame = np.full((400, 300, 3), (230, 215, 170), np.uint8)
        frame[50:90, 20:60] = RED
        frame[200:240, 100:140] = RED
        frame[300:360, 200:260] = (232, 120, 40)  # orange, such as caption text
        self.assertEqual(check_prop.copies(frame, RED), [40, 40])


if __name__ == "__main__":
    unittest.main()
