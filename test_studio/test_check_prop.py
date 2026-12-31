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


def at(size, x=100, fill=0.72):
    return [(size, x, 100, fill)]


class ProblemTests(unittest.TestCase):
    def test_one_copy_of_one_size_passes(self):
        self.assertEqual(check_prop.problems([at(150), at(154), at(148)]), {})

    def test_held_copy_more_than_a_tenth_smaller_fails(self):
        self.assertEqual(list(check_prop.problems([at(150)] * 3 + [at(58)]).values()), [[3]])

    def test_a_covered_prop_is_called_hidden_not_a_wrong_size(self):
        found = check_prop.problems([at(150)] * 3 + [at(128, fill=0.51)] + [at(58, fill=0.65)])
        self.assertEqual({k.split()[0]: v for k, v in found.items()}, {"jump": [3], "size": [4]})

    def test_missing_and_doubled_copies_fail(self):
        self.assertEqual(list(check_prop.problems([at(150), [], at(150) * 2]).values()), [[1], [2]])

    def test_a_frame_the_story_leaves_empty_is_not_a_missing_copy(self):
        self.assertEqual(check_prop.problems([at(150), []], [1, 0]), {})

    def test_a_prop_still_coming_in_is_not_measured(self):
        self.assertEqual(check_prop.problems([[], at(150, 900), at(150, 100)], [None, None, 1]), {})

    def test_a_jump_fails_and_a_glide_passes(self):
        self.assertEqual(check_prop.problems([at(150, 100), at(150, 140), at(150, 180)]), {})
        self.assertEqual(check_prop.problems([at(150, 100), at(150, 300)]), {"jumped": [1]})


@unittest.skipIf(np is None, "needs numpy and scipy")
class CopiesTests(unittest.TestCase):
    def test_finds_each_patch_of_the_colour_and_skips_others(self):
        frame = np.full((400, 300, 3), (230, 215, 170), np.uint8)
        frame[50:90, 20:60] = RED
        frame[200:240, 100:140] = RED
        frame[300:360, 200:260] = (232, 120, 40)  # orange, such as caption text
        self.assertEqual(check_prop.copies(frame, RED), [(40, 40, 70, 1.0), (40, 120, 220, 1.0)])


if __name__ == "__main__":
    unittest.main()
