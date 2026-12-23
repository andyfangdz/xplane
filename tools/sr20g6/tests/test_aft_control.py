"""Full elevator tests keep a stopped approach separate from a detected break."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aft_control as aft


def sample(t, bank=0., **extra):
    return dict(time=t, bank=bank, pitch=3., P=0., Q=0., R=0., beta=0., fpm=-900., pa_ft=5100.,
                g=1., elevator=1., elev_deg=-25., elev_right_deg=-25., aileron=0., rudder=0.) | extra


def make(event, side, attitudes):
    pilot = aft.Task(event, side, 0.)
    s = sample(0.)
    rows = []
    for i, bank in enumerate(attitudes, 1):
        roll, yaw = pilot.step(s, .1)
        s = sample(i/10., bank, aileron=roll, rudder=yaw, phase=pilot.phase)
        rows.append(s)
    return [sample(-.1), sample(0.)], rows


class ElevatorStop(unittest.TestCase):
    def test_neutral_release_is_a_separate_powered_diagnostic(self):
        self.assertEqual(aft.release_axis({}, 1.), .2)
        a = dict(power=1., first=0, neutral_unload=True)
        self.assertEqual(aft.release_axis(a, 1.), 0.)
        with self.assertRaises(ValueError):
            aft.release_axis(dict(a, power=0.), 1.)

    def test_more_travel_preserves_slew_and_time_limits(self):
        for side in (-1, 1):
            capped = aft.Task("elevator_limit", side, 0.)
            wide = aft.Task("elevator_limit", side, 0., True)
            s = sample(.1, bank=-side*15, aileron=side*.5)
            self.assertAlmostEqual(capped.step(s, .05)[0], side*.50)
            self.assertAlmostEqual(wide.step(s, .05)[0], side*.55)
            s.update(time=1., aileron=side*.98)
            self.assertAlmostEqual(wide.step(s, .05)[0], side)
            self.assertIsNone(wide.step(sample(7.01), .05))
            self.assertEqual(wide.failure, "bank not reached")
        with self.assertRaises(ValueError):
            aft.Task("break", 0, 0., True)

    def test_input_history_is_verified_through_first_reattachment(self):
        release = sample(0., alpha=18.)
        before = sample(.1, elevator=.2, beta=12., stalled=.03, alpha=13.)
        edge = sample(.2, elevator=.2, rudder=-.5, beta=-2., stalled=.01, alpha=15.)
        clear = sample(.3, elevator=.2, rudder=.1, stalled=0., alpha=14.99)
        rows = [before, edge, clear, sample(.4, aileron=.3)]
        self.assertIs(aft.verify_unload({}, release, rows), clear)
        with self.assertRaisesRegex(ValueError, "reattachment"):
            aft.verify_unload({}, release, rows[:2])
        for i in range(3):
            for change in (dict(elevator=0.), dict(aileron=-.01), dict(rudder=.04),
                           dict(elevator=float("nan"))):
                with self.subTest(i=i, change=change), self.assertRaisesRegex(ValueError, "unload"):
                    aft.verify_unload({}, release, rows[:i]+[dict(rows[i], **change)]+rows[i+1:])

    def test_both_directions_at_all_stop_cases(self):
        keys = set(aft.cases())
        self.assertEqual(len(keys), 28)
        for weight, cg, flaps, power, first in keys:
            if first:
                self.assertEqual(power, 0.)
                self.assertIn((weight, cg, flaps, power, -first), keys)
            aft.m.loading(weight, cg)

    def test_crossover_must_reach_both_banks_and_hold_both_hinges(self):
        for side in (-1, 1):
            event = "elevator_limit"
            entry, rows = make(event, side, [side*v for v in (5, 14.9, 15.1, 16, 4, -7, -14.99, -15)])
            task = aft.replay(event, side, entry, rows)
            self.assertAlmostEqual(task.crossed, .3)
            self.assertIsNone(task.failure)
            with self.assertRaisesRegex(ValueError, "Early"):
                aft.replay(event, side, entry, rows[:-1])
            with self.assertRaisesRegex(ValueError, "replay"):
                aft.replay(event, side, entry, [dict(r, rudder=.6) for r in rows])
            task = aft.replay(event, side, entry, [*rows[:-1], dict(rows[-1], elev_right_deg=-24.5)])
            self.assertEqual(task.failure, "lost elevator stop")

    def test_break_requires_full_travel_for_two_seconds(self):
        entry, rows = make("break", 0, [0.]*20)
        task = aft.replay("break", 0, entry, rows)
        self.assertIsNone(task.failure)
        self.assertEqual(task.full_since, 0.)
        with self.assertRaisesRegex(ValueError, "Early"):
            aft.replay("break", 0, entry, rows[:-1])
        absent = aft.Task("break", 0, 0)
        absent.step(sample(0., elevator=.8), .06)
        self.assertIsNone(absent.full_since)
        absent.step(sample(.1), .1)
        self.assertEqual(absent.full_since, .1)
        self.assertIsNotNone(absent.step(sample(2.0), .1))
        self.assertIsNone(absent.step(sample(2.1), .1))

    def test_bounded_command_and_abort_without_changing_case(self):
        for a, b in (("break", 1), ("elevator_limit", 0)):
            task = aft.Task(a, b, 0.)
            self.assertIsNone(task.step(sample(.01), .04))
            self.assertEqual(task.failure, "unexpected endpoint")
        task = aft.Task("elevator_limit", -1, 0.)
        self.assertAlmostEqual(task.step(sample(.01), .075)[0], -.075)
        self.assertIsNone(task.step(sample(7.01), .1))
        self.assertEqual(task.failure, "bank not reached")
        for row in (sample(.1, -26.), sample(.15, R=31.), sample(.15, fpm=-3800.), sample(.1, beta=15.)):
            task = aft.Task("break", 0, 0.)
            self.assertIsNone(task.step(row, .1))
            self.assertEqual(task.failure, "early unload")
