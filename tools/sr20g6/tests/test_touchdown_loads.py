"""The independent touchdown observer must not silently discard a peak."""
import unittest

import touchdown_loads
import touchdown_frames as loads


START = "0:00:00 I/FLT: Init dat_p0 type:'lle_air_start' lat:40.9"
IMPACT = ("[SR20 impact] t=80.02 vy=-1.1 peak_g=2.307 offset=0.01 "
          "peak_gear_N=18952.4 frames=101 max_gap=0.010000")


class TouchdownLoads(unittest.TestCase):
    def test_exact_time_window_on_uneven_frames(self):
        rows = [dict(elapsed=t, mains=3, gear_N=3000.+t*20000., g=1.+t*10.)
                for t in (0., .01, .035, .09, .11)]
        result = touchdown_loads.time_window(rows, .10)
        self.assertAlmostEqual(result["mean_g"], 1.5)
        self.assertAlmostEqual(result["gear_impulse_Ns"], 400.)
        self.assertEqual(result["intervals"], 4)
        self.assertAlmostEqual(result["largest_step_s"], .055)
        self.assertLess(result["left_hold"]["mean_g"], 1.5)
        self.assertGreater(result["right_hold"]["mean_g"], 1.5)
        self.assertAlmostEqual(touchdown_loads.time_window(rows, .035)["mean_g"], 1.175)
        self.assertIsNone(touchdown_loads.response({"peak_g": 2.1}))
        for broken in (rows[1:], rows[:-1], rows[:2]+rows[1:], [rows[0], rows[-1]],
                       [dict(rows[0], mains=0)]+rows[1:], [dict(rows[0], g=float("nan"))]+rows[1:]):
            with self.assertRaises(ValueError):
                touchdown_loads.time_window(broken, .1)
        with self.assertRaises(ValueError):
            touchdown_loads.response(dict(frames=2, trace=rows))

    def test_window_never_erases_an_instantaneous_peak(self):
        rows = [dict(elapsed=t/100, mains=3, gear_N=5000., g=2.3 if t == 1 else 1.)
                for t in range(101)]
        event = dict(frames=101, trace=rows, peak_g=2.3)
        windows = touchdown_loads.response(event)
        self.assertEqual(len(windows), 5)
        self.assertAlmostEqual(windows[-1]["mean_g"], 1.013)
        self.assertAlmostEqual(windows[-1]["gear_impulse_Ns"], 5000.)
        self.assertGreater(event["peak_g"], loads.LIMIT_G)

    def test_reversed_pair_preserves_trace_disagreement_and_repeats(self):
        k = dict(version=136, run="K", aircraft="k.acf", pilot="same", profile="later",
                 brakes="gradual", technique="maximum", day="30", field="KCDW", flaps=100,
                 oat=30, peak_g=2.059, external_g=1.493, peak_gear_N=15640, sink_fpm=182)
        e = dict(k, version=137, run="E", aircraft="e.acf", peak_g=1.672,
                 external_g=1.672, peak_gear_N=11109)
        a, b = touchdown_loads.pair_rows([k, e, e, k], 136)
        self.assertEqual(a, b)
        self.assertAlmostEqual(a["trace_delta_g"], .179)
        self.assertAlmostEqual(a["delta_g"], -.387)
        for bad in ([k], [k, k], [k, dict(e, flaps=50)], [e, dict(k, pilot="changed")],
                    [k, dict(e, profile="changed")], [e, dict(k, brakes="standard")]):
            with self.assertRaises(ValueError):
                touchdown_loads.pair_rows(bad, 136)

    def test_gear_read_after_clock_in_same_web_batch(self):
        trace = [dict(time=80.05644, gear=[0, 0, 0], g=.975, gear_y_n=0),
                 dict(time=80.095474, gear=[0, 1, 0], g=1.313, gear_y_n=4788),
                 dict(time=80.15363, gear=[0, 1, 1], g=1.622, gear_y_n=9274)]
        sample = dict(t=80.116203, vy=-.92169, peak_g=1.67861)
        row = loads.compare(trace, sample)
        self.assertTrue(row["split_batch"])
        self.assertAlmostEqual(row["first_sample_ms"], -20.729)
        self.assertEqual(row["peak_g"], 1.67861)
        self.assertEqual(row["external_g"], 1.622)
        for invalid in (trace[:2], [trace[0], dict(trace[1], gear_y_n=0), trace[2]],
                        trace[:2] + [dict(trace[2], time=80.1)],
                        trace[:2] + [dict(trace[2], time=80.28)]):
            with self.assertRaises(ValueError):
                loads.compare(invalid, sample)

    def test_brief_peak_and_external_sample(self):
        trace = [dict(time=80., gear=[0, 0, 0], g=1.1),
                 dict(time=80.06, gear=[0, 1, 0], g=1.78),
                 dict(time=81.03, gear=[1, 1, 1], g=1.93)]
        sample, = loads.impacts([START, IMPACT])
        row = loads.compare(trace, sample)
        self.assertEqual(row["peak_g"], 2.307)
        self.assertEqual(row["external_g"], 1.78)
        self.assertAlmostEqual(row["first_sample_ms"], 40)
        self.assertAlmostEqual(row["sink_fpm"], 216.535, places=3)
        for t in [79.9, 80.1]:
            with self.assertRaises(ValueError):
                loads.compare(trace, dict(sample, t=t))

    def test_missing_duplicate_and_invalid_samples(self):
        for lines in [[START], [START, START, IMPACT], [IMPACT], [START, IMPACT, IMPACT],
                      [START, IMPACT + " peak_g=1.0"], [START, IMPACT.replace("vy=-1.1", "")],
                      [START, IMPACT.replace("2.307", "nan")],
                      [START, IMPACT.replace("101", "10")],
                      [START, IMPACT.replace("0.010000", "0.11")]]:
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                list(loads.impacts(lines))

    def test_per_frame_detail_validates_count_time_and_extrema(self):
        header = IMPACT + " detail=1"
        rows = [f"{i/100:.2f},1.1,3200,0.1,3" for i in range(101)]
        rows[1] = "0.01,2.307,18952.4,-0.8,1"
        lines = [f"[SR20 touchdown] {i} " + " ".join(rows[i:i+10]) for i in range(0, 101, 10)]
        sample, = loads.impacts([START, header, *lines])
        self.assertEqual(sample["trace"][1]["mains"], 1)
        self.assertEqual(len(sample["trace"]), 101)
        for bad in (lines[:-1], lines[1:], lines + lines[-1:], lines[:1] + lines,
                    [lines[0].replace("2.307", "2.1"), *lines[1:]],
                    [lines[0].replace("18952.4", "18953"), *lines[1:]],
                    [lines[0].replace("0.01,", "0.02,"), *lines[1:]],
                    [lines[0].replace("1.1,", "nan,"), *lines[1:]]):
            with self.assertRaises(ValueError):
                list(loads.impacts([START, header, *bad]))
