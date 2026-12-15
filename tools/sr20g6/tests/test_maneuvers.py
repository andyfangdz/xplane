"""Offline checks of the handling cards' references and pilot loops. No X-Plane required."""
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import maneuvers as m  # noqa: E402


def sample(**k):
    s = dict(bank=0., P=0., Q=0., R=0., g=1., fpm=0., kias=80., stalled=0., beta=0.)
    s.update(k)
    return s


class Maneuvers(unittest.TestCase):
    def test_poh_stall_by_bank(self):
        self.assertEqual(m.poh_stall(0, 0), dict(kias=71., kcas=69.))
        self.assertEqual(m.poh_stall(100, 30, "fwd"), dict(kias=65., kcas=64.))
        self.assertAlmostEqual(m.poh_stall(50, 37.5)["kias"], (68 + 74) / 2)
        with self.assertRaises(ValueError):
            m.poh_stall(0, 70)

    def test_break_needs_flow_separation_and_a_symptom(self):
        self.assertFalse(m.broke(sample(Q=-8.), 1., 0.))
        self.assertTrue(m.broke(sample(stalled=.2, Q=-8.), 1., 0.))
        self.assertTrue(m.broke(sample(stalled=.2, bank=44.), 1.41, 30.))
        self.assertFalse(m.broke(sample(stalled=.2, bank=30., g=1.38), 1.41, 30.))

    def test_slip_reversal_counts_bank_and_aileron(self):
        def step(beta, bank, aileron, heading_error=0.):
            return dict(beta=beta, bank=bank, aileron=aileron, heading_error=heading_error)
        good = [step(0, 0, 0), step(3, -2, .1), step(6, -4, .2), step(9, -6, .3), step(12, -8, .45)]
        self.assertTrue(m.slip_without_reversal(good))
        # Sideslip still grows, but bank and aileron reverse at full rudder
        # and the heading runs off (SR20FE_SQ2 slip-f0 on the capped pilot).
        bad = good[:4] + [step(13, 14, -.6, 22.)]
        self.assertFalse(m.slip_without_reversal(bad))
        self.assertFalse(m.slip_without_reversal(good[:4] + [step(13, -9, .1)]))
        # Heading drift alone (the pilot's proportional heading hold) is not a reversal.
        self.assertTrue(m.slip_without_reversal(good[:4] + [step(12, -8, .45, 8.7)]))
    def test_trim_phase_writes_its_summary(self):
        class Api:
            def __init__(self):
                self.writes = []

            def set_dataref(self, name, value):
                self.writes.append((name, value))

        class Loop:
            def __init__(self):
                self.t = 0.

            def next(self, phase):
                self.t += .1
                return sample(time=self.t, kias=95., elevator=.1, pitch=3. + min(self.t, 1.), alt_ft=6000 + 10*self.t,
                              fpm=0.), .1

        api, log, out = Api(), {}, {}
        entry = sample(time=0., kias=95., elevator=.1, pitch=3., alt_ft=6000.)
        m.fixed_then_held(api, Loop(), m.Pilot(.1), log, out, "flaps_0_50", entry, 95., lambda s, e: .6)
        phase = log["summary"]["flaps_0_50"]
        self.assertAlmostEqual(phase["fixed_pitch_change_deg"], 1., places=6)
        self.assertTrue(phase["steady"])
        self.assertGreater(phase["altitude_gained_ft"], 0)
        self.assertTrue(api.writes)

    def test_free_response_holds_the_stick_and_reports_each_second(self):
        writes = []

        class Api:
            def set_dataref(self, name, value):
                writes.append((name, value))

        class Loop:
            def __init__(self, *_):
                self.t = 0.

            def next(self, phase):
                self.t += .1
                return sample(time=self.t, kias=100. - 2*self.t, pitch=4. + 3*self.t, pa_ft=6000. + 5*self.t,
                              flaps=min(1., .5 + self.t/4)), .1

        entry = sample(time=0., kias=100., pitch=4., pa_ft=6000., elevator=.07, throttle=.4)
        args = SimpleNamespace(kias=100., start_flaps=50, flaps=100, seconds=5., cg="mid")
        log = {}
        with patch.object(m, "Loop", Loop), patch.object(m, "stabilize", lambda *_: None), \
                patch.object(m, "settle", lambda *_: entry):
            log["entries"] = []
            m.free(Api(), log, args)
        s = log["summary"]
        self.assertEqual(len(s["pitch_change_deg"]), 5)
        self.assertAlmostEqual(s["pitch_change_deg"][1], 6., delta=.4)
        self.assertAlmostEqual(s["speed_ratio"][3], .92, delta=.004)
        self.assertEqual(s["height_change_ft"][3], 20)
        self.assertEqual({v for n, v in writes if n == m.c.YOKE["pitch"]}, {.07})
        self.assertEqual({v for n, v in writes if n == m.t.THROTTLE}, {.4})

    def test_settle_waits_for_speed_height_and_throttle(self):
        """A point-mass speed model: the entry ends only near equilibrium."""
        class World:
            t, kias, throttle = 0., 104., .3

            def set_dataref(self, name, value):
                if name == m.t.THROTTLE:
                    self.throttle = value

            def next(self, phase):
                self.t += .05
                self.kias += .05*(6*(self.throttle - .52) - .05*(self.kias - 100.))
                return sample(time=self.t, kias=self.kias, throttle=self.throttle), .05

        world = World()
        s = m.settle(world, world, m.Pilot(0.), 100.)
        self.assertLess(abs(s["kias"] - 100.), 1.)
        self.assertLess(abs(s["throttle"] - .52), .03)

    def test_go_around_holds_the_stick_and_can_split_power_from_flaps(self):
        entry = sample(time=0., kias=80., pitch=1., fpm=-500., elevator=.1, throttle=.3, shaft_w=52900., moment_prop=-40.)

        class Loop:
            def __init__(self, *_):
                self.t = 0.

            def next(self, phase):
                self.t += .1
                return sample(time=self.t, kias=80., pitch=1. - self.t, fpm=-500., flaps=max(0., 1 - self.t/4),
                              shaft_w=150000., moment_aero=-100., moment_prop=-60.), .1

        for hold, lever in ((False, 1.), (True, .3)):
            writes, log = [], dict(entries=[])
            api = SimpleNamespace(set_dataref=lambda name, value: writes.append((name, value)))
            args = SimpleNamespace(kias=80., flaps=0, seconds=5., cg="mid", approach_power=33., hold_power=hold)
            with patch.object(m, "Loop", Loop), patch.object(m, "stabilize", lambda *_: None), \
                    patch.object(m, "approach", lambda *_: entry):
                m.go(api, log, args)
            self.assertEqual(len(log["summary"]["pitch_change_deg"]), 5)
            self.assertAlmostEqual(log["summary"]["pitch_change_deg"][3], -4., delta=.2)
            self.assertEqual({v for n, v in writes if n == m.c.YOKE["pitch"]}, {.1})
            self.assertEqual({v for n, v in writes if n == m.t.THROTTLE}, {lever})

    def test_free_response_needs_a_larger_flap_setting(self):
        for extra in (["--flaps", "50", "--start-flaps", "50"], ["--flaps", "100", "--kias", "120"]):
            with patch.object(sys, "argv", ["maneuvers.py", "free", "--port", "1", "--out", "unused", *extra]), \
                    patch.object(sys, "stderr", io.StringIO()), self.assertRaises(SystemExit):
                m.main()

    def test_pilot_outputs_are_bounded_and_signed(self):
        p = m.Pilot()
        self.assertGreater(p.bank(sample(bank=-10.), 0., .05), 0.)
        p = m.Pilot()
        fast = [p.speed(sample(kias=100.), 80., .05) for _ in range(40)][-1]
        p = m.Pilot()
        slow = [p.speed(sample(kias=60.), 80., .05) for _ in range(40)][-1]
        self.assertGreater(fast, slow)
        for _ in range(2000):
            out = p.level(sample(fpm=-5000.), .1)
        self.assertLessEqual(out, 1.)

    def test_stall_summary_from_a_synthetic_trace(self):
        def row(t, phase, **k):
            r = sample(time=t, phase=phase, hdg=200., alt_ft=6000., pitch=10., alpha=15., kcas=67.,
                       elevator=.6, stalled_l=.3, stalled_r=.2, stalled=.25)
            r.update(k)
            return r
        brk = row(10., "approach", kias=68.)
        trace = [row(10.5, "hold", bank=8.), row(11.5, "hold", bank=-4., hdg=203.),
                 row(12., "recovery", alt_ft=5920., stalled=0., kias=76.),
                 row(13., "recovery", alt_ft=5900., g=1.8, stalled=.2), row(15., "recovery", fpm=50.)]
        log = {"break": brk, "warning": row(3., "approach", kias=75.), "trace": [brk, *trace],
               "lowest": trace[3], "recovered": trace[4], "unloaded": trace[2]}
        args = type("A", (), dict(flaps=0, bank=0., power=0., weight=3150, cg="aft", pull=None,
                                  rate=1., aileron=0., hold=1.5))()
        m.analyze_stall(log, args)
        out = log["summary"]
        self.assertEqual(out["warning_margin_kias"], 7.)
        self.assertEqual(out["roll_excursion_deg"], 8.)
        self.assertEqual(out["yaw_excursion_deg"], 3.)
        self.assertEqual(out["altitude_loss_ft"], 100.)
        self.assertTrue(out["secondary_stall"])
        self.assertEqual(out["error_kias"], 68. - 71.)

    def test_wrap(self):
        self.assertEqual(m.wrap(350.), -10.)
        self.assertEqual(m.wrap(-190.), 170.)


if __name__ == "__main__":
    unittest.main()
