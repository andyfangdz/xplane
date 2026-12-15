"""The 3-D breaker panel: layout from the model, legends and console edit."""
import os
from pathlib import Path
import re
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import breaker_panel  # noqa: E402
import cockpit_controls  # noqa: E402

STOCK = Path(os.environ.get("SR20_STOCK_ACF", r"D:\X-Plane 12\Aircraft\Laminar Research"
                            r"\Cirrus SR22\Cirrus SR22.acf")).parent


class Layout(unittest.TestCase):
    def test_every_breaker_has_a_slot(self):
        rows = breaker_panel.layout()
        self.assertEqual(len(rows), 47)
        self.assertEqual(rows[0][:2], ("conv_lights", "CONV LIGHTS"))
        self.assertIn(("avionics", "AVIONICS", 3, 0), rows)

    def test_rejects_a_changed_table(self):
        with self.assertRaises(ValueError):
            breaker_panel.layout('cb("a", "A", Main1, 5.0, 0, 0),')

    def test_legend_lines(self):
        self.assertEqual(breaker_panel.lines("ALT 1"), ["ALT 1"])
        self.assertEqual(breaker_panel.lines("GPS NAV GIA 1"), ["GPS NAV", "GIA 1"])
        self.assertEqual(breaker_panel.lines("CABIN AIR CONTROL"), ["CABIN AIR", "CONTROL"])
        self.assertEqual(breaker_panel.lines("XPONDER"), ["XPONDER"])


@unittest.skipUnless((STOCK / "objects/SR22_int1.obj").is_file(), "needs the stock SR22")
class Console(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obj = (STOCK / "objects/SR22_int1.obj").read_text(encoding="latin1")
        cls.panel = breaker_panel.Panel(cls.obj)

    def test_measures_the_donor_panel(self):
        p = self.panel
        self.assertEqual(p.home, (0, 4))
        self.assertGreater(len(p.caps), 3000)
        # The caps stand out of the console side, towards the pilot and down.
        self.assertLess(p.axis[0], -0.5)
        self.assertLess(p.axis[1], -0.5)
        # 16 mm between neighbours in a strip.
        pitch = p.slot(1, 5) - p.slot(1, 4)
        self.assertAlmostEqual(float((pitch @ pitch) ** 0.5), 0.0164, delta=0.0005)

    def test_console_edit(self):
        out = self.panel.console(cockpit_controls.console(self.obj))
        found = breaker_panel.check(out)["animated"]
        self.assertEqual(sorted(found), sorted(k for k, *_ in breaker_panel.layout()))
        nv, ni = map(int, re.search(r"POINT_COUNTS\s+(\d+)\s+0\s+0\s+(\d+)", out).groups())
        self.assertEqual(nv, out.count("\nVT\t"))
        indices = sum(10 if line.startswith("IDX10") else 1
                      for line in out.split("\n") if line.startswith("IDX"))
        self.assertEqual(ni, indices)
        added = out.split("\n")[out.split("\n").index(next(
            line for line in out.split("\n") if line.startswith("IDX"))) - 1]
        self.assertNotIn("e-", added)
        # Every TRIS stays inside the table.
        for start, count in re.findall(r"TRIS\t(\d+) (\d+)", out):
            self.assertLessEqual(int(start) + int(count), ni)

    def test_click_targets(self):
        mesh = cockpit_controls._Mesh("POINT_COUNTS\t3\t0\t0\t3\nVT\t0 0 0 0 1 0 0 0\n"
                                      "VT\t1 0 0 0 1 0 0 0\nVT\t0 1 0 0 1 0 0 0\n"
                                      "IDX\t0\nIDX\t1\nIDX\t2\n")
        text = self.panel.targets(mesh)
        self.assertEqual(text.count("ATTR_manip_command\thand\tsr20g6/field/cb_"), 47)
        self.assertTrue(text.startswith("\tATTR_draw_disable\n"))
        self.assertTrue(text.endswith("\tATTR_draw_enable\n"))


if __name__ == "__main__":
    unittest.main()
