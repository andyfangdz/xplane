"""Offline checks of the fire extinguisher and the bolster blanks."""
from math import hypot
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cabin_details as cabin
import caps


ROWS = (b"I\r\n1200 Version\r\nACF\r\n\r\n"
        b"P _obja/0/_obj_flags 4\r\nP _obja/0/_v10_att_file_stl Glass.obj\r\n"
        b"P _obja/1/_obj_flags 13\r\nP _obja/1/_v10_att_file_stl SR22_int1.obj\r\n"
        b"P _obja/1/_v10_att_z_acf_prt_ref 1.5\r\n"
        b"P _obja/count 2\r\nP acf/_disc 12\r\n")


LEVER = ("\tANIM_begin\n\tANIM_trans\t0 0 0\n\tANIM_rotate_begin\t1\t0\t-0\tsim/x/o2_valve_on\n"
         "\tANIM_rotate_key\t0\t-5\n\tANIM_rotate_end\n\tTRIS\t3 3\n\tANIM_end\n")
OTHER = LEVER.replace("o2_valve_on", "flaps")
LAMPS = "".join(f"\tATTR_light_level\t0\t1\tlaminar/sr22/annunciators/o2_{i}\t1250\n\tTRIS\t{36*i} 36\n" for i in range(8))


def console(count):
    """Triangles in the switch housing, and one beside it."""
    points = [cabin.plate(x, 0, 3) for x in (0, 1, 2)]*count+[cabin.plate(x, 0, 3) for x in (0, 1, 12)]
    rows = ["VT\t"+"\t".join(map(str, (*p, 0, 0, 1, 0, 0))) for p in points]
    ids = [str(i) for i in range(len(points))]
    for i in range(0, len(ids), 10):
        part = ids[i:i+10]
        rows += ["\t".join(["IDX10", *part])] if len(part) == 10 else [f"IDX\t{k}" for k in part]
    return "\n".join(rows)+"\n"+OTHER+LEVER


class CabinDetails(unittest.TestCase):
    def check(self, mesh):
        for v in mesh.vertices:
            self.assertAlmostEqual(hypot(*v[3:6]), 1, places=6)
            self.assertTrue(0 < v[6] < 1 and 0 < v[7] < 1)
        self.assertEqual(len(mesh.indices) % 3, 0)
        for i in range(0, len(mesh.indices), 3):
            a, b, c = (mesh.vertices[k] for k in mesh.indices[i:i+3])
            normal = caps.cross(cabin.add(b[:3], a[:3], -1), cabin.add(c[:3], a[:3], -1))
            self.assertGreater(hypot(*normal), 1e-10)
            for v in (a, b, c):
                # Clockwise as seen from outside.
                self.assertLess(cabin.dot(normal, v[3:6]), 0)

    def test_meshes(self):
        mesh = cabin.model()
        self.check(mesh)
        self.assertLess(len(mesh.indices)//3, 1500)
        obj = cabin.obj8(mesh)
        # X-Plane misreads exponents in vertex rows.
        self.assertFalse([r for r in obj.splitlines() if r.startswith("VT") and "e" in r])
        self.assertIn(f"POINT_COUNTS\t{len(mesh.vertices)}\t0\t0\t{len(mesh.indices)}\n", obj)
        self.assertEqual(obj.count("\nVT\t"), len(mesh.vertices))
        self.assertEqual(obj.count("\nIDX\t"), len(mesh.indices))
        self.assertTrue(obj.endswith(f"TRIS\t0 {len(mesh.indices)}\n"))

    def test_extinguisher_size_and_place(self):
        mesh = cabin.Mesh()
        cabin.extinguisher(mesh)
        points = [v[:3] for v in mesh.vertices]
        along = [cabin.dot(cabin.add(p, cabin.FOOT, -1), cabin.AXIS) for p in points]
        # 10.25 by 2.6 in, plus the bent lever's half thickness.
        self.assertAlmostEqual(max(along)-min(along), .2604, delta=.002)
        self.assertAlmostEqual(2*cabin.RADIUS, .0660, delta=.0005)
        for lo, hi, limits in zip(map(min, *points), map(max, *points),
                                  # Wall, pedal sweep; floor duct, door sill; pedals, holder.
                                  ((-.597, -.516), (.99, 1.12), (-1.035, -.760))):
            self.assertGreater(lo, limits[0])
            self.assertLess(hi, limits[1])

    def test_blanks_cover_the_switch_area(self):
        for x0, x1, z0, z1, lift in cabin.BLANKS:
            mesh = cabin.Mesh()
            cabin.blank(mesh, x0, x1, z0, z1, lift)
            self.check(mesh)
            for x, y, z, *_ in mesh.vertices:
                self.assertTrue(x0 <= x <= x1 and z0 <= z <= z1)
                self.assertAlmostEqual(y, cabin.crown(z)[0], delta=.0025)
            area = sum(abs((b[0]-a[0])*(c[2]-a[2])-(c[0]-a[0])*(b[2]-a[2]))/2
                       for a, b, c in ((mesh.vertices[k] for k in mesh.indices[i:i+3])
                                       for i in range(0, len(mesh.indices), 3)))
            self.assertAlmostEqual(area, (x1-x0)*(z1-z0), places=9)
            left, top, right, bottom = cabin.BLANK
            for *_, u, v in mesh.vertices:
                self.assertTrue(left <= u*cabin.SIZE[0] <= right and top <= (1-v)*cabin.SIZE[1] <= bottom)

    def test_oxygen_blank(self):
        mesh = cabin.Mesh()
        cabin.oxygen_blank(mesh)
        self.check(mesh)
        area = 0
        for i in range(0, len(mesh.indices), 3):
            a, b, c = ([cabin.dot(cabin.add(mesh.vertices[k][:3], cabin.PLATE, -1), axis)*1000
                        for axis in ((1, 0, 0), cabin.PLATE_UP, cabin.PLATE_NORMAL)] for k in mesh.indices[i:i+3])
            area += abs((b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1]))/2
            for x, y, height in (a, b, c):
                self.assertTrue(-27.4001 <= x <= 17.2001 and -24.2001 <= y <= 24.4001)
                self.assertTrue(-.3001 <= height <= .4501)
        # The whole outline, with no overlap and without the two screws.
        self.assertAlmostEqual(area, 38.*48.6+6.6*35.2, places=5)
        left, top, right, bottom = cabin.CONSOLE
        for *_, u, v in mesh.vertices:
            self.assertTrue(left < u*cabin.SIZE[0] < right and top < (1-v)*cabin.SIZE[1] < bottom)

    def test_oxygen_switch_is_taken_out(self):
        self.assertEqual(cabin.without_lever("a\n"+OTHER+LEVER+OTHER), "a\n"+OTHER+OTHER)
        self.assertEqual(cabin.without_lamps("a\n"+LAMPS+"b\n"), "a\nb\n")
        for wrong in (OTHER, LEVER+LEVER):
            with self.assertRaises(ValueError):
                cabin.without_lever(wrong)
        with self.assertRaises(ValueError):
            cabin.without_lamps(LAMPS[60:])
        before = console(5)
        after = cabin.without_housing(before, 5)
        ids = lambda text: [int(k) for r in text.splitlines() if r.startswith("IDX") for k in r.split()[1:]]
        self.assertEqual(ids(after), [k//3*3 for k in range(15)]+[15, 16, 17])
        self.assertEqual([r for r in after.splitlines() if not r.startswith("IDX")],
                         [r for r in before.splitlines() if not r.startswith("IDX")])
        with self.assertRaises(ValueError):
            cabin.without_housing(before)

    def test_textures(self):
        color, normal = cabin.textures()
        self.assertEqual((color.size, normal.size), (cabin.SIZE,)*2)
        self.assertEqual((color.mode, normal.mode), ("RGB", "RGBA"))
        again = cabin.textures()
        self.assertEqual(color.tobytes(), again[0].tobytes())
        # The blank is plain: no metal and a mean normal that points straight up.
        area = normal.crop(cabin.BLANK)
        red, green, metal, gloss = area.split()
        self.assertEqual((metal.getextrema(), gloss.getextrema()), ((0, 0), (cabin.BLANK_GLOSS,)*2))
        for channel in (red, green):
            data = list(channel.getdata())
            self.assertAlmostEqual(sum(data)/len(data), 128, delta=1)

    def test_attachment(self):
        out = cabin.attach(ROWS)
        new = (b"P _obja/2/_obj_flags 13\r\nP _obja/2/_v10_att_file_stl SR20_cabin.obj\r\n"
               b"P _obja/2/_v10_att_z_acf_prt_ref 1.5\r\n")
        self.assertEqual(out.count(new+b"P _obja/count 3\r\n"), 1)
        # Nothing else changes.
        self.assertEqual(out.replace(new, b"").replace(b"count 3", b"count 2"), ROWS)
        for bad in (out, b"", ROWS+b"P _obja/2/_obj_flags 1\r\n", ROWS.replace(b"int1", b"int9")):
            with self.assertRaises(ValueError):
                cabin.attach(bad)

    def test_convert(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root/"objects").mkdir()
            (root/cabin.ACF).write_bytes(ROWS)
            panel = root/caps.PANEL
            (root/cabin.CLICKS).write_text(LEVER)
            (root/"objects/SR22_int1.obj").write_text(console(cabin.HOUSING_TRIANGLES))
            (root/"objects/Indicator_Lights.obj").write_text(LAMPS)
            panel.write_text("TRIS 0 3\n")
            with self.assertRaises(ValueError):
                cabin.convert(root)
            self.assertEqual((root/cabin.ACF).read_bytes(), ROWS)
            panel.write_text(caps.REFS[1])
            result = cabin.convert(root)
            self.assertLess(result["triangles"], 1500)
            for path in (root/cabin.CLICKS, root/"objects/SR22_int1.obj", root/"objects/Indicator_Lights.obj"):
                self.assertNotIn("o2_", path.read_text())
            with Image.open(root/"objects/SR20_cabin.png") as im:
                self.assertEqual(im.size, cabin.SIZE)
            self.assertTrue((root/"objects/SR20_cabin_NML.png").is_file())
            with self.assertRaises(ValueError):
                cabin.convert(root)


if __name__ == "__main__":
    unittest.main()
