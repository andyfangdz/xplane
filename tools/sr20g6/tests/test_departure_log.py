"""Flight-loop traces must retain intermittent contact and fail on data gaps."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import departure_log as log
import gear_screen
import airframe


def sample(t, load, wheel=2):
    wheels = [0, 0, 0]
    force = [0., 0., 0.]
    wheels[wheel] = int(load > 0.)
    force[wheel] = load
    return (f"{log.PREFIX}t={t} dt=0.01 ground={wheels} gear_N={load} vy_mps=0.2 "
            f"load_N={force} def_m=[0, 0, 0.005] rate_mps=[0, 0, -0.06]\n")


def record():
    return [f"{log.PREFIX}departure frames=7 order=nose,left,right\n",
            sample(-.01, 48.), sample(0, 0), sample(.01, 10.), sample(.02, 28., 1),
            sample(.03, 0), sample(.04, .1), sample(.05, 0)]


class TraceTests(unittest.TestCase):
    def test_caldwell_extension_crossings_on_frozen_motion(self):
        # Left-main unloading in D220, then the left-to-right transfer in
        # E303. Each sample is deflection in mm and rate in mm/s per main.
        cases = [
            [(5.163, -26.18, 0., -24.72), (5.44, -26.99, 0., -24.41),
             (5.988, -27.95, 0., -24.75), (6.37, -30.33, 0., -25.69),
             (5.39, -33.04, 0., -27.3),
             (4.309, -34.33, 0., -28.62), (3.362, -36.44, 0., -31.96),
             (4.125, -38.46, 0., -36.06), (4.746, -40.27, 0., -38.41),
             (4.695, -44.67, 0., -43.75), (4.259, -49.14, 0., -49.66)],
            [(9.832, -55.6, 2.194, -22.35), (8.778, -59.22, 2.326, -26.92),
             (7.95, -61.08, 1.987, -29.65), (6.556, -63.75, 1.37, -35.42),
             (6.236, -66.28, 1.33, -42.37),
             (6.691, -67.66, 2.185, -45.8), (6.283, -71.52, 4.682, -53.46),
             (5.690, -75.39, 6.569, -61.53), (4.812, -77.75, 7.090, -66.13),
             (3.976, -82.69, 6.581, -75.3)],
        ]
        loads = [[(125.51, 0), (134.734, 0), (155.713, 0), (163.131, 0), (106.898, 0),
                  (51.948, 0), (0, 0), (26.11, 0), (46.808, 0), (25.889, 0), (0, 0)],
                 [(214.478, 5.733), (150.923, 0), (105.195, 0), (30.169, 0), (4.567, 0),
                  (19.715, 0), (0, 0), (0, 40.169), (0, 44.487), (0, 0)]]
        times = [[-.058411, -.052307, -.038025, -.031921, -.026001, -.006714, 0., .006348, .025330, .031494, .037292],
                 [-.063271, -.057312, -.036987, -.031021, -.025002, -.006027, 0., .005806, .024185, .030243]]
        for samples, observed, stamps in zip(cases, loads, times):
            event = dict(lift=6, returns=[{}], frames=[
                dict(t=stamps[i], ground=[0, *(int(f > 0) for f in observed[i])],
                     load_N=[0., *observed[i]], def_m=[0., x/1000, y/1000],
                     rate_mps=[0., dx/1000, dy/1000])
                for i, (x, dx, y, dy) in enumerate(samples)])
            for trial, expected in (("A", 1), ("H", 0), ("I", 0), ("J", 0), ("K", None)):
                acf = "".join(f"P {k} {v}\n" for k, v in airframe.main_struts(trial).items())
                result = gear_screen.replay(event, gear_screen.curve(acf))
                if expected is None:
                    # The K calculation starts unloaded in these short clips.
                    self.assertFalse(result["bracketed"])
                    self.assertNotIn("returns", result)
                    continue
                self.assertEqual(result["returns"], expected)
                self.assertEqual(result["observed_returns"], 1)
                if trial == "A":
                    self.assertLess(result["max_wheel_error_N"], .5)
                    self.assertEqual(result["support_at_recorded_lift_N"], 0.)
                elif trial == "J":
                    self.assertEqual(result["support_at_recorded_lift_N"], 0.)
                    self.assertLess(result["first_zero_s"], 0.)
                else:
                    self.assertGreater(result["support_at_recorded_lift_N"], 0.)
                    self.assertGreater(result["first_zero_s"], 0.)

    def test_newark_right_main_return_on_j030_motion(self):
        # Replay the right strut including one earlier sample under load.
        # The left strut is unloaded from there to the end of the clip.
        rows = [(-.034180, 10.591, -38.21, 224.578), (-.013794, 8.323, -36.48, 132.632),
                (-.006714, 5.984, -32.15, 55.132), (0., 3.924, -27.19, 0.),
                (.014648, 3.202, -24.90, 0.), (.021729, 1.788, -21.86, 0.),
                (.028564, 1.484, -19.63, 0.), (.043335, 2.533, -18.83, 0.),
                (.050171, 2.984, -17.94, 14.525), (.057007, 2.814, -18.03, 6.096),
                (.071655, 2.579, -18.40, 0.)]
        event = dict(lift=3, returns=[{}], frames=[
            dict(t=t, ground=[0, 0, int(load > 0)], load_N=[0., 0., load],
                 def_m=[0., 0., x/1000], rate_mps=[0., 0., dx/1000])
            for t, x, dx, load in rows])
        for trial, count in (("J", 1), ("K", 0)):
            acf = "".join(f"P {k} {v}\n" for k, v in airframe.main_struts(trial).items())
            result = gear_screen.replay(event, gear_screen.curve(acf))
            self.assertEqual(result["observed_returns"], 1)
            self.assertEqual(result["returns"], count)
            if trial == "J":
                self.assertLess(result["max_wheel_error_N"], .5)

    def test_light_hot_caldwell_left_return_on_l0005_motion(self):
        # Raw samples from the hot light screen. A single 6 ms frame counts.
        samples = [
            (-.037155, .016962, .020020, -.05357, -.05820, 104.629, 157.605),
            (-.012222, .016097, .019231, -.05455, -.05981, 74.062, 124.829),
            (-.006042, .015157, .018310, -.05717, -.06403, 30.248, 70.743),
            (0., .014349, .016128, -.05952, -.06762, 0., 0.),
            (.020233, .014933, .015069, -.06092, -.06898, 0., 0.),
            (.026367, .016450, .012092, -.06401, -.07215, 19.382, 0.),
            (.032440, .016782, .010801, -.06830, -.07615, 0., 0.)]
        event = dict(lift=3, returns=[{}], frames=[
            dict(t=t, ground=[0, int(a > 0), int(b > 0)], load_N=[0., a, b],
                 def_m=[0., x, y], rate_mps=[0., dx, dy])
            for t, x, y, dx, dy, a, b in samples])
        for trial, count in (("K", 1), ("L", 1), ("M", 0)):
            acf = "".join(f"P {k} {v}\n" for k, v in airframe.main_struts(trial).items())
            result = gear_screen.replay(event, gear_screen.curve(acf))
            self.assertEqual(result["observed_returns"], 1)
            self.assertEqual(result["first_zero_s"], 0.)
            self.assertEqual(result["returns"], count)
            if trial == "L":
                self.assertLess(result["max_wheel_error_N"], .5)

    def test_deflection_and_rate_are_independent_measurements(self):
        data = record()
        data[3] = data[3].replace("0.005", "0.008")
        data[-1] = data[-1].replace("0.005", "0.012")
        event, = log.departures(data)
        right = event["main_travel"]["right"]
        self.assertEqual(right["peak_frame"], 2)
        self.assertAlmostEqual(right["change_mm"], 3.)
        self.assertAlmostEqual(right["integrated_mm"], -.6)
        self.assertAlmostEqual(right["difference_mm"], 3.6)
        self.assertEqual(len(event["returns"]), 2)

    def test_native_curve_and_rebound(self):
        curve = (.13, .26, 219., 1115., 342.)
        for x, force in [(0., 0.), (.065, 109.5), (.13, 219.), (.195, 667.), (.26, 1115.)]:
            self.assertAlmostEqual(gear_screen.reaction(curve, x * .3048, 0.), force * 4.448221615)
        self.assertAlmostEqual(gear_screen.reaction(curve, .13 * .3048, -.3048), 0.)
        self.assertEqual(gear_screen.reaction(curve, 0., .04), 0.)

    def test_fixed_motion_needs_loaded_start_and_unloaded_end(self):
        curve = (.13, .26, 219., 1115., 342.)
        rows = [dict(ground=[0, 0, int(d > 0)], t=i*.01, def_m=[0., 0., d],
                     rate_mps=[0., 0., 0.]) for i, d in enumerate((.005, 0., .00001, 0.))]
        event = dict(frames=rows, returns=[])
        self.assertEqual(gear_screen.replay(event, curve)["returns"], 1)
        rows.pop()
        self.assertFalse(gear_screen.replay(event, curve)["bracketed"])
        rows[-1]["ground"][0] = 1
        self.assertIn("nose", gear_screen.replay(event, curve)["reason"])

    def test_wheel_transfer_and_single_frame(self):
        a, b = log.departures(record() + ["other plugin\n"] + record())
        self.assertEqual(a, b)
        self.assertEqual(a["lift"], 1)
        self.assertEqual(a["returns"], [dict(first=2, peak=3, last=3, duration_s=.02),
                                        dict(first=5, peak=5, last=5, duration_s=.01)])
        self.assertEqual(a["frames"][3]["load_N"], [0., 28., 0.])

    def test_truncated_missing_and_inconsistent_samples(self):
        data = record()
        for case in [data[:-1], data[1:], data[:-1]+data, data[:-1]+[sample(.08, 0)],
                     data[:2]+[sample(0, 2)]+data[3:],
                     data[:-1]+[data[-1].replace("0.005", "NaN")],
                     data[:-1]+[data[-1].replace("[0, 0, 0.005]", "[0, 0]")]]:
            with self.assertRaises(ValueError):
                list(log.departures(case))
