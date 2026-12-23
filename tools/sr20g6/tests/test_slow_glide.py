"""Check the slow trim sensitivity evidence separately from the default polar."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_glide_polar import card
import slow_glide as slow


def flight(speed=80.):
    j = card(2600, speed)
    j.update(entry_pitch_axis=0., pitch_trim=.32)
    for row in j["trace"]:
        row["trim"] = .32
    return j


class LowSpeed(unittest.TestCase):
    def test_preserve_pitch_limit_and_ratio(self):
        for speed in slow.SPEEDS:
            j = flight(speed)
            j["trace"][-6]["pitch_in"] = .35
            s = slow.score(j)
            self.assertEqual(s["at_limit"], 1)
            self.assertAlmostEqual(s["geometric"], 9.)
            self.assertEqual(s["target"], speed)

    def test_reject_wrong_configuration_and_unsteady_data(self):
        for key, value in (("trim", .16), ("pitch_in", .36), ("bank", 6.), ("fuel_kg_s", .001)):
            j = flight()
            j["trace"][-10][key] = value
            with self.assertRaises(ValueError):
                slow.score(j)
        with self.assertRaises(ValueError):
            slow.score(flight(85.))


if __name__ == "__main__":
    unittest.main()
