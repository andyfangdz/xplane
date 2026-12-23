"""Diagnostic flare comparison is segregated from ordinary landing distances."""
from itertools import product
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import flare_transition as f


def config(ft, temp, profile, aircraft=f.TRIAL):
    return f.configure(SimpleNamespace(height=ft, temp=temp, profile=profile, version=138, acf=aircraft))


class Flare(unittest.TestCase):
    def test_order_and_pairs(self):
        expected = list(product((35, 40, 45, 50), (22, 30), ("original", "full")))
        self.assertCountEqual(f.schedule(), expected)
        self.assertEqual(f.schedule(True), f.schedule()[::-1])
        for i in range(0, 16, 2):
            a, b = f.schedule()[i:i+2]
            self.assertEqual(a[:2], b[:2])
            self.assertNotEqual(a[2], b[2])

    def test_settings(self):
        for ft, temp, profile in f.schedule():
            settings = config(ft, temp, profile)
            self.assertTrue(settings["pilot_variant"])
            self.assertFalse(settings["distance_eligible"])
            self.assertEqual(settings["requested_oat_c"], temp)
            self.assertEqual(settings["roundout_ft"], ft)
            self.assertEqual(settings["flaps_pct"], 100)
            self.assertEqual(settings["brake_profile"], "gradual")
            req = settings["request"]["data"]
            self.assertEqual(req["aircraft"]["path"], f.TRIAL)
            self.assertAlmostEqual(req["weather"]["definition"]["temperature_in_degrees_celsius"],
                                   temp+.00198*173.7)
            self.assertEqual(req, config(50, temp, "original")["request"]["data"])

    def test_invalid_conditions(self):
        for case in [(40, 22, "ease"), (42, 22, "full"), (50, 21, "original"),
                     (50, 22, "original", f.TRIAL.replace("q138v", "r138v"))]:
            with self.subTest(case=case), self.assertRaises(ValueError):
                config(*case)

    def test_conflicting_captures(self):
        for k, v in [("distance_eligible", True), ("script_sha256", "old"),
                     ("roundout_ft", 44), ("version", 137), ("pilot_variant", False),
                     ("flaps_pct", 50), ("requested_oat_c", 22), ("brake_profile", "standard")]:
            packet = config(40, 30, "full")
            packet.update(acf=f.TRIAL, finished=packet["started"]+105, status="diagnostic_only",
                          restore_errors=[], set={}, perturbations={}, pump_before=0, pump_after=0,
                          before={}, after={}, trace=[{}])
            self.assertEqual(f.check_setup(packet), (40, 30, "full"))
            packet[k] = v
            with self.subTest(key=k), self.assertRaises(ValueError):
                f.check_setup(packet)

    def test_no_contact(self):
        with self.assertRaises(ValueError):
            f.replay(config(40, 22, "original"))


if __name__ == "__main__":
    unittest.main()
