"""An electrical trim input needs actual movement and current on the same trace."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import trim_flight as f


def sample(t=0., trim=.16, amps=0.):
    return dict(time=t, wall_s=t, matched=1, ready=1, coupled=1, conflict=0, fault_pitch=0,
                open_pitch=0, trim=trim, pitch_time=10., amps_pitch=amps, interruptions=0,
                phase="approach", Q=0., kias=80., flaps=1.)


def stroke(rate=.1):
    rows = [sample(i/20, .16-rate*max(0., min((i-4)/20, 1.)), .98 if 4 < i <= 24 else 0.)
            for i in range(40)]
    rows[4].update(pulse=-1, duration_s=1., stick_request=-.12)
    return rows


class Rocker(unittest.TestCase):
    def test_maintain_surface_position_including_changes_of_sign(self):
        def angle(u, r):
            return u+(1-abs(u))*r*(.68 if r >= 0 else .70)
        for u in (-.15, -.001, .11):
            for a in (-.2, 0., .2):
                for b in (-.1, 0., .1):
                    self.assertAlmostEqual(angle(f.relaxed(u, a, b), b), angle(u, a))

    def test_command_is_electric_and_nonoverlapping(self):
        commands = []

        class API:
            def command(self, name, seconds):
                commands.append((name, seconds))

        r = f.Rocker(API())
        p = f.m.Pilot(.1)
        with patch.object(f.time, "monotonic", return_value=3.):
            self.assertTrue(r.update(p, sample()))
            self.assertTrue(r.update(p, sample(2.5)))
            self.assertTrue(r.update(p, sample(2.6, .17, .98)))
            self.assertLess(p.elevator, .1)
            self.assertEqual(len(commands), 1)
            self.assertEqual(commands[0][0], "sim/flight_controls/pitch_trim_up_elec")
            self.assertAlmostEqual(commands[0][1], .85)
        with self.assertRaises(RuntimeError):
            r.update(p, sample(4.) | dict(open_pitch=1))
        with self.assertRaises(RuntimeError):
            r.update(p, sample(4.) | dict(interruptions=1))

    def test_measured_slope_is_independent_of_requested_duration(self):
        for rate in (.05, .1):
            pulse, = f.presses(stroke(rate))
            self.assertAlmostEqual(pulse["rate"], rate)
            self.assertAlmostEqual(pulse["delta"], -rate)
            self.assertEqual(pulse["direction"], -1)
        self.assertEqual(f.presses([sample(t=i/10) for i in range(6)]), [])

    def test_detects_uncommanded_motion_reversal_overlap_and_motor_loss(self):
        for i, updates in ((2, dict(trim=.159)), (11, dict(trim=.22)), (33, dict(trim=.058)),
                           (16, dict(amps_pitch=0)), (4, dict(stick_request=.2)),
                           (14, dict(pulse=1, duration_s=.3, stick_request=.07))):
            with self.subTest(i=i), self.assertRaises(ValueError):
                rows = stroke()
                rows[i].update(updates)
                f.presses(rows)
