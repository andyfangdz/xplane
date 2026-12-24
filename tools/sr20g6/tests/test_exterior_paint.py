"""Exterior paint repairs. The last test needs the stock aircraft, the others draw their own."""
import os
from pathlib import Path
import re
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import exterior_paint as paint
import geometry
import inspection


def quad(x0, y0, x1, y1):
    """Two triangles in the plane z = 0 that cover these texels."""
    corner = [(x, y, 0, 0, 0, 1, x/paint.SIZE, 1-y/paint.SIZE) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    return np.array([[corner[k] for k in tri] for tri in ((0, 1, 2), (0, 2, 3))], float)


def tables(text):
    rows = text.splitlines()
    verts = np.array([r.split()[1:] for r in rows if r.startswith("VT")], float)
    index = np.array([n for r in rows if r.startswith("IDX") for n in r.split()[1:]], int)
    return verts, index


def coverage(verts, triangles):
    whole = 0, paint.SIZE, 0, paint.SIZE
    return paint.raster(verts[triangles], whole)


class Drawing(unittest.TestCase):
    def test_raster(self):
        used, where, normal = paint.raster(quad(12, 23, 20, 30), (10, 30, 20, 40))
        self.assertEqual(used.sum(), 8*7)
        self.assertTrue(used[3:10, 2:10].all())
        np.testing.assert_allclose(where[3, 2, :2], (12.5, 23.5))
        np.testing.assert_allclose(normal[3, 2], (0, 0, 1))
        # Charts on a neighbouring tile land on the same texels.
        moved = quad(12, 23, 20, 30)
        moved[..., 6] += 1
        np.testing.assert_array_equal(paint.raster(moved, (10, 30, 20, 40))[0], used)

    def test_bleed_keeps_the_neighbour(self):
        atlas = np.zeros((40, 60, 7), np.uint8)
        atlas[:, 40:] = 9
        atlas[10:30, 10:20] = 200
        used = np.zeros((40, 60), bool)
        used[10:30, 10:20] = used[10:30, 40:50] = True
        ours = np.zeros_like(used)
        ours[:, :20] = True
        paint.bleed(atlas, (0, 60, 0, 40), used, ours)
        self.assertTrue((atlas[15:25, 20:29] == 200).all())
        self.assertTrue((atlas[15:25, 31:] != 200).all())

    def test_clone_meets_its_rim(self):
        gy, gx = np.mgrid[0:60, 0:120]
        slope = 100 + gx*.5 + gy*.4
        atlas = np.repeat(np.rint(slope).astype(np.uint8)[..., None], 7, 2)
        mask = np.zeros((60, 60), bool)
        mask[20:40, 20:40] = True
        good = atlas.copy()
        atlas[:, :60][mask] = 0
        paint.clone(atlas, (0, 60, 0, 60), mask, (60, 0))
        for channel in (0, 1, 2, 5, 6):
            self.assertLessEqual(abs(atlas[..., channel].astype(int)-good[..., channel]).max(), 3)
        np.testing.assert_array_equal(atlas[:, :60][~mask], good[:, :60][~mask])
        with self.assertRaises(ValueError):
            paint.clone(atlas, (0, 60, 0, 60), np.ones((60, 60), bool), (60, 0))

    def test_ears(self):
        points = [(0, 0), (10, 0), (10, 10), (5, 3), (0, 10)]
        area = 0
        for outline in (points, points[::-1]):
            triangles = paint.ears(outline)
            self.assertEqual(len(triangles), 3)
            area = sum(abs((b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0]))/2
                       for a, b, c in ([outline[k] for k in tri] for tri in triangles))
            self.assertAlmostEqual(area, 65)

    def test_strip_follows_a_round_edge(self):
        angles = np.linspace(-1.5, 1.5, 61)
        ring = np.stack([np.sin(angles)*.05, .05-np.cos(angles)*.05], 1)
        wing = []
        for (y0, z0), (y1, z1) in zip(ring, ring[1:]):
            a, b, c, d = ((x, y, z, 0, 0, -1, 0, 0) for x, y, z in
                          ((.5, y0, z0), (2, y0, z0), (2, y1, z1), (.5, y1, z1)))
            wing += [(a, b, c), (a, c, d)]
        for side in (1, -1):
            skin = np.array(wing, float)
            skin[..., 0] *= side
            verts, triangles = paint.strip(skin, side, 1.0, 1.4)
            p = np.array(verts)
            self.assertAlmostEqual(abs(p[:, 0]).min(), 1.0)
            self.assertAlmostEqual(abs(p[:, 0]).max(), 1.4)
            self.assertTrue((p[:, 0]*side > 0).all())
            self.assertAlmostEqual(p[:, 2].min(), -paint.STRIP_HEIGHT, 4)
            self.assertLessEqual(np.ptp(p[:, 1]), 2*paint.STRIP_HALF+1e-4)
            for tri in triangles:
                a, b, c = p[list(tri), :3]
                self.assertLess(np.cross(b-a, c-a) @ p[tri[0], 3:6], 0)

    def test_unknown_paint_is_refused(self):
        with TemporaryDirectory() as temp:
            package = Path(temp)
            (package/"objects").mkdir()
            for name in (paint.EXTERIOR, paint.COLOUR, paint.MATERIAL):
                (package/name).write_bytes(b"other")
            with self.assertRaises(ValueError):
                paint.convert(package)
            self.assertEqual((package/paint.COLOUR).read_bytes(), b"other")


@unittest.skipUnless(os.getenv("SR20_STOCK_ACF"), "Set SR20_STOCK_ACF for the real paint")
class Aircraft(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(os.environ["SR20_STOCK_ACF"]).parent
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.package = Path(cls.temp.name)
        (cls.package/"objects").mkdir()
        (cls.package/"SR20_G6.acf").touch()
        for name in (paint.EXTERIOR, paint.COLOUR, paint.MATERIAL):
            copyfile(source/name, cls.package/name)
        geometry.convert(cls.package)
        # The oil door needs only its half of the inspection step here.
        path = cls.package/paint.EXTERIOR
        path.write_text(inspection.hatch(path.read_text(encoding="latin1")), encoding="latin1", newline="\n")
        cls.before = path.read_text(encoding="latin1")
        cls.old = paint.load(cls.package)
        cls.result = paint.convert(cls.package)
        cls.text = path.read_text(encoding="latin1")
        cls.new = np.concatenate([np.asarray(Image.open(cls.package/name)) for name in (paint.COLOUR, paint.MATERIAL)], 2)
        cls.changed = (cls.old != cls.new).any(2)

    def test_object(self):
        verts, index = tables(self.text)
        counts = re.search(r"POINT_COUNTS\s+(\d+)\s+0\s+0\s+(\d+)", self.text).groups()
        self.assertEqual((len(verts), len(index)), tuple(map(int, counts)))
        self.assertTrue(index.min() >= 0 and index.max() < len(verts))
        self.assertEqual(self.text.count("ANIM_begin"), self.text.count("ANIM_end"))
        start, count = map(int, re.search(paint.MARK + r"\n\s*TRIS\s+(\d+) (\d+)", self.text).groups())
        self.assertEqual(start+count, len(index))
        self.assertEqual(count % 3, 0)
        self.assertNotRegex(self.text, r"\nVT[^\n]*\de[-+]?\d")
        with self.assertRaises(ValueError):
            paint.convert(self.package)

    def test_only_the_named_areas_change(self):
        """Every surface that shows a changed texel lies in a place named here."""
        verts, index = tables(self.before)
        corners = verts[index.reshape(-1, 3)]
        # Go by triangle, so a second user of a shared texel cannot hide behind the first.
        uv = paint.pixels(corners)
        uv = uv - np.floor(uv.min(1, keepdims=True)/paint.SIZE)*paint.SIZE
        total = np.pad(self.changed.astype(np.int64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        a = np.clip(np.floor(uv.min(1)).astype(int), 0, paint.SIZE)
        b = np.clip(np.ceil(uv.max(1)).astype(int), 0, paint.SIZE)
        touched = total[b[:, 1], b[:, 0]]-total[a[:, 1], b[:, 0]]-total[b[:, 1], a[:, 0]]+total[a[:, 1], a[:, 0]]
        places = {"wing": 0, "stabilizer": 0, "elevator": 0, "fin": 0, "cowl": 0}
        # The elevators are drawn relative to their hinge.
        elevator = next((int(s), int(n)) for s, n in re.findall(r"TRIS\s+(\d+) (\d+)", self.before) if s == "13851")
        for k in np.nonzero(touched)[0]:
            box = a[k, 0], b[k, 0], a[k, 1], b[k, 1]
            mask, at, _ = paint.raster(corners[k:k+1], box)
            hit = at[mask & self.changed[box[2]:box[3], box[0]:box[1]]]
            if len(hit):
                x, y, z = abs(hit[0, 0]), *hit[0, 1:]
                if elevator[0] <= 3*k < sum(elevator):
                    self.assertTrue(1.83 < x < 1.97 and abs(y) < .03 and -.352 < z < -.23, (x, y, z))
                    places["elevator"] += 1
                elif .7 < x < 5.52 and z < -.3 and y > .75:
                    places["wing"] += 1
                elif x < 1.97 and 1.1 < y < 1.3 and 3.4 < z < 3.8:
                    places["stabilizer"] += 1
                elif x < .05 and y > 1.8 and 3.8 < z < 4.4:
                    places["fin"] += 1
                elif x < .5 and .85 < y < 1.2 and z < -1.8:
                    places["cowl"] += 1
                else:
                    self.fail(f"Triangle {k} at {x:.2f} {y:.2f} {z:.2f} changed its paint")
        self.assertTrue(all(places.values()), places)

    def test_oil_door_keeps_its_paint(self):
        for x, y in ((1504, 2367), (1788, 1185)):
            self.assertFalse(self.changed[y-62:y+62, x-62:x+62].any())

    def test_no_metal_is_left(self):
        """Fixed leading edges carry the metalness and gloss of the painted skin."""
        verts, index = tables(self.before)
        used, where, normal = coverage(verts, index[106368:106368+175845].reshape(-1, 3))
        x = abs(where[..., 0])
        edges = {
            "wing": used & (x > 1.5) & (x < 3.1) & (where[..., 2] < -.42) & (where[..., 1] > .75),
            "outer wing": used & (x > 3.5) & (x < 5.2) & (where[..., 2] < -.38) & (where[..., 1] > .9),
            "stabilizer": used & (x > .3) & (x < 1.8) & (where[..., 2] > 3.4) & (where[..., 2] < 3.6)
            & (where[..., 1] > 1.1) & (where[..., 1] < 1.3) & (abs(normal[..., 0]) < .8),
        }
        for name, mask in edges.items():
            with self.subTest(name):
                self.assertGreater(mask.sum(), 1000)
                self.assertGreater(np.median(self.old[mask][:, 5]), 140)
                self.assertLess(abs(np.median(self.new[mask][:, 5])-101), 6)
                self.assertGreater((self.new[mask][:, 5] < 125).mean(), .995)
                self.assertGreater(np.median(self.new[mask][:, 6]), 180)


if __name__ == "__main__":
    unittest.main()