"""Static blockage observability, flight conditions and cleanup."""
from argparse import Namespace
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import static_motion as sm
from test_attitude_card import fake


def example(direction, reference=False, cycle=False, calibrated=False):
    card = fake(2600, "fwd")
    a = card["args"]
    a.update(direction=direction, reference=reference, cycle_source=cycle, calibrated_alternate=calibrated)
    card.update(request=sm.request(Namespace(**a)), sample_refs=sm.REFS,
                source_before=dict(sm.ORIGINAL), source_after=dict(sm.ORIGINAL), source_errors=[])
    t, vy, i = sm.t, sm.RATES[direction]*.00508, 0
    rows = card["trace"] = [dict(card["trace"][0], phase="settle", blockage=0, alternate=0)]
    first = rows[0]
    for key, (length, fail, alt) in sm.profile(reference, cycle).items():
        for _ in range(int(length*10)):
            i += 1
            now = i/10
            z = 1097.+vy*now
            p = 88600.-11.*(z-1097.)
            cas = sm.m.stalls.kcas(61., p, 337.)
            owned = int(not fail or (calibrated and alt))
            indicated = t.interpolate(sm.sc.CHARTS[alt], cas) if owned else cas
            sensed = 3650. if fail and not alt else z/.3048
            rows.append(dict(first, phase=key, time=now, running_s=now+10, wall_s=now+20, bank=0., pitch=1.,
                             kias=indicated, kcas=cas, alt_ft=z/.3048, elevation_m=z, local_y=z,
                             local_x=now*61., local_vx=61., local_vy=vy, local_vz=0., tas_mps=61.,
                             fpm=vy/.00508, pressure=p, sound=337., ground=0, replay=0, blockage=fail,
                             alternate=alt, ias_active=owned, ias_override=owned,
                             field_kias=indicated, field_kcas=cas, copilot=indicated, standby=indicated,
                             indicated_ft=sensed, copilot_ft=z/.3048, standby_ft=z/.3048, vsi=0., vsi_right=vy/.00508))
    return card


class StaticMotion(unittest.TestCase):
    def test_alternate_with_a_blocked_source_and_repeated_selection(self):
        for direction in sm.RATES:
            for reference in (True, False):
                data = example(direction, reference, True, True)
                report = sm.score(data)["phases"]
                self.assertAlmostEqual(report["alternate_recheck"]["max_error_kt"], 0.)
                if reference:
                    self.assertAlmostEqual(report["primary_recheck"]["max_error_kt"], 0.)
                else:
                    self.assertIsNone(report["primary_recheck"]["max_error_kt"])
                data["args"]["cycle_source"] = False
                with self.assertRaisesRegex(ValueError, "phase"):
                    sm.score(data)

    def test_reject_alternate_switch_ownership_or_indication_error(self):
        for calibrated in (True, False):
            data = example("climb", calibrated=calibrated)
            data["args"]["calibrated_alternate"] = not calibrated
            with self.assertRaisesRegex(ValueError, "source"):
                sm.score(data)
        for key, value in (("blockage", 0), ("alternate", .5), ("ias_override", 0),
                           ("kias", 0), ("standby", 139), ("field_kcas", 0)):
            with self.subTest(key=key):
                data = example("descent", cycle=True, calibrated=True)
                row = [s for s in data["trace"] if s["phase"] == "alternate_recheck"][-1]
                row[key] = value
                with self.assertRaisesRegex(ValueError, "source"):
                    sm.score(data)

    def test_control_requires_clear_ports_and_same_timing(self):
        data = example("descent", reference=True)
        ref = sm.score(data)
        self.assertTrue(ref["reference"])
        self.assertAlmostEqual(ref["phases"]["reference"]["max_error_kt"], 0.)
        self.assertAlmostEqual(ref["phases"]["alternate_reference"]["max_error_kt"], 0.)
        data["args"]["reference"] = False
        with self.assertRaisesRegex(ValueError, "phase"):
            sm.score(data)

    def test_score_tracks_independent_altitude_and_three_gauges(self):
        for direction in sm.RATES:
            data = sm.score(example(direction))
            self.assertTrue(data["clock"]["verified"])
            y = data["phases"]["blocked"]["change"]
            self.assertAlmostEqual(y["indicated_ft"], 0.)
            self.assertGreater(abs(y["alt_ft"]), 80.)
            self.assertAlmostEqual(y["copilot_ft"], y["alt_ft"])
            self.assertLess(y["alt_ft"]*y["pressure"], 0.)
            self.assertAlmostEqual(data["phases"]["restored"]["max_error_kt"], 0.)

    def test_rejects_wrong_sources_gaps_and_stale_instruments(self):
        for key, bad in (("alternate", 1), ("ias_override", 0), ("indicated_ft", float("nan")),
                         ("time", -1), ("coupled", 0), ("kcas", 111.5), ("kias", 131.)):
            with self.subTest(key=key):
                data = example("climb")
                data["trace"][-8][key] = bad
                with self.assertRaises(ValueError):
                    sm.score(data)
        data = example("descent")
        data["source_after"][sm.sc.FAIL] = 6
        with self.assertRaises(ValueError):
            sm.score(data)

    def test_recover_both_controls_even_after_api_errors(self):
        api = Mock()
        api.get_scalar.side_effect = [RuntimeError("lost acknowledgement"), 0., 1., 0.]
        log = {}
        sm.restore(api, log)
        self.assertEqual(log["source_errors"], [])
        self.assertEqual([c.args for c in api.set_dataref.call_args_list], list(sm.ORIGINAL.items()))
        api.get_scalar.side_effect = [6.]*4+[1., 0.]
        with self.assertRaisesRegex(RuntimeError, "cleanup"):
            sm.restore(api, log)
        self.assertEqual(log["source_errors"], [sm.sc.FAIL])
        self.assertEqual(api.set_dataref.call_args.args, (sm.sc.SWITCH, 0))

    def test_failed_indications_do_not_steer_the_pilot(self):
        loop, api = Mock(), Mock()
        for ias, fpm in ((91, 0), (137, 900)):
            r = dict(example("climb")["trace"][100], kias=ias, fpm=fpm, P=0., beta=0.)
            loop.next.return_value = r, .05
            sm.guide(api, loop, sm.m.Pilot(), "blocked", 360.)
            self.assertEqual(r["kias"], ias)
            self.assertEqual(r["fpm"], fpm)
        calls = api.set_dataref.call_args_list
        self.assertEqual(len(calls), 8)
        self.assertEqual(calls[:4], calls[4:])


if __name__ == "__main__":
    unittest.main()
