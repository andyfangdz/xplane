import sys
import unittest
from unittest.mock import patch
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_ground_mixture as g


def block():
    return np.tile([1600., 5., 15., 155., 20., 300., *([1200.]*4), *([265.]*4), 0., 1., 0.], (34, 1))


class MixtureTests(unittest.TestCase):
    def test_no_bridge_over_ground_or_sensor_gap(self):
        for field, bad in ((2, np.nan), (6, 0.), (13, 600.), (14, 5.), (16, -400.)):
            x = block()
            x[16, field] = bad
            rows = [dict(zip(g.KEYS, line)) for line in x]
            parts = list(g.segments(rows))
            self.assertEqual([len(p) for p in parts], [16, 17])
            self.assertTrue(all(g.warm_step(p) is None for p in parts))

    def test_selection_independent_of_direction_and_error(self):
        steps = {}
        for i, (flow, egt) in enumerate(((.4, -20.), (-.4, 40.), (.4, 65.))):
            x = block()
            x[10:, 1] += flow
            x[24:, 6:10] += egt
            pair = g.warm_step(x)
            self.assertIsNotNone(pair)
            steps[i] = (1, *pair)
        r = g.response(steps)
        self.assertEqual((r["files"], r["recorders"], r["opposite"]), (3, 1, 2))
        self.assertEqual(r["f_per_gph"][2], -50.)

    def test_reject_cold_load_change_or_transient(self):
        x = block()
        x[10:, 1] -= .5
        for key, value in ((0, 1660.), (2, 15.5), (1, 4.8)):
            y = x.copy()
            y[24:, key] = value
            self.assertIsNone(g.warm_step(y))
        for key, value in ((3, 144.), (12, 140.)):
            y = x.copy()
            y[:9, key] = value
            self.assertIsNone(g.warm_step(y))
        self.assertIsNone(g.warm_step(x[:-1]))
        self.assertIsNone(g.warm_step(x[1:]))

    def test_simulator_pairs_require_the_same_power_and_time_controls(self):
        seq = []
        for tick in range(-40, 40*6*2):
            t = tick*.5
            n = int(t//40)
            row = dict(zip(g.thermal.KEYS, block()[0]))
            row.update(time=t, gph=4.2 if n%2 else 4.6, phase=f"pair_{n}")
            for i in range(1, 5):
                row[f"egt{i}_f"] = 1200. if n%2 else 1160.
            seq.append(row)
        result = g.transitions(seq)
        self.assertEqual([r["f_per_gph"] for r in result], [-100.]*6)
        seq[56]["rpm"] += 300
        self.assertIsNone(g.transitions(seq)[0])
        seq.pop(70)
        with self.assertRaises(ValueError):
            g.transitions(seq)

    def test_sweep_needs_all_phases_in_sequence_with_actual_lever_and_restoration(self):
        levels = [1., .96, .92, .88, .84, .80, .76, .72, .80, .88, .96, 1., .90, .78, .90, 1., .86, 1.]
        rows = []
        for i, value in enumerate(levels):
            for t in (0, 110):
                rows.append(dict(time=120*i+t, phase=f"mix_{i}" if i < 12 else f"pair_{i-12}",
                                 mixture=value, speed=1, rate=1, paused=0, replay=0, active=1,
                                 aircraft_match=1, running=1, key=3, groundspeed=0., gear=[1, 1, 1],
                                 power_loss=0., egt_cruise_weight=0., map_inhg=13., eis_map_inhg=15.))
        stop = dict(parked=1, field_rpm=0., battery=[0, 0], generators=[0, 0],
                    key=0, pump=0, running=0, selector=0, starter=0)
        log = dict(trace=rows, starter_seen=True, idle=dict(stable=True),
                   checks=dict(warm=True), restored=stop)
        self.assertEqual(g.sweep_rows(log)[0]["map_inhg"], 15.)
        self.assertEqual(rows[0]["map_inhg"], 13.)
        for bad in (dict(log, trace=rows[:-2]), dict(log, trace=rows[:-2]+rows[-2:]*2),
                    dict(log, trace=rows[:-1]+[dict(rows[-1], mixture=.72)]),
                    dict(log, trace=rows[:-1]+[dict(rows[-1], aircraft_match=0)]),
                    dict(log, restored=dict(stop, running=1))):
            with self.assertRaises(ValueError):
                g.sweep_rows(bad)

    def test_warm_and_cold_last_minute_are_labeled_separately(self):
        y = np.tile(block()[0, :14], (121, 1))
        y[:61, 6:10] = 1000.
        windows = {1: (1, y[70:71])}
        with patch.object(g.thermal, "simulated", return_value=(None, y, .1)):
            for warm in (False, True):
                result = g.comparison(windows, dict(warmup_rpm=1600, warm_restart=warm))
                self.assertIs(result["warm_restart"], warm)
                self.assertEqual(result["with_cht"]["files"], 1)
                self.assertEqual(result["indicated"][6], 1200.)
            with self.assertRaises(ValueError):
                g.comparison(windows, dict(warmup_rpm=1200, warm_restart=True))

    def test_settled_windows_and_one_vote_per_file(self):
        x = block()
        x[16, 0] = 1680.
        y = g.steady(x)
        self.assertEqual(y.shape, (1, 14))
        z = y.copy()
        z[:, 6:10] += 60.
        z[:, 10:14] -= 31.
        w = {0: (1, y), 1: (2, np.repeat(z, 18, 0))}
        r = g.matched(w, y[0])
        self.assertEqual(r["files"], 2)
        self.assertEqual(r["bank_f"][1], 1230.)
        self.assertEqual(r["all_mae_f"], 30.)
        self.assertEqual(g.matched(w, y[0], True)["files"], 1)
        self.assertEqual(g.matched({}, y[0])["files"], 0)
        with self.assertRaises(ValueError):
            g.matched(w, y[0, :6])


if __name__ == "__main__":
    unittest.main()
