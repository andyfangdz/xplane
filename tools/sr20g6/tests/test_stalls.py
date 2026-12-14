"""Offline detector, reference and measurement rejection tests."""
import argparse
import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stalls


class StallTests(unittest.TestCase):
    def test_pilot_kias_and_distinct_readback(self):
        api = Mock()
        refs = {**stalls.REFS, **stalls.INSTRUMENT_REFS}
        self.assertEqual(len(refs), len(set(refs.values())))
        values = dict.fromkeys(refs.values(), 0.)
        values.update({refs["lock"]: 1, refs["cockpit_kias"]: 71., refs["raw_kias"]: 62.,
                       refs["surfaces"]: [0.] * 8 + [-24.9, -25.] + [0.] * 38,
                       refs["cockpit_kcas"]: 61.9, refs["pressure"]: 101325.,
                       refs["sound"]: 340.294, refs["tas_mps"]: 69. * stalls.trial.MPS})
        api.get_batch.return_value = values
        s = stalls.read(api, {"sample_refs": refs, "trace": []}, "setup")
        self.assertEqual(s["kias"], 71.)
        self.assertEqual(s["raw_kias"], 62.)
        self.assertEqual(s["cockpit_kcas"], 61.9)
        self.assertAlmostEqual(s["kcas"], 69.)
        self.assertEqual((s["elevator_l_deg"], s["elevator_r_deg"]), (-24.9, -25.))
        values[refs["surfaces"]][8] = -25.3
        with self.assertRaisesRegex(RuntimeError, "physical travel"):
            stalls.read(api, {"sample_refs": refs, "trace": []}, "setup")

    def test_isentropic_cas_and_poh(self):
        self.assertAlmostEqual(stalls.kcas(70 * stalls.trial.MPS, 101325, 340.294), 70)
        self.assertAlmostEqual(stalls.kcas(36.59022, 81363.32, 333.2647), 65.09926, places=4)
        self.assertEqual([stalls.target("fwd", f)["kias"] for f in (0, 50, 100)], [71, 67, 62])
        self.assertEqual([stalls.target("aft", f)["kcas"] for f in (0, 50, 100)], [69, 61, 57])

    def test_station_moments(self):
        for cg in ("aft", "loaded"):
            front, rear = stalls.STATIONS[cg]
            weight = 2184 + 336 + front + rear
            self.assertEqual(weight, 3150)
            arm = (2184 * 141.68 + 336 * 154.9 + front * 143.5 + rear * 180) / weight
            self.assertLessEqual(arm, 148.1)
            self.assertAlmostEqual(stalls.FS[cg], arm, delta=.012)
        self.assertIsNone(stalls.target("loaded", 50)["kias"])
        self.assertIsNone(stalls.target("loaded", 50)["kcas"])

    def test_descent(self):
        self.assertEqual(stalls.trim_setting(".40"), .40)
        for setting in ("nan", "-.01", ".51"):
            with self.assertRaises(argparse.ArgumentTypeError):
                stalls.trim_setting(setting)
        self.assertEqual(stalls.aim_fpm(46., 0.), 0.)
        self.assertAlmostEqual(stalls.aim_fpm(46., 10.), -344.09449, places=4)
        self.assertAlmostEqual(stalls.aim_fpm(46., 1.), stalls.aim_fpm(46., 2.) / 2)

    def test_panel_mapping(self):
        active = []
        for area in (4.27, 4.27, 1.72, 1.72, .58, .58):
            active.extend([area / 6] * 6 + [0.] * 4)
        for offset in (0, 20):
            elements = stalls.main_wing([0.] * offset + active + [0.] * 20)
            self.assertEqual(len(elements), 36)
            self.assertEqual((elements[0], elements[-1]), (offset, offset + 55))
            tail = stalls.tail_elements([0.]*offset + active + [.1275]*20, elements)
            self.assertEqual(tail, list(range(offset+60, offset+80)))
            with self.assertRaises(ValueError):
                stalls.tail_elements([0.]*offset + active + [0.]*20, elements)
        with self.assertRaises(ValueError):
            stalls.main_wing([.3] * 480)

    def test_independent_detector(self):
        state = dict(stalled=.15, g=1., fpm=0., warning=1)
        self.assertFalse(stalls.broken(state))
        self.assertFalse(stalls.broken(dict(state, stalled=0., tail_stalled=1., g=.82,
                                           elevator=1., elevator_l_deg=-25., elevator_r_deg=-25.)))
        self.assertFalse(stalls.broken(dict(state, stalled=.04, fpm=-600.)))
        self.assertTrue(stalls.broken(dict(state, warning=0, g=.82)))
        self.assertTrue(stalls.broken(dict(state, warning=0, fpm=-525.)))
        self.assertFalse(stalls.broken(dict(state, aim_fpm=-300., fpm=-525.)))
        self.assertTrue(stalls.broken(dict(state, aim_fpm=-300., fpm=-801.)))

    def test_tail_readback_does_not_enter_wing_measurement(self):
        api = Mock()
        refs = stalls.REFS
        values = dict.fromkeys(refs.values(), 0.)
        area = [0.] * 20
        for panel in (4.27, 4.27, 1.72, 1.72, .58, .58, 1.275, 1.275):
            area.extend([panel / 10] * 10)
        api.get_raw.return_value = area
        values.update({refs["lock"]: 1, refs["time"]: 1., refs["surfaces"]: [0.] * 48,
                       refs["aoa"]: [12.] * 80 + [10.] * 10 + [8.] * 10,
                       refs["stalled"]: [0.] * 90 + [1.] * 10})
        api.get_batch.return_value = values
        s = stalls.read(api, {"sample_refs": refs, "trace": []}, "idle")
        self.assertAlmostEqual(s["wing_alpha"], 12.)
        self.assertAlmostEqual(s["tail_alpha"], 9.)
        self.assertAlmostEqual(s["tail_stalled"], .5)
        self.assertEqual(s["stalled"], 0.)

    def test_synthetic_break(self):
        target = stalls.target("fwd", 0)
        state = dict(g=1., fpm=0., Q=0., bank=0., active=1, version=110, running=1,
                     kg=3150 * stalls.trial.KG, fs=141.1, flaps=0., wind_mps=0.,
                     coupled=1, prop_override=1, throttle_override=1,
                     throttle=0., throttle_cmd=0., thro_use=0., stalled=0.,
                     cockpit_kias=71., raw_kias=62., cockpit_kcas=69.)
        trace = [dict(state, time=i / 10., kias=91 - i / 10., kcas=89 - i / 10.,
                      warning=int(i >= 150)) for i in range(201)]
        trace[-1].update(g=.86, stalled=.20)
        log = dict(target=target, entry=trace[0], trace=trace, version=110)
        log["break"] = trace[-1]
        self.assertTrue(stalls.entry(trace[0], target, 110))
        self.assertFalse(stalls.entry(dict(trace[0], fs=142.), target, 110))
        self.assertFalse(stalls.entry(dict(trace[0], prop_override=0), target, 110))
        updated = dict(trace[0], version=112, ias_override=1, ias_active=1, field_kias=91., field_kcas=89.)
        self.assertTrue(stalls.entry(updated, target, 112))
        self.assertFalse(stalls.entry(dict(updated, ias_active=0), target, 112))
        self.assertFalse(stalls.entry(dict(updated, field_kias=85.), target, 112))
        with contextlib.redirect_stdout(io.StringIO()):
            stalls.analyze(log)
            self.assertEqual(log["summary"]["lead_kias"], 5.)
            self.assertEqual(log["summary"]["status"], "measured_pending_log_review")
            trace[-5]["bank"] = 4.
            stalls.analyze(log)
            self.assertEqual(log["summary"]["status"], "rejected")
            log["target"] = stalls.target("loaded", 0)
            trace[-5]["bank"] = 0.
            for s in trace:
                s["fs"] = 145.656
            stalls.analyze(log)
            self.assertEqual(log["summary"]["status"], "measured_pending_log_review")
            self.assertIsNone(log["summary"]["error_kias"])
            self.assertIsNone(log["summary"]["error_kcas"])


if __name__ == "__main__":
    unittest.main()
