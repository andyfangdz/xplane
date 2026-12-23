"""Independent inputs and fail-safe restoration for mixture_response."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mixture_response as curve


def entry():
    return dict(dict.fromkeys(curve.REFS, 0.), rate=1., speed=1., shaft_pct=66., oil_f=160., throttle=.8,
                mixture=.55, kias=130., rpm=2500., time=42., map_inhg=22.3, oat_c=3.1,
                pa_ft=6000., gph=11., native_f=[1380.]*4, egt_f=[1380.]*4, cht_f=[330.]*4)


class Thermal(unittest.TestCase):
    def test_ramp_and_return(self):
        for span in (15, 30, 60):
            rows = [curve.command(.55, i*.2, span) for i in range(int((52+1.5*span)*5)+1)]
            self.assertEqual(rows[0], ("entry", .55))
            self.assertEqual(rows[-1], ("return", .55))
            for k, sign in (("decrease", -1), ("increase", 1)):
                v = [x for label, x in rows if label == k]
                self.assertGreater(len(v), 30)
                self.assertTrue(all((b-a)*sign > 0 for a, b in zip(v, v[1:])))
            self.assertAlmostEqual(max(x for _, x in rows), .55*1.17)
            self.assertAlmostEqual(min(x for _, x in rows), .55*.905)
        for parameters in ((.3, 0, 30), (.55, -1, 30), (.55, 1, 300)):
            with self.assertRaises(ValueError):
                curve.command(*parameters)

    def test_extended_uses_the_same_lean_limit_at_the_reference_point(self):
        for seconds in (15, 30, 60):
            for entry in (.48, .55):
                self.assertEqual(curve.command(entry, seconds+18., seconds, True), ("lean", .445))
                self.assertEqual(curve.command(entry, 50.+1.5*seconds, seconds, True), ("return", entry))
        for entry in (.43, .57):
            with self.assertRaises(ValueError):
                curve.command(entry, 18., 30, True)

    def test_stopped_clock_only_when_pause_confirmed(self):
        a = dict(entry(), speed=0., paused=1.)
        curve.validate(a, 6000, 22.3, paused=True)
        for paused, sample in ((False, a), (True, dict(a, paused=0.)), (True, dict(a, speed=2.)),
                               (False, dict(a, paused=0.)), (True, dict(a, rate=2.))):
            with self.assertRaises(RuntimeError):
                curve.validate(sample, 6000, 22.3, paused=paused)

    def test_governed_does_not_prove_the_combustion_is_steady(self):
        self.assertTrue(curve.steady_power(66., 62.))
        for start, power in ((66., 49.), (66., 87.), (0., 0.), (99., 95.), (65., float('nan'))):
            self.assertFalse(curve.steady_power(start, power))

    def test_readback_guard(self):
        s = entry()
        curve.validate(s, 6000, 22.3)
        for k, v in [("rate", 2), ("joystick", 1), ("replay", 1), ("autopilot", 1),
                     ("mixture_override", 1), ("fpm", float("nan")), ("power_loss", .01),
                     ("rpm", 2390), ("oat_c", -30), ("gph", 0), ("oil_f", 250),
                     ("native_f", [1200.]*3), ("egt_f", [1700.]*4), ("cht_f", [435.]*4)]:
            with self.assertRaises(RuntimeError):
                curve.validate({**s, k: v}, 6000, 22.3)

    def test_lost_flight_restores_setting_and_pause(self):
        s = entry()
        args = SimpleNamespace(acf="test", map=22.3, seconds=15)
        log = {"trace": []}
        api = Mock()
        samples = [s, *[dict(s, time=s["time"]+.5*i) for i in range(1, 9)],
                   RuntimeError("entry lost"), s]
        with (patch.object(curve.engine, "verify_aircraft"), patch.object(curve.time, "sleep"),
              patch.object(curve.t, "pause") as pause, patch.object(curve, "sample", side_effect=samples)):
            with self.assertRaisesRegex(RuntimeError, "entry lost"):
                curve.run(api, args, log)
        pause.assert_called_with(api, True, 8)
        self.assertEqual(api.set_dataref.call_count, 2)
        api.set_dataref.assert_called_with(curve.t.MIXTURE, s["mixture"])
        self.assertEqual(s, log["restored"])
