"""Protect the independent rotation experiment and its original flight controls."""
from argparse import Namespace
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rotation_transition as t


class Transition(unittest.TestCase):
    def test_handover_shape_and_endpoints(self):
        for speed in (75., 81.):
            lift = speed-6.
            for phase in (0., .25, .5, .75, 1.):
                goal = phase*phase*(3-2*phase)
                self.assertAlmostEqual(t.blend("clock", 1.9+1.5*phase, 0., speed), goal)
                self.assertAlmostEqual(t.blend("speed", 0., lift-1.5+3*phase, speed), goal)
            self.assertEqual(t.blend("clock", 1., lift+4, speed), 0.)
            self.assertEqual(t.blend("speed", 1., lift+4, speed), 1.)
            self.assertEqual(t.blend("speed", 4., lift-4, speed), 0.)
        for args in (("x", 1, 75, 81), ("speed", 1, float("nan"), 81), ("clock", -1, 75, 81)):
            with self.assertRaises(ValueError):
                t.blend(*args)

    def test_keep_roll_yaw_and_pre_cue_pitch(self):
        s = dict(time=23., Q=1., bank=-1., R=1., P=.3, error_deg=1., lateral_m=.02,
                 stick_pitch=.55, pitch=4., kias=74.)
        for profile in t.PROFILES:
            for start in (None, 20.):
                args = (s, start, 5.4, .05, 81., .33, .17)
                normal = t.NORMAL(*args)
                actual = t.commands(*args, profile=profile)
                if start is None:
                    self.assertEqual(normal, actual)
                for k in ("roll", "yaw"):
                    self.assertEqual(normal[k], actual[k])
                if start:
                    self.assertLessEqual(abs(actual["pitch"]-s["stick_pitch"]), .019001)
                self.assertEqual(actual, t.commands(dict(s, wheels=3, ft=3100., height_ft=3.),
                                                     *args[1:], profile=profile))

    def test_counterbalanced_and_restored(self):
        forward = list(t.schedule())
        rev = list(t.schedule(True))
        self.assertEqual(len(forward), 28)
        self.assertEqual(set(forward), set(rev))
        for i in range(0, 28, 2):
            self.assertEqual(forward[i:i+2], rev[i:i+2][::-1])
            self.assertEqual(forward[i][0], i//2+1)
            self.assertNotEqual(forward[i][1], forward[i+1][1])
        default = t.takeoff.RUNWAYS["KSLC"]
        with self.assertRaisesRegex(RuntimeError, "test failure"):
            with t.setup("speed", "17"):
                self.assertEqual(t.takeoff.RUNWAYS["KSLC"][0], "17")
                with self.assertRaises(ValueError):
                    with t.setup("clock", "17"):
                        self.fail("nested pilot")
                raise RuntimeError("test failure")
        self.assertIs(t.takeoff.pilot, t.NORMAL)
        self.assertEqual(t.takeoff.RUNWAYS["KSLC"], default)

    def test_identical_requests_and_separate_hashes(self):
        acf = sorted(t.TRIALS)[0]
        for index, (field, runway, weight, day) in enumerate(t.CASES, 1):
            group = []
            for profile in t.PROFILES:
                with t.setup(profile, runway):
                    args = Namespace(profile=profile, case=index, version=138, acf=acf)
                    d = t.capture(args)
                    original = t.takeoff.pilot_settings(weight, "later", "whole")
                    self.assertNotEqual(args.climb_pitch, original["climb_pitch"])
                    self.assertEqual(d["request"]["data"]["runway_start"], dict(airport_id=field, runway=runway))
                    self.assertFalse(d["transition"]["release_eligible"])
                    group.append(d)
                    card = dict(d, acf=acf, status="diagnostic_only", pilot_variant=True, before={},
                                after={t.takeoff.REFS["pump"]: 1}, initial_pump=1, limits_pct=t.takeoff.LIMITS,
                                pilot=dict(original, climb_pitch=args.climb_pitch))
                    t.validate(card, acf, index, profile)
                    for bad in (dict(pilot_variant=False), dict(pilot=original), dict(status="pass"),
                                dict(transition=dict(d["transition"], pilot_sha256="bad"))):
                        with self.assertRaises(ValueError):
                            t.validate(copy.deepcopy(card) | bad, acf, index, profile)
            self.assertEqual([k for k in group[0] if group[1][k] != group[0][k]], ["transition"])

    def test_no_ordinary_aircraft(self):
        args = Namespace(profile="speed", case=2, version=138,
                         acf=sorted(t.TRIALS)[0].replace("/q138", "/r138"))
        with self.assertRaises(ValueError):
            t.capture(args)

    def test_pair_on_case_and_order(self):
        def session(reverse):
            rows = []
            for number, (index, profile) in enumerate(t.schedule(reverse)):
                field, runway, weight, _ = t.CASES[index-1]
                speed = int(profile == "speed")
                errors = dict(roll_ft=6., total_ft=2.)
                rows.append(dict(name=str(number), field=field, runway=runway, weight_lb=weight,
                                 aircraft="q138u", trace_sha256=str((number, reverse)), case=index,
                                 profile=profile, pitch_drop_deg=index+speed, pilot_variant=True,
                                 distances=t.runway_gate.distance.compare(errors), error_pct=errors,
                                 distance_limits_pct=t.takeoff.LIMITS, count_returns=speed,
                                 failed_checks=["frame wheel recontact"] if speed else [],
                                 measured=dict(liftoff_kias=70., crossing_kias=76.,
                                               roll_ft=1500.+speed, total_ft=2500.-speed)))
            return dict(reverse=reverse, release_eligible=False, session=str(reverse),
                        log_sha256=str(reverse), rows=rows)
        a, b = session(False), session(True)
        result = t.paired(a, b)
        self.assertEqual(result["summaries"]["speed"]["totals"]["returns"], 28)
        self.assertEqual(result["summaries"]["clock"]["totals"]["newly_clear"], 28)
        self.assertEqual(result["paired_medians"][2600]["drop_deg"], 1.)
        self.assertEqual(result["paired_medians"][3150]["total_ft"], -1.)
        self.assertFalse(result["release_eligible"])
        with self.assertRaises(ValueError):
            t.paired(a, a)
        b["rows"][0]["trace_sha256"] = a["rows"][1]["trace_sha256"]
        with self.assertRaises(ValueError):
            t.paired(a, b)


if __name__ == "__main__":
    unittest.main()
