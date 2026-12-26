import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests._stubs import install; install()
from booklover.ui.carousel_view import (WINDOW_SIZE, front_index,
                                        snapped_angle, window_indices)

class TestCarouselMath(unittest.TestCase):
    def test_front_at_zero(self):
        self.assertEqual(front_index(0, 9), 0)
    def test_front_after_one_step(self):
        self.assertEqual(front_index(-40, 9), 1)
        self.assertEqual(front_index(40, 9), 8)
    def test_full_turn_wraps(self):
        self.assertEqual(front_index(-360, 9), 0)
        self.assertEqual(front_index(-400, 9), 1)
    def test_snap(self):
        self.assertEqual(snapped_angle(47, 9), 40)
        self.assertEqual(snapped_angle(63, 9), 80)
        self.assertEqual(snapped_angle(10, 0), 10)

if __name__ == "__main__":
    unittest.main()


class TestWindowIndices(unittest.TestCase):
    def test_60k_center(self):
        w = window_indices(30000, 60000)
        self.assertEqual(len(w), WINDOW_SIZE)
        self.assertEqual(w[WINDOW_SIZE // 2], 30000)
        self.assertEqual(w[0], 29970)
        self.assertEqual(w[-1], 30029)
        self.assertEqual(len(set(w)), WINDOW_SIZE)

    def test_60k_wrap_at_start(self):
        w = window_indices(0, 60000)
        self.assertEqual(len(w), WINDOW_SIZE)
        self.assertEqual(w[WINDOW_SIZE // 2], 0)
        self.assertEqual(w[0], 59970)
        self.assertEqual(w[-1], 29)
        self.assertEqual(len(set(w)), WINDOW_SIZE)

    def test_60k_wrap_at_end(self):
        w = window_indices(59999, 60000)
        self.assertEqual(len(w), WINDOW_SIZE)
        self.assertEqual(w[WINDOW_SIZE // 2], 59999)
        self.assertEqual(w[0], 59969)
        self.assertEqual(w[-1], 28)
        self.assertEqual(len(set(w)), WINDOW_SIZE)

    def test_window_length_constant_at_scale(self):
        for center in (0, 1, 12345, 30000, 59998, 59999):
            self.assertEqual(len(window_indices(center, 60000)), WINDOW_SIZE)

    def test_small_lists_no_duplicates(self):
        for n in (1, 2, 3, 9, 59):
            for center in range(n):
                w = window_indices(center, n)
                self.assertEqual(len(w), n)
                self.assertEqual(sorted(w), list(range(n)))

    def test_empty(self):
        self.assertEqual(window_indices(0, 0), [])
        self.assertEqual(window_indices(5, 0), [])
