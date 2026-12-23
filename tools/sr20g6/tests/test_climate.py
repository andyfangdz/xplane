"""Environmental panel bindings and first-hit checks for the pinned donor."""
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import avionics
import climate
import cockpit_controls
import click_rays


def check_reach(test, obj, eyes):
    """Six switches, each centre and four inset points at every fan detent."""
    for speed in range(4):
        targets = list(click_rays.active(obj, {"laminar/sr22/climate_fan_speed": speed,
                                               "laminar/sr22/temp_control": speed / 3.}))
        for key, _, centre in (*climate.KEYS, ("ac", "", (279.746, 1542.859, -857.498))):
            cmd = climate.AC if key == "ac" else climate.PREFIX+key
            corners = climate.corners("vent_recirc" if key == "ac" else key, centre)
            for eye in eyes:
                for p in (centre, *corners):
                    aim = tuple((c + .8*(u-c))/1000 for c, u in zip(centre, p))
                    d, hit = click_rays.pick(targets, eye, aim)
                    test.assertEqual(hit, cmd, (speed, eye, aim))
                    test.assertLess(abs(d-1.), .009)
        for name in ("laminar/sr22/fan_speed_right", "laminar/sr22/temp_control"):
            knob, = [t for t in targets if name in t.command]
            for eye in eyes:
                test.assertEqual(click_rays.pick(targets, eye, knob.center)[1], knob.command)


class Climate(unittest.TestCase):
    def test_require_exact_lenses(self):
        with self.assertRaises(ValueError):
            climate.lights("\tTRIS\t1968 30\n")
        with self.assertRaises(ValueError):
            climate.fit_knobs("")

    @unittest.skipUnless(os.getenv("SR20_STOCK_ACF"), "Set SR20_STOCK_ACF for stock geometry")
    def test_pinned_cockpit(self):
        root = Path(os.environ["SR20_STOCK_ACF"]).parent
        obj = (root/"SR22_cockpit.obj").read_text(encoding="latin1")
        result = cockpit_controls.clicks(avionics._pump(avionics._switches(obj)))
        for key, _, _ in climate.KEYS:
            self.assertEqual(result.count(f"\t{climate.PREFIX}{key}\t"), 1)
        check_reach(self, result, [(-.249936, 1.82484, -.100064), (-.3067, 1.8175, -.17636)])
        lights = climate.lights((root/climate.PATH).read_text(encoding="latin1"))
        with self.assertRaises(ValueError):
            climate.lights(lights)
        for i, name in enumerate(("recirc", "defrost", "split", "feet", "panel", "ac")):
            self.assertIn(f"\t{climate.PREFIX}vent_{name}_lamp\t1250\n\tTRIS\t{1968+6*i} 6\n", lights)

    def test_staged_cockpit(self):
        root = Path(os.environ.get("SR20_AIRCRAFT", ""))
        obj = root/"SR22_cockpit.obj"
        if not obj.is_file() or "sr20g6/field/vent_panel" not in obj.read_text(encoding="latin1"):
            self.skipTest("Set SR20_AIRCRAFT to an aircraft with the ventilation panel")
        check_reach(self, obj.read_text(encoding="latin1"), click_rays.eyes(root))


if __name__ == "__main__":
    unittest.main()
