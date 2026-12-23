"""Guard both the intended cabin states and the underlying flight evidence."""
from argparse import Namespace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import altitude_cabin as target
from test_altitude_source import card


def trial(which):
    d = card()
    d["acf"] = d["args"]["acf"] = "Aircraft/SR20 G6 Field Trials/r138t/SR20_G6.acf"
    d["args"]["ventilation"] = which
    before = target.PROFILES["ram"] | target.COMMON
    active = target.PROFILES[which] | target.COMMON
    d.update(panel_before=before.copy(), panel_after=before.copy(), selected=active.copy(),
             sample_refs=target.REFS.copy(), panel_hashes=target.hashes(),
             request=target.alt.sm.request(Namespace(**d["args"])))
    for r in d["trace"]:
        r.update(active)
    return d


class AirSource(unittest.TestCase):
    def test_two_observable_control_settings(self):
        for name in ("heated", "ram"):
            result = target.score(trial(name))
            self.assertTrue(result["cabin_controls_verified"])
            self.assertFalse(result["ventilation_verified"])
            self.assertEqual(len(result["cycles"]), 2)
            self.assertEqual(result["controls"]["cabin_outlet"], 2 if name == "heated" else 0)

    def test_valves_and_native_knobs_every_sample(self):
        for k, v in (("cabin_defrost_open", 0), ("cabin_floor_open", 0), ("mix", .85),
                     ("cabin_recirc", 1), ("request", 1), ("fan", 2), ("cabin_controller", 0)):
            with self.subTest(k=k):
                d = trial("heated")
                d["trace"][0][k] = v
                with self.assertRaises(ValueError):
                    target.score(d)

    def test_preserve_controls_and_scoring_inputs(self):
        for table, k, v in (("panel_before", "request", 1), ("panel_after", "mix", .5),
                            ("sample_refs", "cabin_floor_open", "x"), ("args", "ventilation", "ram"),
                            ("panel_hashes", "climate_card.py", "test"), ("selected", "cabin_blower", 2)):
            d = trial("heated")
            d[table][k] = v
            with self.subTest(table=table, k=k), self.assertRaises(ValueError):
                target.score(d)

    def test_wrong_version_and_wrong_aircraft(self):
        for name in ("r138s", "r137g", "r138k", "r138t/../r138t"):
            self.assertFalse(target.cc.valid(f"Aircraft/SR20 G6 Field Trials/{name}/SR20_G6.acf"))
        self.assertFalse(target.cc.valid("Aircraft/SR20 G6 Field Edition/SR20_G6.acf"))


if __name__ == "__main__":
    unittest.main()
