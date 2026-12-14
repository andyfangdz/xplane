"""Aircraft-local walkaround surfaces, independent of the live simulator."""
import os
from pathlib import Path
import re
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import avionics
import caps
import cockpit_controls
import geometry
import inspection


def tables(text):
    rows = text.splitlines()
    verts = [tuple(map(float, r.split()[1:])) for r in rows if r.startswith("VT")]
    idx = [int(n) for r in rows if r.startswith("IDX") for n in r.split()[1:]]
    return verts, idx


class Walkaround(unittest.TestCase):
    def test_clicks(self):
        stub = ("POINT_COUNTS 0 0 0 1\nIDX 0\nATTR_draw_disable\n"
                "ATTR_manip_command hand sr20g6/field/fuel_release Lift\nTRIS\t8088 6\n")
        text = inspection.clicks(stub)
        self.assertIn("ANIM_hide\t0 0.5 sr20g6/field/parked", text)
        self.assertTrue(text.endswith("\tATTR_manip_none\n\tANIM_end\n"))
        with self.assertRaises(ValueError):
            inspection.clicks(text)
        verts, idx = tables(text)
        targets = re.findall(r"hand\tsr20g6/field/check_(\w+)\t.*\n\s*TRIS\s+(\d+) (\d+)", text)
        self.assertEqual(len(targets), 8)
        centers = {}
        for name, start, count in targets:
            pts = [verts[k] for k in idx[int(start):int(start)+int(count)]]
            self.assertEqual(len(pts), 12)
            centers[name] = tuple(sum(p[k] for p in pts)/len(pts) for k in range(3))
        self.assertEqual(len(centers), 7)
        for suffix in ("", "_collector"):
            left, right = centers["left"+suffix], centers["right"+suffix]
            self.assertAlmostEqual(left[0], -right[0])
            self.assertEqual(left[1:], right[1:])
        self.assertLess(centers["left"][0], centers["left_collector"][0])
        self.assertGreater(centers["dipstick"][0], 0)
        self.assertLess(abs(centers["gascolator"][0]), .2)
        self.assertLess(centers["inspect"][0], -5)

    @unittest.skipUnless(os.getenv("SR20_STOCK_ACF"), "Set SR20_STOCK_ACF for skin projection")
    def test_local_package(self):
        source = Path(os.environ["SR20_STOCK_ACF"]).parent
        with TemporaryDirectory() as temp:
            dst = Path(temp)
            (dst/"SR20_G6.acf").touch()
            (dst/"objects").mkdir()
            for rel in (inspection.EXTERIOR, "objects/ext.png"):
                copyfile(source/rel, dst/rel)
            orig = (source/inspection.COCKPIT).read_text(encoding="latin1")
            cockpit = cockpit_controls.clicks(avionics._pump(avionics._switches(orig)))
            (dst/inspection.COCKPIT).write_text(caps.manipulators(cockpit), encoding="latin1")
            geometry.convert(dst)
            inspection.convert(dst)
            for rel in (inspection.COCKPIT, inspection.EXTERIOR):
                text = (dst/rel).read_text(encoding="latin1")
                verts, idx = tables(text)
                nv, ni = re.search(r"POINT_COUNTS\s+(\d+)\s+0\s+0\s+(\d+)", text).groups()
                self.assertEqual((len(verts), len(idx)), (int(nv), int(ni)))
                self.assertTrue(min(idx)>=0 and max(idx)<len(verts))
                self.assertEqual(text.count("ANIM_begin"), text.count("ANIM_end"))
                if rel == inspection.COCKPIT:
                    self.assertIn("sr20g6/caps/pull_handle", text)
                    self.assertEqual(text.count(inspection.PREFIX), 8)
                    continue
                start, count = map(int, re.search(
                    r"# SR20 oil access\n\s*TRIS\s+(\d+) (\d+)", text).groups())
                patch = [verts[k] for k in idx[start:start+count]]
                self.assertGreater(len(patch), 0)
                # Left door artwork (v near 0.42) now belongs to right skin,
                # with bare metal from the right chart on the left skin.
                for side, cy in ((1,2367),(-1,1185)):
                    points = [p for p in patch if side*p[0]>0]
                    self.assertTrue(points)
                    self.assertTrue(all(abs((1-p[7])*4096-cy)<61.01 for p in points))
                    self.assertTrue(all(p[1]>1.49 and p[2]<-1.6 and p[4]>.8 for p in points))
            with self.assertRaises(ValueError):
                inspection.convert(dst)
