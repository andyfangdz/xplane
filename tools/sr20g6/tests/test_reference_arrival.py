import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_arrival as ar


def segment(n):
    return np.tile([2370., 7., 14., 170., 20., 400.,
                    1315., 1290., 1318., 1345., 310., 310., 310., 310.,
                    77., 78., -400., 2., 0.], (n, 1))


def flight():
    rows = []
    for t in np.arange(0., 186., .25):
        r = dict(zip(ar.NAMES, segment(1)[0]))
        if t < 40.:
            r.update(map_inhg=21., kias=118.)
        elif t < 55.:
            r.update(map_inhg=8., kias=108., gph=2.)
        elif t >= 150.:
            r.update(kias=67.)
        r.update(phase="landing" if t > 110. else "circuit",
                 time=t, paused=False, speed=1, rate=1, active=1, replay=0,
                 path_override=0, running=1, starter=0, aircraft_match=1, groundspeed=34.,
                 raw_egt_f=[1000.]*4, raw_cht_f=[280.]*4, mixture=.8 if t < 20. else 1.)
        rows.append(r)
    return rows


class ArrivalTests(unittest.TestCase):
    def test_ten_separate_samples_and_continuity(self):
        self.assertEqual(len(ar.steady(segment(9))), 0)
        v = segment(24)
        self.assertEqual(len(ar.steady(v)), 2)
        for column, invalid in ((0, 2530.), (1, 8.5), (2, 16.), (3, 125.), (7, np.nan)):
            x = v.copy()
            x[3, column] = invalid
            self.assertEqual(len(ar.steady(x)), 1)
        rows = [dict(zip(ar.NAMES, r), new_run=(i == 8)) for i, r in enumerate(v[:15])]
        with patch.object(ar.reader, "recordings", return_value=[(1, rows)]):
            with self.assertRaisesRegex(ValueError, "eligible"):
                ar.collect([])

    def test_event_selection_does_not_join_unrelated_segments(self):
        v = segment(70)
        v[20:, 15] = 69.
        v[22:, 0] = 1150.
        v[33:, 14] = 23.
        self.assertEqual(len(list(ar.arrivals(v))), 1)
        self.assertFalse(list(ar.arrivals(v[:-1])))
        v[5, 18] = 17.
        self.assertFalse(list(ar.arrivals(v)))
        z = segment(23)
        z[:, 0] = 2500.
        z[:, 5] = 1700.
        z[:, 15] = 118.
        z[:10, 1:3] = [13., 21.]
        z[10:, 1:3] = [2., 8.]
        z[10:, 6:10] -= 20.
        cut = next(ar.reductions(z))
        s = ar.recorded([(3, cut)], ar.CUT, reduction=True)
        self.assertEqual(s["max_1s_drop_f"], [20.]*4)
        self.assertEqual(s["delta_egt_f"][2:], [-20.]*6)
        self.assertFalse(list(ar.reductions(z, gradual=True)))
        z[8, 1:3] = [11.9, 19.5]
        z[9, 1:3] = [10.9, 18.7]
        z[10:12, 2] = [17.9, 17.2]
        z[12:15, 2] = 16.5
        z[15:19, 2] = 14.7
        z[19:, 1:3] = [5.1, 12.4]
        self.assertEqual(len(list(ar.reductions(z, gradual=True))), 1)
        self.assertFalse(list(ar.reductions(z)))
        z[2, 6] = np.nan
        self.assertFalse(list(ar.reductions(z, gradual=True)))
        self.assertFalse(list(ar.reductions(z)))

    def test_independent_files_and_no_fitting_to_holdout(self):
        n = 120
        rng = np.random.default_rng(820)
        x = segment(n)
        x[:, 0] = rng.uniform(2280., 2540., n)
        x[:, 4] = rng.uniform(8., 25., n)
        x[:, 2] = rng.uniform(12., 20., n)
        x[:, 1] = rng.uniform(11., 14., n)*x[:, 0]*x[:, 2]/(2500.*22.5)*288.15/(273.15+x[:, 4])
        x[:, 6:10] = ar.estimate(x)
        idx = np.arange(n)//3+1
        ids = np.stack([idx, np.ones(n, int)], axis=1)
        x[idx % 2 == 1, 6:10] += 45.
        score = ar.calibration(ids, x)
        self.assertEqual(score["fit"]["files"], 20)
        self.assertEqual(score["fit"]["mae_f"], 0.)
        self.assertEqual(score["holdout"]["mae_f"], 45.)
        self.assertEqual(score["holdout"]["bias_f"], -45.)
        x = segment(n)
        x[1::3, 6:10] -= 400.
        hits = ar.nearby(ids, x, x[0, ar.CONTROL])
        self.assertEqual(hits["files"], 40)
        self.assertEqual(hits["bank_f"], [1317.]*3)
        self.assertEqual(ar.nearby(ids, x, np.zeros(7)), dict(files=0))

    def test_cooling_needs_three_continuous_minutes_and_matching_entry_load(self):
        v = segment(226)
        v[:10, [0, 1, 2, 15]] = [2500., 12., 20., 98.]
        v[:10, 10:14] = 335.
        v[180:, 15] = 65.
        v[182:, 0] = 1120.
        v[193:, 14] = 22.
        values = next(ar.cooling(v))
        report = ar.recorded_heads([(1, values)])
        self.assertEqual(report["files"], 1)
        self.assertEqual(report["change_f"][1][-1], -25.)
        self.assertFalse(list(ar.cooling(v[1:])))
        for field, value in ((0, 2000.), (1, 9.), (2, 15.), (15, 75.), (10, 600.)):
            bad = v.copy()
            bad[:10, field] = value
            self.assertFalse(list(ar.cooling(bad)))

    def test_reduced_hold_never_selects_on_the_flow_error(self):
        v = segment(23)
        v[:, [0, 2, 15, 4, 5, 16]] = [2490., 11.6, 110., 19., 1700., -50.]
        v[:, 1] = 6.2
        ids = np.array([[5, 1]]*len(v))
        measured = v.copy()
        measured[:, 1] = 3.8
        measured[9:11, 2] = 14.
        t = np.arange(len(v), dtype=float)
        result = ar.reduced_hold(ids, v, t, measured, 0.)
        self.assertEqual(result["seconds"], 11.)
        self.assertEqual(result["controls"][1], 3.8)
        self.assertEqual(result["reference"]["files"], 1)
        self.assertEqual(result["reference"]["fuel_gph"], [6.2]*3)
        self.assertTrue(result["last_ten"]["stable"])
        self.assertEqual(result["last_ten"]["controls"][1], 3.8)
        measured[-4, 1] = 6.7
        self.assertFalse(ar.reduced_hold(ids, v, t, measured, 0.)["last_ten"]["stable"])
        self.assertNotIn("last_ten", ar.reduced_hold(ids, v, t, measured, 13.))
        # A high-rate burst on the first visit must not win by sample count.
        dense = np.arange(1., 4., .05)
        times = np.r_[dense, t[4:]]
        sim = np.vstack((np.repeat(measured[:1], len(dense), 0), measured[4:]))
        self.assertEqual(ar.reduced_hold(ids, v, times, sim, 0.)["seconds"], 11.)
        self.assertEqual(ar.reduced_hold(ids, v, t, measured, 20.)["seconds"], 1.)

    def test_controls_time_and_raw_comparison(self):
        rows = flight()
        count = len(rows)
        rows.insert(99, rows[98])
        y = ar.compare(np.array([[1, 3]]), segment(1), rows)
        self.assertEqual(len(ar.simulator(rows)[0]), count)
        self.assertTrue(y["brisk"])
        self.assertEqual(y["native"]["egt_error_f"], -317.)
        self.assertEqual(y["shown"]["egt_error_f"], 0.)
        for key, invalid in (("rate", 2), ("time", -5.), ("paused", True), ("aircraft_match", 0),
                             ("mixture", .7), ("raw_egt_f", [np.nan]*4)):
            with self.assertRaises(ValueError):
                ar.simulator([*rows[:455], rows[455] | {key: invalid}, *rows[456:]])
        with self.assertRaises(ValueError):
            ar.simulator(rows[:429]+rows[436:])
        with self.assertRaises(ValueError):
            ar.compare(np.array([[1, 1]]), segment(1), rows[:-80])


if __name__ == "__main__":
    unittest.main()
