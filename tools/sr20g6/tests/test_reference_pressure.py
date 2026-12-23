"""Synthetic files for the stopped-engine pressure check."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_pressure as ref


def rows(earlier=6, delay=4, off=12):
    result = []
    for i in range(earlier+delay+off):
        low = i < earlier
        running = i < earlier+delay
        result.append(dict(t=i, new_run=i == 0, pa_ft=0., gs_kt=0., kias=0.,
                           rpm=730 if low else 330 if running else 0,
                           oil_f=175, oil_psi=52 if running else 0,
                           map_inhg=14 if running else 30))
    return result


class StoppedPressure(unittest.TestCase):
    def test_offset_comes_from_same_altitude_channel(self):
        self.assertAlmostEqual(ref.pressure(0.), 29.92126)
        self.assertAlmostEqual(ref.pressure(145442.2*(1-(29/29.92126)**.190263)), 29)
        sample = rows()
        for row in sample[-12:-6]:
            row["map_inhg"] = 21
        v = dict(ref.windows(sample, {}))
        self.assertAlmostEqual(v["stopped"]["offset_inhg"], .07874)
        self.assertEqual(v["before_stop"]["low_rpm"], 730)
        self.assertAlmostEqual(v["before_stop"]["relative_inhg"], -16)

    def test_old_or_moving_low_excluded(self):
        for field, value in (("new_run", True), ("rpm", 2200), ("gs_kt", 5), ("kias", 60)):
            sample = rows()
            sample[6][field] = value
            self.assertEqual(list(dict(ref.windows(sample, {}))), ["stopped"])
        for sample in (rows(earlier=5), rows(delay=60), rows(earlier=0)):
            self.assertEqual(list(dict(ref.windows(sample, {}))), ["stopped"])
        self.assertIn("before_stop", dict(ref.windows(rows(delay=59), {})))

    def test_stopped_reading_requires_twelve_seconds(self):
        self.assertFalse(list(ref.windows(rows(off=11), {})))
        for field, value in (("new_run", True), ("rpm", 2), ("gs_kt", 4), ("oil_psi", 35),
                             ("pa_ft", 4000), ("map_inhg", 0)):
            with self.subTest(key=field):
                sample = rows()
                sample[-7][field] = value
                self.assertFalse(list(ref.windows(sample, {})))

    def test_one_observation_per_stop(self):
        self.assertEqual(len(list(ref.windows(rows(off=120), {}))), 2)
        self.assertEqual(len(list(ref.windows(rows()+rows(), {}))), 4)


if __name__ == "__main__":
    unittest.main()
