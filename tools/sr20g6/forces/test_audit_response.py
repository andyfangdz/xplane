"""Synthetic regression data only. No device, simulator or profile access."""
from io import StringIO
import unittest

import audit_response as audit


def card():
    rows = []
    for axis, rate in audit.RATES.items():
        for phase, command in (("neutral", 0), ("+0.10", .1), ("-0.10", -.1), ("released", 0)):
            for i in range(3):
                row = dict(version=113, running=1, active=1, matched=1, lock=1, paused=0,
                           servos=0, path_override=0, trim=-.017, flaps=0., kg=1179.3, kias=130,
                           pa_ft=6000, wind_mps=0., time=len(rows) / 10, phase=axis + "_" + phase,
                           input_pitch=0., input_roll=0., input_yaw=0., P=0., Q=0., R=0.,
                           elevator_l=.1785, elevator_r=.1785, aileron_l=.125, aileron_r=-.125,
                           rudder=0.)
                row[rate] = command * i
                row["input_" + axis] = command
                if axis == "pitch" and command:
                    row["elevator_l"] = row["elevator_r"] = -2.23225 if command > 0 else 1.66065
                elif axis == "roll" and command:
                    row["aileron_l"] = 1.3625 if command > 0 else -1.1375
                    row["aileron_r"] = -row["aileron_l"]
                elif axis == "yaw":
                    row["rudder"] = command * 20
                rows.append(row)
    return dict(status="observations_only", restore_errors=[], version=113, trace=rows,
                acf="Aircraft/SR20 G6 Field Edition/SR20_G6.acf")


def sweep(reference=False, speed=90, trim=0, axis="pitch", slope=10, extent=.5, bias=0):
    stream = StringIO()
    print("source,axis,kias,trim,sweep,grip_ratio,force_n" +
          ("" if reference else ",input_ratio"), file=stream)
    source = "synthetic-reference" if reference else "synthetic-device"
    for direction, sign in (("inc", 1), ("dec", -1)):
        for x in (-extent * sign, 0, extent * sign):
            y = slope * x + sign + bias
            print(f"{source},{axis},{speed},{trim},{direction},{x},{y}" +
                  ("" if reference else f",{x}"), file=stream)
    stream.seek(0)
    return stream


class TestAudit(unittest.TestCase):
    def test_trial_requires_matching_request_and_readback(self):
        example = card()
        example["acf"] = "Aircraft/SR20 G6 Field Trials/g133b/SR20_G6.acf"
        example["request"] = dict(data=dict(aircraft=dict(path=example["acf"])))
        audit.trace(example, "g133b")
        for folder in (None, "g133a", "../g133b"):
            with self.assertRaises(ValueError):
                audit.trace(example, folder)
        example["request"]["data"]["aircraft"]["path"] = "other.acf"
        with self.assertRaises(ValueError):
            audit.trace(example, "g133b")

    def test_pilot_card(self):
        result = audit.trace(card())
        self.assertEqual(len(result["pulses"]), 6)
        self.assertLess(result["peak_surface_error_deg"], 1e-6)

    def test_center_motion_and_inferred_grip_use_distinct_ranges(self):
        # A full-stroke 20 s trim sweep with the virtual pilot at center.
        rows = [(i/10, i/100-1, 0.) for i in range(201)]
        result = audit.following(rows)
        self.assertAlmostEqual(result["center_delta"], .8165, places=4)
        self.assertAlmostEqual(result["peak_center_per_s_500ms"], .068, delta=.002)
        self.assertLess(result["fixed_grip_peak_deg"], .002)
        self.assertGreater(result["remaining_travel"], .58)
        shifted = audit.following((t, r, .8) for t, r, _ in rows)
        self.assertLess(shifted["remaining_travel"], 0)
        self.assertEqual(result["center_range"], shifted["center_range"])
        slow = audit.following((2*t, r, 0) for t, r, _ in rows)
        self.assertAlmostEqual(slow["peak_center_per_s_500ms"], .034, delta=.001)

    def test_frozen_trim_and_missing_motion(self):
        rows = [(i/10, -.4, .01*i) for i in range(9)]
        self.assertEqual(audit.following(rows)["peak_center_per_s_500ms"], 0.)
        for bad in (rows[:4], rows[:2]+rows[4:], rows[::-1], [*rows, (.9, 1.1, 0.)],
                    [*rows, (.9, 0., float("nan"))]):
            with self.assertRaises(ValueError):
                audit.following(bad)

    def test_reject_bad_inputs_and_reversed_motion(self):
        for key, bad in (("time", 0), ("Q", -1), ("input_roll", .05), ("elevator_r", 1),
                         ("servos", 1), ("version", 114), ("kias", float("nan"))):
            with self.subTest(key=key), self.assertRaises(ValueError):
                log = card()
                log["trace"][5][key] = bad
                audit.trace(log)
        with self.assertRaises(ValueError):
            log = card()
            log["trace"] = log["trace"][:-3]
            audit.trace(log)

    def test_independent_reference_and_interpolation(self):
        item = audit.bench(sweep(), sweep(True, extent=.75, bias=.25))["results"][0]
        self.assertAlmostEqual(item["reference_peak_abs_n"], .25)
        self.assertAlmostEqual(item["reference_rms_n"], .25)
        self.assertAlmostEqual(item["peak_hysteresis_n"], 2)
        self.assertAlmostEqual(item["force_zero_ratio"]["inc"], -.1)
        self.assertAlmostEqual(item["force_zero_ratio"]["dec"], .1)
        self.assertAlmostEqual(item["secant_n_per_ratio"]["inc"], 10)
        self.assertAlmostEqual(item["peak_input_error_ratio"], 0)

    def test_detect_uncompensated_trim(self):
        for axis, trim, expected in (("pitch", -.5, -.35 / 1.35),
                                     ("pitch", .5, .34 / 1.34), ("roll", .5, .3434348 / 2)):
            result = audit.bench(sweep(trim=trim, axis=axis))["results"][0]
            self.assertNotIn("reference_rms_n", result)
            self.assertAlmostEqual(result["center_minus_profile_ratio"], -expected)
            self.assertAlmostEqual(result["peak_input_error_ratio"], abs(expected))

    def test_reject_bad_force_data(self):
        for bad in (sweep(slope=-10), sweep(bias=10), sweep(extent=0), sweep(trim=2),
                    sweep(speed=float("nan")), sweep(axis="yaw")):
            with self.assertRaises(ValueError):
                audit.bench(bad)
        for bad in (sweep(True, speed=100), sweep(True, extent=.25)):
            with self.assertRaises(ValueError):
                audit.bench(sweep(), bad)


if __name__ == "__main__":
    unittest.main()
