"""Synthetic stationary flap tests. The live check reads the real deploy ratio."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import flap_circuit as f


def trace():
    phases = {}
    for name, (handle, end, live) in f.STEPS.items():
        start = {"half": 0., "full": .5, "back": 1.}.get(name, end)
        rows = phases[name] = []
        for index in range(51):
            angle = start+(end-start)*min(1., index/40.)
            light = [.8 if live and angle == i/2 else 0. for i in range(3)]
            rows.append(dict(time=.1*index, handle=handle, deployed=angle, surface=[32*angle]*2,
                             cb_open=int(not live), supply=24., actuator=0 if live else 6, dimmer=.8,
                             motor=0. if not live else 6.5 if angle != end else .08,
                             **dict(zip(f.LAMPS, light, strict=True))))
    return phases


class FlapCircuit(unittest.TestCase):
    def test_powered_stops_and_inhibited_travel(self):
        errors, movement = f.check(trace())
        self.assertEqual(errors, [])
        self.assertEqual(movement["half"]["peak_amps"], 6.5)
        self.assertEqual(movement["back"]["left_right_deg"], 0.)

    def test_independent_checks(self):
        for phase, i, key, value in (
                ("up", -1, "lamp_50", .8), ("full", 15, "lamp_100", .8),
                ("half", -1, "surface", [16., 15.]), ("back", 19, "surface", [10., 8.]),
                ("breaker", -1, "lamp_100", .82), ("inhibited", 11, "motor", 1.),
                ("inhibited", 15, "deployed", .9), ("breaker", -1, "actuator", 0),
                ("back", -1, "cb_open", 1), ("half", 11, "motor", 11.)):
            phases = trace()
            phases[phase][i][key] = value
            self.assertTrue(f.check(phases)[0], (phase, key))

    def test_incomplete_command_or_gap(self):
        phases = trace()
        del phases["back"]
        with self.assertRaises(ValueError):
            f.check(phases)
        phases = trace()
        del phases["half"][3:11]
        with self.assertRaises(ValueError):
            f.check(phases)


if __name__ == "__main__":
    unittest.main()
