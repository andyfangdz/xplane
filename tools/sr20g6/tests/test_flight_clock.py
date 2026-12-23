"""Trajectory-based cross-check for the two simulator clocks."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import flight_clock


def samples():
    return [dict(sim_rate=1, ground_rate=1, paused=0, path_override=0, actual_rate=1., period=.01,
                 time=i*.1, running_s=1000+i*.1, wall_s=250+i*.08,
                 local_x=i*3, local_z=i*4, local_y=10, local_vx=30, local_vz=40, local_vy=0)
            for i in range(150)]


class Timing(unittest.TestCase):
    def test_speed_integral_follows_sim_clock(self):
        rows = samples()
        result = flight_clock.compare(rows)
        self.assertTrue(result["verified"])
        self.assertAlmostEqual(result["sim_per_wall"], 1.25)
        self.assertAlmostEqual(result["error_pct"]["wall_s"], -20.)
        self.assertAlmostEqual(result["distance_m"], 745.)
        for r in rows:
            r["running_s"] = 1000+r["time"]*.95
        self.assertFalse(flight_clock.compare(rows)["verified"])

    def test_motion_mismatch_and_reset(self):
        rows = samples()
        for r in rows:
            r["local_vz"] += 3.
        self.assertFalse(flight_clock.compare(rows)["verified"])
        for change in (dict(time=0.), dict(local_x=3000.), dict(ground_rate=2),
                       dict(sim_rate=2), dict(period=float("nan")), dict(local_vx=0, local_vz=0)):
            rows = samples()
            rows[75].update(change)
            with self.assertRaises(ValueError):
                flight_clock.compare(rows)
