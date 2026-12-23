from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine_cycle
import reference_climb as rc


def departure():
    x = np.tile([2660., 20., 28.9, 155., 20., 180., *[1320.]*4, *[276.]*4, 98., 99., 800.], (188, 1))
    x[:7, 0] = 1000.
    x[:8, 14:16] = 0.
    x[32:, 5] = 1100.
    x[7:, 10:14] += np.linspace(0., 72., 181)[:, None]
    return x


def log():
    motion = []
    for t in np.arange(-.6, 166., .2).round(2):
        r = dict.fromkeys(rc.thermal.CYLINDERS[:4], 1320.)
        r.update(dict.fromkeys(rc.thermal.CYLINDERS[4:], 290.))
        r.update(phase="static" if t < 1. else "takeoff" if t < 30. else "circuit",
                 time=t, rpm=1350. if t < 0. else 2680., gph=20., map_inhg=28., oil_f=154., oat_c=19.,
                 pa_ft=180., kias=99., mixture=1., gear=[int(t < 23.)]*3, paused=0, replay=0, rate=1,
                 speed=1, running=1, starter=0, active=1, aircraft_match=1, state_ok=1, shaft_pct=93.,
                 raw_egt_f=[1175.]*4, raw_cht_f=[375.]*4, egt_climb_weight=1., cht_climb_lag_f=85.)
        motion.append(r)
    return dict(motion=motion)


class ClimbTests(unittest.TestCase):
    def test_power_and_departure_history(self):
        def extract(x):
            return list(rc.climbs([dict(zip(rc.ground.KEYS, r)) for r in x]))
        self.assertEqual(len(extract(departure())), 1)
        self.assertFalse(extract(departure()[:-1]))
        for i, j, value in ((6, 0, 2000.), (0, 3, 40.), (5, 14, 29.), (39, 15, 15.),
                            (95, 5, 180.), (88, 9, np.nan), (16, 2, 18.), (89, 0, 2350.)):
            x = departure()
            x[i, j] = value
            self.assertFalse(extract(x), (i, j))

    def test_first_in_file_matching_without_exhaust(self):
        ids = np.array([[1, 1], [1, 1], [2, 2], [3, 3], [4, 3]])
        x = np.stack([departure() for _ in ids])
        x[0, :, 6:10] += 100.
        x[0, 3, 10:14] += 50.
        x[2, 87, 2] -= 10.
        x[3, :, 15] -= 18.
        groups = rc.cohorts(ids, x)
        self.assertEqual(groups["similar"].tolist(), [0, 4])
        self.assertEqual(groups["heads"].tolist(), [1, 4])
        self.assertEqual(rc.reference(ids, x, groups["similar"])["groups"], {1: 1, 3: 1})
        self.assertEqual(rc.reference(ids, x, [])["files"], 0)

    def test_training_and_validation_split_by_recording(self):
        ids = np.array([(i, (i % 3)+1) for i in range(22) for _ in range(2)])
        x = np.stack([departure() for _ in ids])
        x[::2, :, 1] -= np.arange(22)[:, None] / 100.
        a = rc.calibration(ids, x)
        self.assertEqual([a[k]["files"] for k in ("fit", "holdout")], [11, 11])
        x[ids[:, 0] % 2 == 1, :, 6:10] += 70.
        b = rc.calibration(ids, x)
        self.assertEqual(a["coefficients"], b["coefficients"])
        self.assertEqual(a["fit"], b["fit"])
        self.assertNotEqual(a["holdout"], b["holdout"])
        with self.assertRaises(ValueError):
            rc.calibration(ids[:15], x[:15])

    def test_trace_shapes_and_simulator_guards(self):
        ids = np.array([[1, 1]])
        z = rc.reference(ids, departure()[None], [0])
        j = log()
        m = j["motion"]
        m.insert(18, m[18].copy())
        scored = rc.compare({"similar": z, "empty": dict(files=0)}, j)
        self.assertNotIn("empty", scored)
        self.assertEqual(scored["similar"]["shown"]["mae_f"][0], 0.)
        self.assertEqual(scored["similar"]["native"]["mae_f"][0], 145.)
        self.assertEqual(scored["similar"]["native"]["outside_s"], [121, 121])
        self.assertEqual(scored["shown"]["peak_head_f"], 290.)
        for edit in (dict(time=0.), dict(paused=1), dict(gear=[1, 0, 0]),
                     dict(egt4_f=np.nan), dict(raw_cht_f=[380., 400., 510., 402.]),
                     dict(mixture=.7), dict(map_inhg=21.)):
            with self.assertRaises(ValueError, msg=str(edit)):
                rc.simulated(dict(motion=m[:350]+[m[350] | edit]+m[351:]))
        for bad in (m[9:], m[:-20], m[:280]+m[299:]):
            with self.assertRaises(ValueError):
                rc.simulated(dict(motion=bad))

    def test_cycle_guard_demands_sustained_power_and_release(self):
        m = log()["motion"]
        with self.assertRaises(RuntimeError):
            engine_cycle.climb_evidence(m)
        for r in m[-30:]:
            r.update(egt_climb_weight=0., cht_climb_lag_f=0., mixture=.8)
        a = engine_cycle.climb_evidence(m)
        self.assertTrue(a["released"])
        self.assertEqual(a["active"], 1.)
        m[-1]["cht_climb_lag_f"] = .1
        self.assertFalse(engine_cycle.climb_evidence(m)["released"])
        m[500]["egt_climb_weight"] = .4
        self.assertEqual(engine_cycle.climb_evidence(m)["active"], .4)
        m[500]["rpm"] = 2280.
        with self.assertRaises(RuntimeError):
            engine_cycle.climb_evidence(m)


if __name__ == "__main__":
    unittest.main()
