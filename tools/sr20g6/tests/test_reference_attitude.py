"""Synthetic comparisons for the two vertical-speed channels."""
from collections import Counter
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_attitude as a
import reference_garmin as g
import reference_runway as rw


def flight(offset=0):
    low = dict(kias=48, gs_kt=40, pitch=offset, bank=0., pa_ft=300, oat_c=22, new_run=False)
    final = dict(low, ktas=80, kias=78, gs_kt=76, pitch=-4+offset, fpm=-420., fpm_g=-435.,
                 normal=.04, wind_kt=3., left_gal=21, right_gal=22, map_inhg=13,
                 rpm=2150, gph=5.)
    fast = dict(final, pitch=offset+.2, kias=130, ktas=138, gs_kt=136, fpm=0.,
                fpm_g=5., pa_ft=4000, map_inhg=22.4, rpm=2500)
    rows = [fast]*15+[dict(final, kias=88)]*30+[final]*5+[dict(final, kias=75)]*10
    return [r.copy() for r in rows+[low]+[dict(low, gs_kt=12)]*60]


class Attitude(unittest.TestCase):
    def test_velocity_sign_and_units(self):
        fpm = -math.sin(math.radians(3))*80*1852/(.3048*60)
        self.assertAlmostEqual(a.relative(-4, 80, fpm), -1)
        self.assertAlmostEqual(a.relative(4, 80, -fpm), 1)
        for bad in ((0, 0, 1), (0, 50, 1e4), (math.nan, 80, 0)):
            with self.assertRaises(ValueError):
                a.relative(*bad)

    def test_same_arrival_both_channels(self):
        rows = flight()
        phases = dict(a.windows(rows, Counter()))
        self.assertEqual(set(phases), {"approach", "quiet", "quiet_wind", "paired", "paired_quiet"})
        result = phases["approach"]
        self.assertEqual(result["readings"], 5)
        self.assertEqual(result["indicated_gal"], 43)
        self.assertEqual(result["pitch"], g.approach(rows[15:54])["pitch"])
        self.assertGreater(result["shift_deg"], 0)
        self.assertAlmostEqual(result["shift_deg"], result["second_deg"]-result["indicated_deg"])
        self.assertAlmostEqual(phases["paired"]["delta_indicated_deg"], result["indicated_deg"]-.2)
        other = dict(a.windows(flight(3.5), Counter()))
        for source in ("indicated", "second"):
            key = "delta_"+source+"_deg"
            self.assertAlmostEqual(phases["paired"][key], other["paired"][key])

    def test_secondary_filter_does_not_reselect(self):
        rows = flight()
        for field, bad, expected in (("wind_kt", 9, {"approach", "paired", "quiet", "paired_quiet"}),
                                     ("normal", -.09, {"approach", "paired"}),
                                     ("fpm_g", -501, {"approach", "paired"}),
                                     ("fpm_g", math.nan, set()), ("ktas", 0, set())):
            modified = rows[:45]+[{**rows[45], field: bad}]+rows[46:]
            self.assertEqual(set(dict(a.windows(modified, Counter()))), expected)
        for index, row in enumerate(rows[45:50]):
            row["kias"] = 76+index
        result = dict(a.windows(rows, Counter()))
        self.assertNotIn("quiet", result)
        self.assertEqual(result["approach"]["speed_trend_kt_s"], 1.)

    def test_gap_or_slow_segment_prevents_airborne_pair(self):
        for change in ({"new_run": True}, {"kias": 48}, {"kias": math.nan}):
            rows = flight()
            rows[9].update(change)
            result = dict(a.windows(rows, Counter()))
            self.assertIn("approach", result)
            self.assertNotIn("paired", result)
        rows = flight()
        rows[46]["new_run"] = True
        self.assertFalse(dict(a.windows(rows, Counter())))

    def test_previous_requires_ten_recent_consecutive_rows(self):
        rows = flight()
        earlier = [dict(r, kias=134) for r in rows[:10]] + [rows[20]]
        self.assertEqual(a.previous(earlier+rows, 71), rows[:15])
        rows[5]["bank"] = -6
        self.assertEqual(a.previous(earlier+rows, 71), earlier[:10])
        self.assertFalse(a.previous(earlier+[rows[20]]*1800+rows, 1871))

    def test_path_and_vertical_speed_agree(self):
        row = dict(time=0, kias=78, groundspeed=40, fpm=-420., pitch=-4, fuel_kg_s=.001)
        gamma = math.degrees(math.atan2(-420*.3048/60, 40))
        value = rw.grid([dict(row, gamma=gamma)], 0)[0]
        self.assertAlmostEqual(value["path_relative_deg"], -4-gamma)
        with self.assertRaisesRegex(ValueError, "Inconsistent"):
            rw.grid([dict(row, gamma=0)], 0)
