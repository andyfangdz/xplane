"""Input travel and spring position are distinct from measured force."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maneuver_checks import c, t
import trim_review as review


def sample(flaps=0, kias=95):
    a = dict(mode="balance", weight=3150, cg="mid", trim=.16, set=None, baseline=False,
             acf="SR20", version=138, kias=kias, flaps=flaps)
    trace = [dict(phase="entry", time=0.)]
    summary = {}
    for p, trim, stick in (("fixed", .16, -.04), ("centered", .1, 0.)):
        deg = review.expected({"pitch": stick}, {"pitch": trim})[0]
        phase = [dict(time=(len(trace)+i)/10, phase=p, elevator=stick, trim=trim, elev_deg=deg,
                      throttle_override=1, prop_override=1, running=1, throttle=.62,
                      kg=3150*t.KG, cg_offset_m=review.offset_m(3150, "mid"), flaps=flaps/100.,
                      bank=0., Q=0., pitch=2., alpha=4., fpm=0., g=1., stalled=0., kias=kias,
                      sim_rate=1, ground_rate=1, servos=0, lock=1, warning=0, paused=0, conflict=0,
                      active=1, coupled=1, version=138, pa_ft=6100., path_override=0, wind_mps=0.,
                      rpm=2500., thrust_n=1100., rho=1., tas_mps=50., wash_nm=0.) for i in range(52)]
        summary[p] = dict(**review.m.point_stats(phase), start=phase[0]["time"],
                          end=phase[-1]["time"], samples=len(phase))
        trace.extend(phase)
    return dict(status="observation_pending_log_review", acf="SR20", mode="balance", version=138,
                script_sha256="test", args=a, summary=summary, trace=trace, restore_errors=[],
                request={"data": {"aircraft": {"path": "SR20"}}}, stations=[335*t.KG, 295*t.KG, 0.],
                fuel=[168*t.KG, 168*t.KG], before={c.LOCK: 0}, after={c.LOCK: 0, t.PAUSED: 1})


class Steady(unittest.TestCase):
    def test_mixer_inverse_across_neutral_and_stops(self):
        for trim in (-1., -.46, -.2, 0., .16, .39, 1.):
            for axis in (-1., -.57, -.01, 0., .01, .6, 1.):
                angle = review.expected({"pitch": axis}, {"pitch": trim})[0]
                grip = review.grip_for_elevator(angle, trim)
                self.assertAlmostEqual(grip-review.spring(trim), axis, places=12)
        self.assertLess(review.grip_for_elevator(15., -.5), -1)
        self.assertGreater(review.grip_for_elevator(-25., .5), 1)
        for degrees, trim in ((-26., 0.), (16., 0.), (0., 1.1), (float("nan"), .2), (0., float("nan"))):
            with self.assertRaises(ValueError):
                review.grip_for_elevator(degrees, trim)

    def test_two_grip_contributions_recover_measured_difference(self):
        result = review.score(sample())
        fixed, centered = result["fixed"], result["centered"]
        change = result["constant_elevator_grip_change"]
        axis = fixed["grip_required"] + change - review.spring(centered["trim"])
        self.assertAlmostEqual(review.expected({"pitch": axis}, {"pitch": centered["trim"]})[0],
                               fixed["elev_deg"])
        self.assertGreater(result["constant_elevator_margin"], 0.)
        self.assertAlmostEqual(change+result["remaining_grip_change"], result["grip_change"])

    def test_spring_uses_the_profile_points(self):
        card = sample()
        row = review.score(card)
        self.assertAlmostEqual(row["fixed"]["grip_required"], .0981241-.04)
        self.assertAlmostEqual(row["centered"]["grip_required"], .068/1.068)
        self.assertAlmostEqual(review.spring(-.17), (review.spring(-.16)+review.spring(-.18))/2)
        self.assertEqual(row["centered"]["peak_surface_error_deg"], 0.)
        self.assertAlmostEqual(row["centered"]["equivalent_trim"], .1)
        self.assertEqual(row["centered"]["q_pa"], 1250.)
        self.assertGreater(row["grip_change"], 0.)

    def test_zero_arm_is_diagnostic_only(self):
        normal, off = sample(50), sample(50)
        off["args"]["set"] = [review.ARM+"=0"]
        off.update(settings_before={review.ARM: 1.1}, settings={review.ARM: 0.}, status="diagnostic_only")
        self.assertEqual(review.compare_arm(normal, off)["delta"]["centered"]["trim"], 0.)
        with self.assertRaises(ValueError):
            review.score(off)
        with self.assertRaises(ValueError):
            review.compare_arm(sample(100), off)
        off["trace"][3]["wash_nm"] = 20.
        with self.assertRaises(ValueError):
            review.compare_arm(normal, off)

    def test_flight_identity_and_coverage(self):
        cases = [(str(i), sample(f, k)) for i, (f, k) in enumerate(
            review.product((0, 50, 100), (85, 90, 95)))]
        self.assertFalse(review.evaluate(cases)["missing"])
        self.assertEqual(review.evaluate(cases[:-1])["missing"], [(100, 95)])
        with self.assertRaises(ValueError):
            review.evaluate(cases+cases[:1])
        cases[-1][1]["script_sha256"] = "different"
        with self.assertRaises(ValueError):
            review.evaluate(cases)

    def test_pressure_vs_airspeed(self):
        cards = []
        for flap, speed in review.product((0, 50, 100), (85, 90, 95)):
            card = sample(flap, speed)
            for row in card["trace"][1:]:
                # Half flaps have one extra knot at the same indicated speed.
                eas = speed + int(flap == 50)
                row.update(rho=1.225, tas_mps=eas*1852/3600,
                           pitch=6.-.2*(eas-90)-{0: 0., 50: 4., 100: 7.}[flap])
            for phase in ("fixed", "centered"):
                hold = [r for r in card["trace"] if r["phase"] == phase]
                card["summary"][phase].update(review.m.point_stats(hold))
            cards.append((str(len(cards)), card))
        result = review.pressure_comparison(cards)
        for values in result["phases"].values():
            self.assertAlmostEqual(values["indicated"]["half"], 4.2)
            self.assertAlmostEqual(values["pressure"]["half"], 4., delta=.01)
            self.assertAlmostEqual(values["pressure"]["full"], 7.)
        with self.assertRaises(ValueError):
            review.pressure_comparison(cards[1:])

    def test_interpolation_guard_and_reciprocal(self):
        points = [dict(q_pa=x, relative_deg=12./x) for x in (1., 2., 4.)]
        self.assertEqual(review.interpolate(points, "q_pa", 3.), 4.5)
        self.assertEqual(review.interpolate(points, "q_pa", 3., reciprocal=True), 4.)
        for data, target in [(points[:2], 1.), (points, 5.), (points[::-1], 2.)]:
            with self.assertRaises(ValueError):
                review.interpolate(data, "q_pa", target)

    def test_bad_setup_recording_and_summary(self):
        clean = sample()
        for key, value in (("lock", 0), ("prop_override", 0), ("sim_rate", 2), ("time", 0.),
                           ("elevator", .04), ("trim", -.04), ("warning", 1), ("phase", "entry")):
            card = deepcopy(clean)
            card["trace"][-4][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                review.score(card)
        for key, value in (("end", 0.), ("samples", 45), ("throttle", {})):
            card = deepcopy(clean)
            card["summary"]["fixed"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                review.score(card)
        clean["args"]["set"] = ["uncontrolled"]
        with self.assertRaises(ValueError):
            review.score(clean)
