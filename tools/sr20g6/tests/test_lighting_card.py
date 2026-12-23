"""Test the circuit, physical switch and fixture hookup as separate claims."""
import math
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cockpit_audit as audit
import cockpit_controls as controls
import convenience_lights as lights
import lighting_card as card


def sequence():
    s = {}
    for name, (doors, mode, bits, cb, fuse) in card.EXPECTED.items():
        battery = list(card.POWER.get(name, [0, 0]))
        wing = name in card.WINGS
        level = .2 if wing or name == "bat1" else 0
        s[name] = dict(doors=list(map(int, doors)), handles=list(map(int, doors)),
                       cabin_light_mode=mode, cb_conv_lights_open=cb, fuse_conv_open=fuse,
                       cb_conv_lights_amps=.5 if "1" in bits or level else 0, battery=battery,
                       m1_volts=24*battery[0], m2_volts=24*battery[0], bus_conv_volts=0 if fuse else 24,
                       time={"before_60": 58, "after_60": 61}.get(name, 0),
                       ground_lit=int(wing), halo_level=level, switches=[0]*10+[level], photocell=.1,
                       wingtip_remaining_s=1 if wing else 0, **dict(zip(card.LAMPS, map(int, bits))))
    return s


class Lighting(unittest.TestCase):
    def test_card(self):
        self.assertEqual(card.judge(sequence()), [])
        for row, key, v in [("closed", "dome_lit", 1), ("cargo", "steps_lit", 1),
                            ("off", "baggage_lit", 1), ("right", "doors", [0, 0, 0]),
                            ("both", "handles", [1, 0, 0]), ("left", "battery", [0, 1]),
                            ("pulled", "cb_conv_lights_amps", .5), ("fused", "dome_lit", 1),
                            ("before_60", "time", 32), ("after_60", "ground_lit", 1),
                            ("relit", "halo_level", 1), ("bat2", "halo_level", .2),
                            ("bat1", "halo_level", 0), ("dark", "switches", [1]*11),
                            ("isolated", "cb_conv_lights_amps", .2), ("before_60", "wingtip_remaining_s", 0),
                            ("repaired", "fuse_conv_open", 1), ("restored", "cabin_light_mode", 2)]:
            with self.subTest(row=row, key=key):
                states = sequence()
                states[row][key] = v
                self.assertTrue(card.judge(states))

    def test_slider_targets_match_indices(self):
        m = controls._Mesh("POINT_COUNTS 1 0 0 1\nVT 0 0 0 0 1 0 0 0\nIDX 0\n")
        m.obj += lights.targets(m)
        parsed = audit.parse_obj(m.finish())
        self.assertEqual([p["targets"] for p in parsed], [[k] for k in card.MODES])
        for p, (x, _) in zip(parsed, lights.POSITIONS):
            self.assertEqual(p["center"], [x/1000, 1.988, .123])
        m = controls._Mesh("POINT_COUNTS 0 0 0 0\n")
        self.assertIn("0 2 sr20g6/field/cabin_light_mode", lights.selector(m))
        self.assertLess(max(m.indices), len(m.points))
        for vt in m.points:
            x, y, z, nx, ny, nz, u, v = map(float, vt.split()[1:])
            self.assertTrue(abs(x) <= .031 and 1.99 < y < 2.02 and .1 < z < .15)
            self.assertAlmostEqual(math.hypot(nx, ny, nz), 1., places=6)
            self.assertTrue(0 <= u <= 1 and 0 <= v <= 1)

    def test_spills(self):
        lines = lights.spills().splitlines()
        groups = {k: 0 for k in card.LAMPS}
        group = None
        for line in lines:
            parts = line.split()
            if parts[0] == "ANIM_show":
                group = parts[3].split("/")[-1]
            elif parts[0] == "LIGHT_SPILL_CUSTOM":
                groups[group] += 1
                self.assertEqual(len(parts), 14)
                self.assertEqual(parts[-1], "none")
                self.assertEqual(math.hypot(*map(float, parts[9:12])), 1)
            elif parts[0] == "ANIM_end":
                group = None
        self.assertEqual(groups, dict(dome_lit=5, steps_lit=2, baggage_lit=2))

    @unittest.skipUnless(os.getenv("SR20_STOCK_ACF"), "Requires local interior")
    def test_original_fixture_is_available_only_as_fallback(self):
        path = Path(os.environ["SR20_STOCK_ACF"]).parent / "objects/SR22_int2.obj"
        m = controls._Mesh(path.read_text(encoding="latin1"))
        lights.install(m)
        obj = m.finish()
        self.assertEqual(obj.count("TRIS\t576912 4032"), 2)
        self.assertEqual(obj.count("ANIM_hide\t" + lights.ENABLED), 2)
        self.assertEqual(obj.count("ANIM_show\t" + lights.ENABLED), 2)
        self.assertEqual(obj.count(" 4 53cd "), 1)
        self.assertIn("sr20g6/field/dome_lit\t1750", obj)
        self.assertEqual(obj.count("ANIM_begin"), obj.count("ANIM_end"))


if __name__ == "__main__":
    unittest.main()
