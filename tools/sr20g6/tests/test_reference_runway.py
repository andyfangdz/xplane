"""Synthetic speed crossings and simulator clock coverage."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_garmin as g
import reference_runway as rw


class Comparison(unittest.TestCase):
    def test_advance_matching_ignores_dip(self):
        base = dict(gs_kt=6, rise_s=3, start_rpm=2000, to_high_s=6, dip=60)
        cases = [dict(base, start_rpm=2200, dip=40), dict(base, gs_kt=8, dip=10)]
        self.assertEqual(g.matched(base, cases)["dip_error"], -20)
        self.assertEqual(g.matched(base, cases, rpm=True)["dip_error"], -50)
        self.assertEqual(g.matched(dict(base, dip=10), cases)["dip_error"], 30)
        for changes in (dict(gs_kt=12), dict(rise_s=5)):
            self.assertIsNone(g.matched(dict(base, **changes), cases))
        self.assertIsNone(g.matched(base, []))

    def test_approach_needs_four_consecutive_samples(self):
        row = dict(kias=78, gs_kt=81, pitch=-3, bank=1, fpm=-420)
        for invalid in (dict(bank=-6), dict(gs_kt=85), dict(fpm=-500), dict(pitch=float("nan"))):
            self.assertIsNone(g.approach([row]*3+[dict(row, **invalid)]+[row]*3))
        self.assertEqual(g.approach([row]*4)["pitch"], -3)
        # Rows outside the approach time interval cannot satisfy the screen.
        trace = [dict(row, bank=10)]*50+[row]*6+[dict(row, kias=51)]
        self.assertIsNone(rw.windows("landing", trace)["approach_22"])
        trace[16:20] = [row]*4
        self.assertEqual(rw.windows("landing", trace)["approach_22"]["fpm"], -420)

    def test_pitch_change_cancels_fixed_offset(self):
        for offset in (0, -3, 2):
            rows = [dict(gs_kt=i, kias=i, pitch=offset+(1.5 if i >= 52 else -1.))
                    for i in range(0, 80, 4)]
            m = rw.windows("takeoff", rows)
            self.assertEqual(m["pitch_22"]["change_deg"], 2.5)
            self.assertEqual(m["departure_22"]["pitch"], offset+1.5)
        self.assertIsNone(g.departure_change(rows[:3], rows[-4:]))

    def test_landing_pitch_offset_and_early_exit(self):
        for offset in (-2., 0., 1.):
            row = dict(kias=78, gs_kt=81, pitch=-3+offset, bank=1, fpm=-420)
            roll = [dict(row, kias=0, gs_kt=n, pitch=offset-1) for n in (50, 42, 40, 37, 32, 12)]
            point = rw.windows("landing", [row]*50+roll)["landing_pitch_22"]
            self.assertEqual(point["change_deg"], -2)
            self.assertIsNone(g.landing_change(row, roll[:4]+roll[-1:]+roll))
            self.assertIsNone(g.landing_change(row, roll[2:5][::-1]))
            self.assertIsNone(g.landing_change(row, [dict(roll[2], pitch=float("nan"))]+roll[3:]))
            self.assertIsNone(g.landing_change(None, roll))

    def test_sampling_does_not_interpolate(self):
        rows = [dict(time=i/10, kias=i, groundspeed=0, fuel_kg_s=.001) for i in range(30)]
        self.assertEqual([p["kias"] for p in rw.grid(rows, .14)], [2, 12, 22])
        with self.assertRaises(ValueError):
            rw.grid(rows[:11]+rows[15:], .14)
