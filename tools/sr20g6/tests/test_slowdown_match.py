"""Matching keeps the outcome independent from the filters."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import slowdown_match as m


class Matching(unittest.TestCase):
    files = [[(10, 5, -1), (11, 6, 1), (11.5, 5, -10)], [(9, 4, -2)], [(10, 3.9, -8)]]

    def test_filter_before_aggregating(self):
        r = m.matches((10, 5, -5), self.files, earlier=True)
        self.assertEqual((r["events"], r["files"], r["lower"], r["close"]), (3, 2, 2, 0))
        self.assertEqual(r["gap"]["median"], -4.)
        self.assertEqual(m.matches((10, 5, -5), self.files, earlier=False)["files"], 3)

    def test_hold_back_the_later_pitch_change(self):
        a, b = [m.matches((10, 5, v), self.files, earlier=True) for v in (-1, 99)]
        self.assertEqual((a["files"], a["events"]), (b["files"], b["events"]))
        self.assertEqual((a["close"], b["close"]), (2, 0))
        self.assertAlmostEqual(b["gap"]["median"]-a["gap"]["median"], 100.)

    def test_missing_offsets(self):
        r = m.compare([(10., 5., -5.), (14., 4., 1.)], {"1": self.files})
        z = r["devices"]["1"]["duration_and_early"]
        self.assertEqual(z["nonempty"], 1)
        self.assertEqual(z["files"], [0, 1., 2])
        self.assertEqual(z["gap"], [-4., -4., -4.])
        x = m.compare([(14., 5., 1.)], {"1": self.files})
        self.assertIsNone(x["devices"]["1"]["duration"]["gap"])

    def test_no_bad_data(self):
        for invalid in ([], [[]], [[(0., 4., -1.)]], [[(10., 4., float("nan"))]]):
            with self.assertRaises(ValueError):
                m.matches((10, 5, -5), invalid, earlier=True)
        for sim in ([], [(10, 5, 1)]*26):
            with self.assertRaises(ValueError):
                m.compare(sim, {"1": self.files})

    def test_baseline_must_match(self):
        data = dict(zip(m.KEYS, (10, 5, 1)))
        base = dict(counts={}, devices={"1": dict(counts={"slowdown_windows": 1},
                    phases={"slowdown": {k: {"n": 1, "median": v} for k, v in data.items()}})})
        with patch.object(m.gifd, "recordings", return_value=[(1, [])]), \
                patch.object(m.slow, "windows", return_value=[("slowdown", data)]):
            self.assertEqual(m.recordings([], base), {"1": [[(10, 5, 1)]]})
            data[m.EARLY] = 4.
            with self.assertRaises(ValueError):
                m.recordings([], base)


if __name__ == "__main__":
    unittest.main()
