"""Synthetic observations of the post-sweep hold on the ENGINE page."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lean_check import INDICATED, NATIVE, WEIGHT, confirmed_window, marks, partial_window, temperatures


def example():
    row = dict(time=0., assist=1, gph=11., mixture=.56, egt_f=[1400, 1420, 1410, 1415])
    return [row]+[dict(row, time=i*.25, gph=10.5, mixture=.51, egt_f=[1395, 1390, 1400, 1405])
                  for i in range(1, 11)]


class Hold(unittest.TestCase):
    def test_use_only_indicated_values_for_marks(self):
        values = {**dict.fromkeys(INDICATED, 1400.), NATIVE: [700., 701., 702., 703., 0., 0.]}
        sample = temperatures(values)
        self.assertAlmostEqual(sample["native_f"][0], 1292.)
        self.assertEqual(sample["egt_f"], [1400.]*4)
        self.assertNotIn("weight", sample)
        self.assertEqual(temperatures({**values, WEIGHT: .8})["weight"], .8)
        for field, bad in ((WEIGHT, 1.1), (NATIVE, [700.]*3),
                           (INDICATED[3], float("nan")), (INDICATED[1], 1900.)):
            with self.assertRaises(RuntimeError):
                temperatures({**values, field: bad})

    def test_native_drop_alone_cannot_confirm(self):
        rows = example()
        for r in rows:
            r["native_f"] = r["egt_f"]
            r["egt_f"] = [1420.]*4
        self.assertIsNone(confirmed_window(rows))

    def test_partial_sweep_requires_its_own_temperatures(self):
        rows = example()
        rows[0]["detector"] = [0, 0, 0]
        for r in rows[1:]:
            r["egt_f"] = [1399., 1390., 1400., 1405.]
            r["detector"] = [3, 2, 0]
        self.assertIsNone(confirmed_window(rows))
        self.assertIsNone(partial_window(rows[:-1]))
        v = partial_window(rows)
        self.assertEqual(v["unconfirmed"], 1)
        self.assertEqual(v["seconds"], 2.25)
        marks(rows, v)
        for values in ([3, 1, 0], [3, 2, 1], [4, 2, 1], [2, 2, 0], [3, 5, 0]):
            with self.assertRaises(RuntimeError):
                marks([*rows[:-1], dict(rows[-1], detector=values)], v)
        # Last appearing briefly before the end must also fail.
        with self.assertRaises(RuntimeError):
            marks([rows[0], dict(rows[1], detector=[4, 2, 4]), *rows[2:]], v)
        for variant in ([1390., 1390., 1400., 1405.], [1399., 1419., 1400., 1405.],
                        [1390., 1419., 1400., 1405.]):
            test = list(rows)
            test[6] = dict(test[6], egt_f=variant)
            self.assertIsNone(partial_window(test))
        self.assertIsNone(partial_window(example()))

    def test_full_result_checks_the_whole_detector_history(self):
        rows = example()
        v = confirmed_window(rows)
        for r in rows:
            r["detector"] = [0, 0, 0]
        for good in ([4, 2, 1], [4, 0, 0], [4, 0, 3], [4, 2, 0]):
            marks([*rows[:-1], dict(rows[-1], detector=good)], v)
        for bad in ([3, 1, 0], [4, 1, 1], [4, -1, 4], [4, 4, 5], [0, 1, 0]):
            with self.assertRaises(RuntimeError):
                marks([*rows[:-1], dict(rows[-1], detector=bad)], v)

    def test_simultaneous_peaks_are_allowed(self):
        rows = example()
        self.assertIsNone(confirmed_window(rows[:-1]))
        # An upstream sample is not proof of labels, order or a unique first.
        self.assertEqual(confirmed_window(rows),
                         dict(seconds=2.25, peaks_f=rows[0]["egt_f"], delta_f=[-5, -30, -10, -10]))

    def test_interruptions_reset_the_window(self):
        for change in (dict(mixture=.52), dict(gph=10.97), dict(egt_f=[1396, 1390, 1400, 1405])):
            rows = example()
            rows[5].update(change)
            self.assertIsNone(confirmed_window(rows))
            rows.extend([dict(rows[-1], time=2.5+i*.25) for i in range(1, 6)])
            self.assertEqual(confirmed_window(rows)["seconds"], 2.25)

    def test_unreliable_inputs(self):
        for change in (dict(assist=0), dict(egt_f=[1390]*3), dict(mixture=float("nan")),
                       dict(gph=7.5), dict(time=0), dict(time=10)):
            rows = example()
            rows[1].update(change)
            with self.assertRaises(RuntimeError):
                confirmed_window(rows)
