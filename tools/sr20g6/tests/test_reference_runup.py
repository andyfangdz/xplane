from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_runup as rr
import reference_warmup as warm


def records():
    w = np.tile([2190., 10., 21., 110., 20., 170., *([1310.]*4), *([260.]*4), 0., 0., 0.], (34, 1))
    w[20:, :3] = [750., 2., 12.]
    w[20:, 6:10] -= np.linspace(0., 200., 14)[:, None]
    w[:, 10:14] += .48*np.arange(34)[:, None]
    return w


def row(t, rpm, phase):
    r = dict(zip(rr.ground.KEYS, records()[0]))
    return dict(r, time=t, phase=phase, rpm=rpm, running=1, active=1, speed=1, rate=1,
                state_ok=1, gear=[1, 1, 1], groundspeed=0., starter=0, aircraft_match=1,
                key=3, throttle=.54, mixture=1., paused=0, replay=0,
                raw_egt_f=[1010. if rpm > 1800. else 775.]*4, raw_cht_f=[254.]*4, eis_map_inhg=21.)


def simulated():
    return dict(trace=[row(t+60., 2190. if t < 0. else 750., "recovery" if t < 0 else "idle")
                       for t in np.arange(-21., 15., .25)])


class RunupTests(unittest.TestCase):
    def test_ground_selection_and_clock(self):
        w = records()
        self.assertEqual(len(list(rr.reductions(w))), 1)
        for i, j, v in ((1, 0, 1400.), (10, 2, 17.), (30, 0, 1600.), (27, 8, np.nan), (8, 3, 70.)):
            bad = w.copy()
            bad[i, j] = v
            self.assertFalse(list(rr.reductions(bad)))
        for j, v in ((15, 55.), (14, 12.), (9, 0.), (13, np.nan)):
            bad = w.copy()
            bad[21, j] = v
            segments = rr.ground.segments([dict(zip(rr.ground.KEYS, a)) for a in bad])
            self.assertFalse([y for x in segments for y in rr.reductions(x)])

    def test_one_per_file_and_control_selection_independent_of_probes(self):
        a = records()[:, :14]
        b = a.copy()
        b[:18, 1] -= 1.
        b[:, 6:10] -= 370.
        b[-7:, 0] += 250.
        events = [(10, 1, b), (10, 1, a), (20, 3, b)]
        v = rr.compare(events, simulated())
        self.assertEqual(v["similar"]["files"], 2)
        self.assertEqual(v["controls"]["files"], 1)
        self.assertEqual(v["idle"]["files"], 1)
        self.assertEqual(v["similar"]["before"][1][6], 940.)
        self.assertEqual(v["controls"]["before"][1][6], 1310.)
        self.assertEqual(v["native"]["fast_step_f"], [235., 0.])
        self.assertEqual(v["shown"]["fast_step_f"], [0., 0.])
        self.assertEqual(len(v["shown"]["peak_step_f"]), 4)
        self.assertEqual(rr.compare([], simulated())["similar"], {"files": 0})

    def test_reject_partial_simulator_measurements(self):
        for k, v in (("paused", 1), ("running", 0), ("aircraft_match", 0), ("gear", [1, 0, 0]),
                     ("rpm", np.nan), ("time", 45.), ("mixture", .71), ("groundspeed", 2.)):
            log = simulated()
            log["trace"][61][k] = v
            with self.assertRaises(ValueError):
                rr.simulated(log)
        log = simulated()
        del log["trace"][50:53]
        with self.assertRaises(ValueError):
            rr.simulated(log)

    def test_stable_reference_and_full_range(self):
        x = records()[:10, :14]
        self.assertEqual(rr.steady(x).shape, (1, 14))
        x[0, 2] = 18.
        self.assertEqual(len(rr.steady(x)), 0)
        log = dict(exercise="runup_range", checks={"stable": True},
                   trace=[row(t+2400-rpm, rpm, f"range_{rpm}") for rpm in range(2200, 1599, -100)
                          for t in np.arange(0., 20., .25)])
        samples = dict(rr.range_samples(log))
        self.assertEqual(len(samples), 7)
        ref = rr.stable_reference({1: (1, x), 2: (3, x)}, samples[2200])
        self.assertEqual(ref["files"], 2)
        self.assertEqual(ref["indicated"][0], 2200.)
        self.assertEqual(ref["delta"][0], 10.)
        self.assertEqual(rr.stable_reference({1: (1, x)}, samples[1600])["files"], 0)
        log["trace"][270]["throttle"] = .32
        with self.assertRaises(ValueError):
            list(rr.range_samples(log))

    def test_adjacent_speed_context_needs_both_sides_and_comparable_flow(self):
        x = np.tile(records()[0], (30, 1))
        x[10:20, 0] -= 75.
        x[10:20, 2] += .42
        x[10:20, 6:10] += 35.
        target = x[14, :14].copy()

        def compare(y):
            a = rr.steady(y, context=True)
            return rr.stable_reference({1: (1, np.tile(a, (2, 1)))}, target)

        group = compare(x)
        self.assertEqual(group["files"], 1)
        dip = group["context"]["dip"]
        self.assertEqual(dip["files"], 1)
        self.assertEqual(dip["adjacent_rpm_and_egt"], [75., 35., 75., 35.])
        self.assertEqual(dip["reference"], [2115., 10., 21.42])
        self.assertEqual(group["context"]["level"]["files"], 0)
        for first, col, value in ((0, 1, 9.45), (20, 0, 2130.), (20, 0, 2250.)):
            y = x.copy()
            y[first:first+10, col] = value
            self.assertEqual(compare(y)["context"]["dip"]["files"], 0)
        self.assertEqual(compare(x[:21])["context"]["dip"]["files"], 0)
        # Neither the adjacent pressure nor the exhaust change identifies a switch.
        x[:10, 2] = 25.
        x[10:20, 6:10] = 1070.
        self.assertEqual(compare(x)["context"]["dip"]["files"], 1)
        x[:, 0] = target[0]+21.
        ref = rr.stable_reference({1: (2, rr.steady(x, context=True))}, target.copy())
        self.assertEqual(ref["context"]["level"]["files"], 1)
        self.assertEqual(ref["context"]["level_15"]["files"], 0)
        self.assertEqual(rr.steady(x[:8], context=True).shape, (0, 18))

    def test_warmup_continuity_and_initial_temperature(self):
        rows = [dict(rpm=0.) for _ in range(6)]
        for t in range(331):
            p = row(t, 1200., "pressure" if not t else "warmup")
            p["oil_f"] = 59.+.15*t
            for i in range(1, 5):
                p[f"cht{i}_f"] = 60.+.5*t
            rows.append(p)
        event, = warm.events(rows)
        log = dict(trace=rows[6:], motion=[])
        hot = event.copy()
        hot[0, 7] += 25.
        result = warm.compare([(1, 3, event), (1, 3, event), (2, 2, hot)], log)
        self.assertEqual(result["files"], 1)
        self.assertEqual(result["cht"]["mae_f"], 0.)
        self.assertEqual(result["oil"]["indicated_rise_f"], 49.5)
        self.assertGreater(result["native_cht_mae_f"], 10.)
        rows[128]["gs_kt"] = 20.
        self.assertFalse(list(warm.events(rows)))
        del log["trace"][130]
        with self.assertRaises(ValueError):
            warm.sample(log)


if __name__ == "__main__":
    unittest.main()
