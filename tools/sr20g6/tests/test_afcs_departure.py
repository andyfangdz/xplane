"""Observer invariants for TO selections and separate pilot-axis control."""
import argparse
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_departure as card
import takeoff


class Departures(unittest.TestCase):
    def configure(self):
        args = argparse.Namespace(acf="Aircraft/SR20 G6 Field Trials/u139e/SR20_G6.acf",
                                  mode="heading", version=139)
        return args, card.configure(args)

    def test_reject_retained_direct_even_with_invalid_course_flags(self):
        api = Mock()
        v = dict(source=2, gps_dest=-1, gps_flag=0, hsi_flag=0)
        with patch.object(card.a.wb, "nav_id", return_value=""):
            card.park.empty_course(api, v)
            for k in v:
                with self.subTest(key=k), self.assertRaises(RuntimeError):
                    card.park.empty_course(api, dict(v, **{k: 1}))
        with patch.object(card.a.wb, "nav_id", return_value="KLAX"), self.assertRaises(RuntimeError):
            card.park.empty_course(api, v)

    def test_compare_two_loads_and_three_independent_climb_targets(self):
        for weight in (2600, 3150):
            for speed in (87, 92, 96):
                args, _ = self.configure()
                args.climb_kias, args.weight = speed, weight
                log = card.configure(args)
                self.assertEqual((log["climb_kias"], log["weight_lb"]), (speed, weight))
                self.assertEqual(args.cg, "aft" if weight == 3150 else "fwd")
        args.climb_kias = 72
        with self.assertRaises(RuntimeError):
            card.configure(args)

    def test_light_entry_is_not_the_runway_pilot(self):
        args, _ = self.configure()
        args.light_entry = True
        with self.assertRaises(RuntimeError):
            card.configure(args)
        args.weight = 2600
        card.configure(args)
        self.assertEqual((args.rotate_kias, args.feed, args.climb_pitch), (64.5, .45, 7.8))
        self.assertEqual(card.runway.pilot_settings(2600, "later")["rotate_kias"], 63.25)

    def make_log(self):
        args, log = self.configure()
        s = dict.fromkeys(log["trace_refs"], 0.)
        s.update(dict.fromkeys(card.HEALTH, 1.))
        s.update(version=139, state=4, flight_director_mode=1, heading_mode=10, vertical_mode=10,
                 lock_pitch=1, lock_roll=1, lock_heading=1, target=7., kias=87.)
        samples = [dict(s, height_ft=ft-3., y_agl=ft*.3048, time=i*.11)
                   for i, ft in enumerate((390., 399., 401., 410., 530.))]
        samples[-1]["heading_mode"] = 1
        log.update(trace=samples[:1], departure=samples[1:], restore_errors=[], cleanup_errors=[])
        return log

    def paired(self):
        def sample(agl, t):
            s = dict.fromkeys(card.EXTRA | card.park.TO_REFS, 0.)
            s.update(dict.fromkeys(card.HEALTH, 1.))
            s.update(version=139, state=4, flight_director_mode=1, heading_mode=10, vertical_mode=10,
                     lock=0, lock_pitch=1, lock_roll=1, lock_heading=1, target=7., kias=95.,
                     altitude_hold_armed=1, alt_status=1, lamp_fd=1., heading_dial_deg_mag_pilot=225.,
                     altitude_dial_ft=3000., time=t, y_agl=agl*.3048, height_ft=agl-1.,
                     afcs_to_flc=1, lateral=2, vertical=2, bug_kias=120.)
            s[card.d.PITCH] = 7.
            if agl > 400.:
                s.update(afcs_to_flc=0, afcs_to_requests=1, afcs_to_agl_ft=400.3, afcs_to_kias=95.,
                         speed_status=2, lamp_flc=1., vertical_mode=5, vertical=0,
                         heading_mode=1, heading_status=2, lamp_hdg=1., lateral=0, bug_kias=95.)
            return s
        return dict(mode="pair", selections={"toga": sample(1., 1.)}, trace=[sample(10., 2.)],
                    departure=[sample(x, 20.+(x-380)/15.) for x in range(290, 531, 2)],
                    cleanup_errors=[], restore_errors=[])

    def test_both_axes_change_once_and_only_at_the_crossing(self):
        result = card.assess(self.paired())
        self.assertEqual(result["request_ft"], 400.3)
        for pos, values in [(0, {"vertical_mode": 5}), (-1, {"bug_kias": 120}),
                            (-1, {"afcs_to_agl_ft": 399}), (-1, {"afcs_to_requests": 2}),
                            (17, {"servos": 1}), (7, {"lamp_flc": 1}), (-1, {"heading_mode": 10}),
                            (-3, {"afcs_to_flc": 1}), (-3, {"afcs_to_aborted": 1})]:
            log = self.paired()
            log["departure"][pos].update(values)
            with self.subTest(at=pos, change=values), self.assertRaises(RuntimeError):
                card.assess(log)

    def test_crossing_bracket_uses_agl_not_distance_from_runway(self):
        log = self.make_log()
        result = card.observe(log)
        self.assertEqual([s["agl"] for s in result["bracket"]], [399., 401.])
        self.assertEqual([s["heading_mode"] for s in result["history"]], [10, 1])
        for s in log["departure"]:
            s["y_agl"] = 115.
        with self.assertRaisesRegex(RuntimeError, "AGL"):
            card.observe(log)

    def test_instrument_ownership_and_readiness(self):
        for k in (*card.CLEAN, *card.HEALTH, "lock", "lock_roll", "lock_heading", "lock_pitch", "state"):
            log = self.make_log()
            s = log["departure"][-2]
            s[k] = 0 if s[k] else 1
            with self.subTest(k=k), self.assertRaises(RuntimeError):
                card.observe(log)

    @staticmethod
    def controls(failure=None):
        vals = dict.fromkeys([*takeoff.REFS.values(), *card.c.FOREIGN, *card.c.POWER, card.t.PAUSED], 0)
        vals[card.t.PAUSED] = 1
        api = Mock()
        api.get_batch.side_effect = lambda names: {k: vals[k] for k in names}
        api.get_scalar.side_effect = vals.__getitem__

        def set_ref(name, value):
            if name == failure and value == 1:
                raise RuntimeError("Cannot acquire")
            vals[name] = value
        api.set_dataref.side_effect = set_ref
        return api, vals

    def test_independent_control_locks_release_after_an_error(self):
        for fail in (None, *takeoff.AXIS_LOCKS.values()):
            args, log = self.configure()
            api, vals = self.controls(fail)

            def stop(*_):
                for r in takeoff.AXIS_LOCKS.values():
                    self.assertEqual(vals[r], 1)
                self.assertFalse(vals[card.c.LOCK])
                raise RuntimeError("Could not fly")

            with patch.object(card.t, "load"), patch.object(card.t, "pause"):
                with self.assertRaisesRegex(RuntimeError, "Cannot acquire" if fail else "Could not fly"):
                    takeoff.controlled(api, args, log, stop, None, None, axis_controls=True)
            self.assertTrue(all(not vals[r] for r in takeoff.AXIS_LOCKS.values()))
            self.assertFalse(log["restore_errors"])
            self.assertNotIn(card.c.LOCK, [call.args[0] for call in api.set_dataref.call_args_list])

    def test_preexisting_control_prevents_acquisition(self):
        for ref in (card.c.LOCK, *card.c.FOREIGN):
            args, log = self.configure()
            api, vals = self.controls()
            vals[ref] = 1
            with patch.object(card.t, "load"), self.assertRaisesRegex(RuntimeError, "Conflicting"):
                takeoff.controlled(api, args, log, None, None, None, axis_controls=True)
            api.set_dataref.assert_not_called()


if __name__ == "__main__":
    unittest.main()
