"""Exercise the governor card against synthetic data. No X-Plane connection."""
import copy
import math
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine_fault_card as card


class Fixture:
    commands = {"sim/operation/pause_on", "sim/operation/pause_off"}

    def __init__(self, failure=None):
        self.failure = failure
        self.writes = []
        self.cleared = threading.Event()
        self.s = dict.fromkeys(card.READS, 0)
        self.s.update(time=105., paused=1, tach_rad_s=2500*math.pi/30, rpm=2500,
                      pa_ft=6000, running=1, blade_deg=17, servos=1, agl_m=1829,
                      heading_status=2, vertical_mode=6, alt_status=2, kias=130,
                      throttle=.79, mixture=.51, version=118, enabled=1, aircraft_match=1,
                      state_ok=1, oil_qt=6.9, oil_f=175, native_oil_psi=75, shaft_pct=65,
                      maximum=27, speed=1, cht=[180]*4)

    def refresh_catalogs(self):
        pass

    def require_datarefs(self, refs):
        pass

    def get_raw(self, name):
        assert name == card.ACF
        return card.t.PATH.encode()

    def get_scalar(self, name):
        return self.s[{card.COARSE: "coarse", card.t.PAUSED: "paused"}[name]]

    def command(self, name, duration):
        assert name in self.commands
        live = int(name.endswith("_off"))
        self.s.update(paused=1-live, active=live, coupled=live, governor_rpm=2500*live,
                      prop_override=live, throttle_override=live, command=17*live)

    def set_dataref(self, name, value):
        assert name == card.COARSE and value in (0, 6)
        self.writes.append(value)
        if value == 0 and self.failure == "clear_once" and self.writes.count(0) == 1:
            raise RuntimeError("interrupted clear")
        self.s["coarse"] = value
        if value == 0:
            self.cleared.set()
        if value == 6 and self.failure == "patch":
            raise RuntimeError("injection acknowledgement lost")

    def get_batch(self, refs):
        if not self.s["paused"]:
            self.s["time"] += .05
            coarse = self.s["coarse"] == 6
            self.s.update(fault=int(coarse), command=17+.6*coarse, blade_deg=17+.4*coarse,
                          tach_rad_s=(2500-15*coarse)*math.pi/30)
            if coarse:
                if self.failure == "sample":
                    raise RuntimeError("sample lost")
                if self.failure == "blocked":
                    assert self.cleared.wait(1), "Sampler stalled without watchdog recovery"
                if self.failure == "rpm":
                    self.s.update(tach_rad_s=2581*math.pi/30)
                if self.failure == "altitude":
                    self.s.update(agl_m=1400)
                if self.failure == "latency":
                    self.s["time"] += .2
                if self.failure == "wear":
                    self.s.update(wear=.001)
                if self.failure == "no_movement":
                    self.s.update(command=17.)
        return {r: self.s[key] for key, r in card.READS.items() if r in refs}


class FaultCard(unittest.TestCase):
    def test_current_pause_requires_complete_ownership_before_pulse(self):
        keys = ("active", "coupled", "prop_override", "throttle_override")
        for missing in (None, *keys):
            with self.subTest(missing=missing):
                api = Fixture()
                api.s.update(version=138, **dict.fromkeys(keys, 1))
                log = dict(version=138, trace=[])
                if missing is None:
                    card.sample(api, log, "entry")
                    card.sample(api, log, "exit")
                else:
                    api.s[missing] = 0
                    with self.assertRaisesRegex(RuntimeError, "control ownership"):
                        card.run(api, log)
                self.assertEqual(api.writes, [])

    def test_trial_must_match_before_the_fault(self):
        api = Fixture()
        trial = "Aircraft/SR20 G6 Field Trials/test/SR20_G6.acf"
        log = dict(version=118, acf=trial, trace=[])
        with self.assertRaisesRegex(RuntimeError, "Wrong aircraft"):
            card.run(api, log)
        self.assertEqual(api.writes, [])
        with patch.object(api, "get_raw", return_value=trial.encode()), patch.object(card.t.time, "sleep"):
            card.run(api, log)
        self.assertTrue(log["clear_verified"] and log["pause_verified"])

    def execute(self, api, *, observe=False):
        log = dict(version=118, trace=[], observe_return=observe)
        with patch.object(card.t.time, "sleep"):
            card.run(api, log)
        return log

    def test_return_observation_keeps_the_same_pulse(self):
        short, long = Fixture(), Fixture()
        a, b = self.execute(short), self.execute(long, observe=True)
        self.assertEqual(short.writes, long.writes)
        self.assertEqual(a["trace"][:-1], b["trace"][:len(a["trace"])-1])
        self.assertNotIn("recovery", a)
        self.assertEqual(b["recovery"], card.recovery(b))
        self.assertGreater(b["recovery"]["held_s"], 5.)
        self.assertLess(b["recovery"]["settled_s"], .11)
        self.assertTrue(b["pause_verified"] and b["clear_verified"])

    def test_late_drift_and_bad_recovery_records(self):
        src = self.execute(Fixture(), observe=True)
        for key, value in (("rpm", 2489), ("blade_deg", 17.11), ("command", 17.11)):
            with self.subTest(key=key):
                data = copy.deepcopy(src)
                data["trace"][-20][key] = value
                self.assertIsNone(card.recovery(data)["settled_s"])
        for key, value in (("time", 1), ("fault", 1), ("coarse", 6), ("prop_override", 0), ("cht", 230),
                           ("engine_rpm", 2498), ("blade_deg", float("nan"))):
            with self.subTest(key=key):
                data = copy.deepcopy(src)
                data["trace"][-10][key] = value
                with self.assertRaises(RuntimeError):
                    card.recovery(data)

    def test_recurrent_indication_still_pauses_and_clears(self):
        api = Fixture()
        read = api.get_batch

        def recurrence(refs):
            row = read(refs)
            if api.s["time"] > 107.:
                row[card.READS["fault"]] = 1
            return row

        api.get_batch = recurrence
        with self.assertRaisesRegex(RuntimeError, "Recurring"):
            self.execute(api, observe=True)
        self.assertEqual(api.writes, [6, 0])
        self.assertEqual((api.s["coarse"], api.s["paused"]), (0, 1))

    def test_normal_and_clear_retry(self):
        for failure in (None, "clear_once"):
            api = Fixture(failure)
            result = self.execute(api)
            self.assertEqual(result["status"], "observations_only")
            self.assertTrue(result["clear_verified"] and result["pause_verified"])
            self.assertAlmostEqual(result["peak_rpm_drop"], 15)
            self.assertAlmostEqual(result["peak_coarse_delta_deg"], .4)
            self.assertEqual(api.writes, [6, 0, 0] if failure else [6, 0])

    def test_must_clear_even_on_ambiguous_injection(self):
        for failure in ("patch", "sample", "rpm", "altitude", "latency", "wear", "no_movement"):
            with self.subTest(failure=failure):
                api = Fixture(failure)
                with self.assertRaises(RuntimeError):
                    self.execute(api)
                self.assertEqual(api.writes, [6, 0])
                self.assertEqual(api.s["coarse"], 0)
                self.assertEqual(api.s["paused"], 1)

    def test_no_writes_on_unsafe_entry(self):
        for key, bad in (("fine", 6), ("coarse", 6), ("pump", 6), ("paused", 0),
                         ("servos", 0), ("speed", 2), ("oil_qt", 6), ("oil_f", 85),
                         ("version", 117), ("agl_m", 100), ("rpm", 2620), ("replay", 1)):
            with self.subTest(key=key):
                api = Fixture()
                api.s[key] = bad
                with self.assertRaises(RuntimeError):
                    self.execute(api)
                self.assertEqual(api.writes, [])
                self.assertEqual(api.s[key], bad)

    def test_watchdog_unblocks_stalled_sampler(self):
        api = Fixture("blocked")
        with self.assertRaisesRegex(RuntimeError, "Unexpected governor state"):
            self.execute(api)
        self.assertEqual(api.writes, [6, 0, 0])
        self.assertEqual((api.s["coarse"], api.s["paused"]), (0, 1))


if __name__ == "__main__":
    unittest.main()
