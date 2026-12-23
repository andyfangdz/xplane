"""Use synthetic samples to test matching, file weighting and EGT ambiguity."""
from collections import Counter
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_power as p


def sample():
    return dict(new_run=False, kias=128., ktas=139., bank=0., map_inhg=22.,
                rpm=2500., fpm=0., pa_ft=4000., oat_c=7., gph=11., power_fraction=.65)


def trial(**kwargs):
    t = {k: sample()[k] for k in p.LIMITS}
    t.update(ktas=140., power_pct=66.)
    return {**t, **kwargs}


def sweep(times=(5, 7, 9, 10)):
    return [dict(sample(), gph=12.-i*.1,
                 **{f"egt{k+1}_f": 1400.-abs(i-u)*10 for k, u in enumerate(times)})
            for i in range(16)]


class Power(unittest.TestCase):
    def test_outcome_not_used_in_selection(self):
        a = [sample()]*15
        far = trial(gph=11.3, power_pct=65.)
        near = trial(power_pct=69.)
        pair = p.closest(a, [far, near])
        self.assertEqual(p.power_pair(a, pair)["delta_pp"], 4)
        self.assertEqual(p.power_pair(a, pair)["delta_ktas"], 1)
        self.assertIsNone(p.closest(a, [far], .5))
        for key, limit in p.LIMITS.items():
            changed = trial(**{key: sample()[key]+limit+.01})
            self.assertIsNone(p.closest(a, [changed]))
        for bad in (math.nan, 0., 65.):
            self.assertIsNone(p.power_pair(a[:-1]+[dict(a[0], power_fraction=bad)], pair))

    def test_disjoint_and_contiguous(self):
        holds = [sample() for _ in range(44)]
        self.assertEqual(len(list(p.cruise_holds(holds))), 2)
        holds[8]["bank"] = 15
        holds[23]["bank"] = -15
        holds[33]["gph"] = 10
        self.assertFalse(list(p.cruise_holds(holds)))
        a = [sample() for _ in range(16)]
        a[4]["new_run"] = True
        self.assertFalse(list(p.windows(a, Counter(), [trial()])))

    def test_one_observation_per_file_and_label(self):
        a = [dict(sample(), oat_c=6., power_fraction=.63)]*15+[sample()]*15
        result = list(p.windows(a, Counter(), [trial()]))
        self.assertEqual([k for k, _ in result], ["power", "tight"])
        self.assertTrue(all(x["delta_pp"] == 1. for _, x in result))
        # A missing reading must not quietly substitute a more distant match.
        a[-1] = dict(sample(), power_fraction=math.nan)
        counts = Counter()
        self.assertFalse(list(p.windows(a, counts, [trial()])))
        self.assertEqual(counts["power_unusable"], 1)

    def test_peak_detection_and_span(self):
        def score(rows):
            return dict(p.windows(rows, Counter(), []))["fall_15"]
        r = score(sweep())
        self.assertEqual(r["span_s"], 5)
        self.assertEqual(r["separated_s"], 5)
        self.assertAlmostEqual(r["flow_span"], .5)
        self.assertEqual(r["first_unique"], 1)
        same = score(sweep([7]*4))
        self.assertEqual(same["span_s"], 0)
        self.assertEqual(same["first_unique"], 0)
        broad = sweep([6, 7, 7, 8])
        for k in ("egt1_f", "egt4_f"):
            broad[7][k] = 1396.
        a = score(broad)
        self.assertEqual(a["span_s"], 2)
        self.assertEqual(a["separated_s"], 0)

    def test_guards_and_missing_peaks(self):
        for changes in (dict(rpm=2580), dict(map_inhg=23), dict(gph=10), dict(bank=14),
                        dict(new_run=True), dict(egt4_f=math.nan), dict(egt2_f=0)):
            a = sweep()
            a[4].update(changes)
            self.assertFalse(list(p.windows(a, Counter(), [])))
        for time in (1, 14):
            rows = sweep((6, 7, 9, time))
            count = Counter()
            self.assertFalse(list(p.windows(rows, count, [])))
            self.assertEqual(count["fall_15_eligible"], 1)
        self.assertIsNone(p.fall([12., 12., 12., 10., 10., 10.]))
        self.assertIsNone(p.fall([12., 12., 12., 11.5, 11.6, 11.5]))
        self.assertIsNone(p.peaks([11]*10, [[1350]*3]*10))

    def test_missing_cruise_reference(self):
        with self.assertRaises(ValueError):
            p.cruise_points([])

    def test_simulator_uses_distinct_ticks_and_restores(self):
        import lean_check as lc

        state = dict.fromkeys([*lc.e.RESTORE, lc.e.ASSIST_ON, lc.e.STAGE, lc.t.MIXTURE], 0.)
        rows = [dict(time=i/4, assist=1, gph=12.-min(i, 60)/40,
                     mixture=.65-min(i, 60)/500, egt_f=[1400-abs(48-i)*2]*4)
                for i in range(81)]
        card = dict(trace=rows, version=138, status="captured", initial=state,
                    restored=state.copy(), post_sweep=lc.confirmed_window(rows))
        measurements = p.simulated_sweep(card)
        self.assertEqual(len(measurements), 25)
        self.assertTrue(all(z["fall"] and z["peaks"]["span_s"] == 0 for z in measurements))
        with self.assertRaises(ValueError):
            p.simulated_sweep(dict(card, trace=rows[-56:]))
        card["restored"][lc.t.MIXTURE] = .2
        with self.assertRaises(ValueError):
            p.simulated_sweep(card)
