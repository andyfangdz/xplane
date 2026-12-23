import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reversal_stages as stages


def trace():
    return [dict(flaps=f, alt_ft=h, time=i*.1, kias=81, fpm=-230) for i, (f, h) in enumerate(zip(
        [1., 1., .99, .65, .5, .5, .5, .49, .26, .0, .0, .0],
        [92, 90, 87, 84, 85, 88, 90, 94, 96, 97, 96, 98], strict=True))]


class FlapStages(unittest.TestCase):
    def test_drop_during_first_travel_is_distinct_from_loss_after_cleanup(self):
        rows = trace()
        result = stages.windows(rows[0], rows[1:])
        self.assertEqual([result[k]["dip_ft"] for k in
                          ("full_to_half", "at_half", "half_to_clean", "clean")], [3, 0, 0, 1])
        self.assertEqual(result["full_to_half"]["gain_ft"], -2)
        self.assertEqual(result["clean"]["gain_ft"], 1)

    def test_bad_clock_configuration_or_aircraft_state(self):
        for i, k, value in ((2, "time", .32), (4, "flaps", .43), (5, "alt_ft", math.nan),
                            (8, "flaps", .002), (11, "flaps", .3)):
            rows = trace()
            rows[i][k] = value
            if i == 8:
                rows[7]["flaps"] = 0
            with self.subTest(i=i), self.assertRaises(ValueError):
                stages.windows(rows[0], rows[1:])


if __name__ == "__main__":
    unittest.main()
