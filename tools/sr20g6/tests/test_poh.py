"""Check POH transcription independently of the plugin and aircraft package."""

import csv
from itertools import product
from pathlib import Path
import unittest

POH = Path(__file__).resolve().parents[1] / "poh"


def scalar(field):
    try:
        return float(field)
    except ValueError:
        return field


class ReferenceTables(unittest.TestCase):
    def table(self, name, key_length, expected_count):
        with (POH / (name + ".csv")).open(encoding="ascii", newline="") as source:
            rows = csv.reader(source)
            columns = next(rows)
            table = {}
            for fields in rows:
                self.assertEqual(len(fields), len(columns))
                values = tuple(map(scalar, fields))
                key = values[:key_length]
                self.assertNotIn(key, table)
                table[key] = values[key_length:]
        self.assertEqual(len(table), expected_count)
        return table

    def test_cruise(self):
        data = self.table("cruise", 4, 144)
        # Each altitude has a single max-RPM point and its own MAP range.
        for level, (max_map, count) in enumerate(
            [(27.1, 8), (25.2, 8), (23.4, 7), (21.6, 6), (20, 5), (18.5, 4), (17.1, 3)],
            start=1,
        ):
            pa = 2000 * level
            for dt in (-30, 0, 30):
                previous = data[pa, dt, 2700, max_map]
                for i in range(count):
                    current = data[pa, dt, 2500, round(max_map - 1.1 * i, 1)]
                    self.assertTrue(all(0 < a < b for a, b in zip(current, previous)))
                    previous = current
        self.assertEqual(data[2000, -30, 2700, 27.1], (94, 151, 16.5))
        self.assertEqual(data[8000, 0, 2500, 20.5], (61, 142, 10.1))
        self.assertEqual(data[14000, 30, 2500, 14.9], (41, 121, 6.3))
        profile = self.table("profile", 2, 15)
        self.assertEqual(profile[8000, 65], (145, 10.2))
        self.assertNotIn((8000, 75), profile)

    def test_climb(self):
        data = self.table("climb", 4, 240)
        timeline = self.table("climb_isa", 1, 15)
        for flaps in (0, 50, 100):
            for pa in range(0, 14001 if flaps == 0 else 10001, 2000):
                for temp in (-20, 0, 20, 40, 50, "ISA"):
                    kias, fpm = data[3150, flaps, pa, temp]
                    other_kias, light_fpm = data[2600, flaps, pa, temp]
                    self.assertEqual(kias, other_kias)
                    self.assertLess(fpm, light_fpm)
                if flaps == 0:
                    self.assertEqual(data[3150, flaps, pa, "ISA"], timeline[pa,][1:3])
        self.assertEqual(data[3150, 0, 0, "ISA"], (97, 864))
        self.assertEqual(data[3150, 0, 14000, 50], (91, -148))
        self.assertEqual(data[3150, 50, 0, "ISA"], (88, 781))
        self.assertEqual(data[3150, 100, 10000, 40], (78, -72))
        self.assertEqual(timeline[8000,], (-1, 94, 408, 13.8, 4.1, 23))
        fuel = self.table("max_power", 1, 5)
        self.assertEqual([fuel[i,][0] for i in range(0, 16001, 4000)], [20, 18, 16, 15, 13])

    def test_stall_and_calibration(self):
        stall = self.table("stall", 4, 30)
        for cg, flap in product(("fwd", "aft"), (0, 50, 100)):
            pairs = [stall[3150, cg, flap, bank] for bank in range(0, 61, 15)]
            for speeds in zip(*pairs):
                self.assertEqual(list(speeds), sorted(set(speeds)))
        self.assertEqual(stall[3150, "fwd", 100, 0], (62, 60))
        self.assertEqual(stall[3150, "aft", 100, 0], (60, 57))
        calibration = self.table("airspeed", 2, 31)
        self.assertEqual(calibration[50, 90], (91,))
        self.assertNotIn((100, 120), calibration)
        alternate = self.table("airspeed_alternate", 2, 34)
        self.assertEqual(alternate[0, 210], (198,))
        self.assertEqual(alternate[50, 160], (155,))
        self.assertEqual(alternate[100, 120], (110,))
        self.assertNotIn((100, 130), alternate)

    def test_runway(self):
        ground = self.table("ground", 5, 385)
        for phase, weight, flap, speed in [
            ("takeoff", 3150, 50, 81), ("takeoff", 2600, 50, 75),
            ("landing", 3150, 100, 78), ("landing", 3150, 50, 82), ("landing", 3150, 0, 87),
        ]:
            for pa in range(0, 10001, 1000):
                for temp in (0, 10, 20, 30, 40, 50, "ISA"):
                    kias, roll, total = ground[phase, weight, flap, pa, temp]
                    self.assertEqual(kias, speed)
                    self.assertTrue(0 < roll < total)
        self.assertEqual(ground["takeoff", 3150, 50, 0, "ISA"], (81, 1685, 2530))
        self.assertEqual(ground["landing", 3150, 100, 0, "ISA"], (78, 853, 2636))


if __name__ == "__main__":
    unittest.main()
