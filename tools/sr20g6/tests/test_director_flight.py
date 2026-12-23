"""The flight-director test must retain an actual transition and a clean release."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import director_flight as d


def fixture(mode):
    args = SimpleNamespace(mode=mode, version=138, acf=sorted(d.TRIALS)[-1])
    log = d.configure(args)
    first = dict.fromkeys(d.EXTRA, 0.)
    first.update(version=138, active=1, enabled=1, aircraft_match=1, running=1, avionics=1,
                 autopilot_has_power=1, ground_rate=1, sim_rate=1, lock=1, wheels=3,
                 fpm=-450., flaps=1., alt_ft=6000., kias=81., throttle=.3)
    ground = mode == "takeoff"
    before = dict(first, altitude_dial_ft=3000. if ground else 9000.)
    active = dict(before, lateral=2, vertical=2, flight_director_mode=1, altitude_hold_armed=1,
                  target=7., flight_director_pitch_deg=7., fpm=500., throttle=1.)
    rows = [dict(active, time=i/10, phase=mode, height_ft=i/5, wheels=3 if i<160 else 0,
                 alt_ft=6000.+i/2, flaps=.5 if ground or 20<=i<=160 else float(i<20))
            for i in range(1, 321)]
    log.update(acf=args.acf, commands=[d.g.TOGA, d.g.OFF], restore_errors=[], cleanup_errors=[],
               after={d.t.PAUSED: 1}, after_toga=dict(first, target=13. if ground else 10.),
               before_toga=before, entry=first, trace=rows, clean=rows[149], half=rows[9])
    if ground:
        log["trace"][-1].update(elevation_m=75.)
        log["departure"] = [dict(active, time=32.+i/10, height_ft=64.+i, wheels=0, warning=0, kias=88.,
                                 flaps=.5 if i<80 else 0., elevation_m=75.+i*.3048, bug_kias=0.)
                            for i in range(1, 471)]
        log["flaps_up"] = log["departure"][11]
    return args, log


class FlightTests(unittest.TestCase):
    def test_no_main_or_old_variant(self):
        for acf in ("Aircraft/SR20 G6 Field Edition/SR20_G6.acf", "Aircraft/SR20 G6 Field Trials/r138t/SR20_G6.acf"):
            with self.assertRaises(ValueError):
                d.configure(SimpleNamespace(acf=acf, version=138, mode="go"))

    def test_collect_indications_independently(self):
        for mode in ("takeoff", "go"):
            _, log = fixture(mode)
            self.assertEqual(d.review(log)["targets"], [7.])
            log["trace"][200]["target"] = 10.
            log["trace"][200]["altitude_hold_armed"] = 0
            result = d.review(log)
            self.assertEqual(result["targets"], [7., 10.])
            self.assertEqual(result["arm"], [0, 1])

    def test_lost_mode_and_overrides(self):
        for key, value in (("servos", 1), ("lateral", 0), ("vertical", 0), ("flight_director_mode", 2),
                           ("override_autopilot", 1), ("target", float("nan")), ("sim_rate", 2),
                           ("altitude_dial_ft", 7600), ("lock", 0), ("replay", 1), ("time", 14.1)):
            with self.subTest(key=key):
                _, log = fixture("go")
                log["trace"][200][key] = value
                with self.assertRaises(ValueError):
                    d.review(log)

    def test_missing_crossing_or_cleanup(self):
        for mode, key, value in (("takeoff", "wheels", 1), ("takeoff", "height_ft", 49.),
                                 ("go", "flaps", .3), ("go", "fpm", -10)):
            _, log = fixture(mode)
            log["trace"][-1][key] = value
            with self.assertRaises(ValueError):
                d.review(log)
        _, log = fixture("go")
        log["clean"]["alt_ft"] = 6049.
        with self.assertRaises(ValueError):
            d.review(log)

    def test_measure_automatic_transition_and_reject_incomplete_climb(self):
        _, log = fixture("takeoff")
        self.assertEqual(d.review(log)["departure"]["boundary"]["height_ft"], 400.)
        for s in log["departure"]:
            if s["height_ft"] >= 400.:
                s.update(vertical_mode=5, vertical=0, target=13., bug_kias=88.)
        result = d.review(log)["departure"]
        self.assertEqual(len(result["changes"]), 2)
        self.assertEqual(result["changes"][-1]["agl"], 400.)
        self.assertEqual(result["after"]["vertical_mode"], 5)
        log["departure"].pop(300)
        log["departure"] = log["departure"][:-75]
        with self.assertRaises(ValueError):
            d.review(log)

    def test_must_restore(self):
        for key, value in (("vertical", 2), ("flight_director_mode", 1), ("altitude_dial_ft", 3000.)):
            _, log = fixture("takeoff")
            log["after_toga"][key] = value
            with self.assertRaises(ValueError):
                d.review(log)

    def test_release_on_flight_error(self):
        args, log = fixture("go")
        api = Mock()
        with patch.object(d.g.e, "Card"), patch.object(d.time, "sleep"), \
                patch.object(d, "snapshot", side_effect=(log["before_toga"], log["after_toga"])):
            with self.assertRaisesRegex(RuntimeError, "exercise stopped"):
                with d.selection(api, log, args, log["entry"]):
                    raise RuntimeError("exercise stopped")
        self.assertEqual([c.args[0] for c in api.command.call_args_list], [d.g.TOGA, d.g.OFF])
        self.assertEqual([c.args for c in api.set_dataref.call_args_list], [(d.g.DIAL, 9000.), (d.g.DIAL, 0.)])

    def test_do_not_enter_in_mode(self):
        args, log = fixture("takeoff")
        api = Mock()
        with patch.object(d.g.e, "Card"):
            with self.assertRaises(ValueError):
                with d.selection(api, log, args, dict(log["entry"], vertical=2)):
                    self.fail("entered active mode")
        api.command.assert_not_called()
        api.set_dataref.assert_not_called()


if __name__ == "__main__":
    unittest.main()
