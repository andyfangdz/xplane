"""Check the SR20 conversion without redistributing aircraft data."""
from hashlib import sha256
from math import cos, hypot, radians, sin
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import geometry as geo


class Exterior(unittest.TestCase):
    def test_cowl_and_tip(self):
        def shell(x, z):
            return geo.shell((x, 1, z, 0, 0, -1, 0, 0))

        self.assertEqual(shell(5.00, 0)[0], 5.00)
        self.assertEqual(shell(0, -1.31)[2], -1.31)
        self.assertAlmostEqual(shell(5.7439899, 0)[0], 19.15 * 0.3048)
        self.assertEqual(shell(-5.5, 0)[0], -shell(5.5, 0)[0])
        self.assertAlmostEqual(shell(0, -2.5)[2] + 2.5, geo.NOSE_SHIFT)
        z = [shell(0, -i / 1000)[2] for i in range(1300, 2500)]
        self.assertTrue(all(a > b for a, b in zip(z, z[1:])))

    def test_blade_radius_and_normals(self):
        root = (0, 0.18, 0, 0, 1, 0, 0, 0)
        self.assertEqual(root, geo.blade(root, 1))
        tip = geo.blade((0.6, 0.8, 0.03, 0, 0.8, 0.6, 0.2, 0.3), 1)
        self.assertAlmostEqual(hypot(*tip[:2]), 0.9398)
        self.assertAlmostEqual(hypot(*tip[3:6]), 1)
        self.assertEqual(tip[2], 0.03)
        self.assertEqual(tip[6:], (0.2, 0.3))

    def test_gear_sockets_and_fairing(self):
        socket = (0, 0, -0.02, 0, 1, 0, 0, 0)
        for part in (1, 2, "nose"):
            self.assertEqual(geo.gear(socket, part), socket)
        self.assertEqual(geo.gear(socket, "pant"), socket)
        profile = [geo.gear((0, 0, -i/1000, 0, 0, 1, 0, 0), "pant")[2] for i in range(210)]
        self.assertTrue(all(a > b for a,b in zip(profile, profile[1:])))

    def test_propeller_animation(self):
        self.check_pitch_groups(list(geo.pitch_groups()))

    def check_pitch_groups(self, rows):
        starts = [i for i,row in enumerate(rows) if "prop_pitch_deg[0]" in row]
        self.assertEqual(len(starts), 3)
        for n,i in enumerate(starts):
            axis = tuple(map(float, rows[i].split()[1:4]))
            self.assertAlmostEqual(axis[0], -sin(radians(120*n)))
            self.assertAlmostEqual(axis[1], cos(radians(120*n)))
            self.assertEqual(axis[2], 0)
            keys = [tuple(map(float,row.split()[1:])) for row in rows[i+1:i+5]]
            self.assertEqual(keys, [(-180,0), (6.5,0), (23.1,16.6), (180,16.6)])
            self.assertEqual(rows[i+5], "ANIM_rotate_end")
            self.assertEqual(rows[i+7], f"TRIS {369393 + 4764*n} 4764")

    def test_donor_guard(self):
        with TemporaryDirectory() as name:
            pkg = Path(name)
            obj = pkg / "objects/SR22_exterior.obj"
            obj.parent.mkdir()
            obj.write_text("unknown")
            with self.assertRaisesRegex(ValueError, "Unknown"):
                geo.convert(pkg)
            (pkg / "Cirrus SR22.acf").touch()
            with self.assertRaisesRegex(ValueError, "donor"):
                geo.convert(pkg)
            self.assertEqual(obj.read_text(), "unknown")

    @unittest.skipUnless(os.environ.get("SR20_STOCK_ACF"), "Set SR20_STOCK_ACF to check real OBJ8")
    def test_local_copy(self):
        with TemporaryDirectory() as name:
            package = Path(name)
            objects = package / "objects"
            objects.mkdir()
            source = Path(os.environ["SR20_STOCK_ACF"]).parent / "objects"
            for file in ("SR22_exterior.obj", "ext.png"):
                shutil.copyfile(source / file, objects / file)
            result = geo.convert(package)
            rows = (objects / "SR22_exterior.obj").read_text().splitlines()
            self.assertEqual(sha256((objects / "ext.png").read_bytes()).hexdigest(), geo.ALBEDO)
            self.assertEqual(sha256((source / "SR22_exterior.obj").read_bytes()).hexdigest(), geo.EXTERIOR)
            with self.assertRaises(ValueError):
                geo.convert(package)

        vertices, indices, draws, pivots = [], [], {}, []
        depth = 0
        for row in rows:
            parts = row.split()
            if not parts:
                continue
            cmd, *args = parts
            if cmd == "POINT_COUNTS":
                counts = list(map(int, args))
            elif cmd == "VT":
                vertices.append(tuple(map(float, args)))
            elif cmd.startswith("IDX"):
                indices.extend(map(int, args))
            elif cmd == "TRIS":
                draws[int(args[0])] = int(args[1])
            elif cmd == "ANIM_trans":
                pivots.append(tuple(map(float, args[:3])))
            elif cmd == "ANIM_begin":
                depth += 1
            elif cmd == "ANIM_end":
                depth -= 1
                self.assertGreaterEqual(depth, 0)
        self.assertEqual(depth, 0)
        self.assertEqual(rows.count("\tTRIS\t351459 1020"), 2)
        self.assertEqual(sum("sr20g6/field/halo_level" in r for r in rows), 1)
        self.assertEqual(sum("generic_lights_brightness_ratio[10]" in r for r in rows), 1)
        self.assertEqual(sum("sr20g6/field/ground_lit" in r for r in rows), 1)
        self.assertEqual(rows[-6:-3], ["ANIM_begin",
                                       "ANIM_hide\t-0.5 0.5 sr20g6/field/electrics_ready",
                                       "ANIM_hide\t-0.5 0.5 sr20g6/field/ground_lit"])
        self.assertEqual(rows[-1], "ANIM_end")
        tips = [r.split() for r in rows if r.startswith("LIGHT_SPILL_CUSTOM\t")]
        self.assertEqual([r.split() for r in rows[-3:-1]], tips)
        self.assertEqual({float(r[1]) for r in tips}, {-5.74, 5.74})
        for row in tips:
            self.assertEqual(row[9:12], ["0", "-1", "0"])
        self.assertEqual(counts, [len(vertices), 0, 0, len(indices)])
        self.assertTrue(0 <= min(indices) <= max(indices) < len(vertices))
        self.assertEqual(sum(draws.values()), len(indices) - 3012)
        self.assertNotIn(74511, draws)
        self.assertTrue(all(start+n <= len(indices) and n % 3 == 0 for start,n in draws.items()))
        self.assertEqual(draws[383685], result["trim_triangles"] * 3)
        self.assertGreater(result["trim_triangles"], 400)
        self.check_pitch_groups(rows)
        self.assertTrue({"ANIM_rotate_key\t32\t32", "ANIM_rotate_key\t32\t-32"} <= set(rows))

        def group(start):
            return [vertices[i][:3] for i in indices[start:start+draws[start]]]

        for start in [369393, 374157, 378921]:
            self.assertEqual(draws[start], 4764)
            self.assertAlmostEqual(max(hypot(x,y) for x,y,z in group(start)), 37*0.0254)
        wing = [x for x,y,z in group(77523)]
        self.assertAlmostEqual(max(wing)-min(wing), 38.3*0.3048, places=5)
        # In the neutral position only the fixed hinge cant rotates the rudder.
        cant = radians(20.691799)
        tail = 4.4636898 + max(y*sin(cant)+z*cos(cant) for x,y,z in group(22749))
        for start, height in [(99246, 1.3298301), (353373, 1.33)]:
            hub_z, = [z for x,y,z in pivots if y == height]
            front = hub_z + min(z for x,y,z in group(start))
            self.assertAlmostEqual(tail-front, 26*0.3048, places=4)

        # Test a separating plane z - 0.2*y. This accounts for the aftmost
        # blade sections being near the hub, not down at wheel height. Bound
        # downward reach by distance from the hub throughout rotation/pitch.
        mount, = [p for p in pivots if p[1] == 0.74838001]
        caster, = [p for p in pivots if p[1] == -0.36954999]
        axle, = [p for p in pivots if p[1] == -0.15482]
        travel = [float(row.split()[-1]) for row in rows if row.startswith("ANIM_trans_key ")]
        self.assertEqual(len(travel), 16)
        # The original OBJ uses a 100 mm deflection key for the nominal
        # stance. Main strut rotations about Z leave the wheelbase unchanged.
        main_x = []
        main_z = []
        for root_y, hub_y in [(0.66947001,-0.42921999), (0.67098999,-0.43075001)]:
            root, = [p for p in pivots if p[1] == root_y]
            hub, = [p for p in pivots if p[1] == hub_y]
            main_x.append(root[0] + hub[0])
            main_z.append(root[2] + hub[2])
        self.assertAlmostEqual(main_x[1]-main_x[0], 9.10*0.3048)
        self.assertAlmostEqual(main_z[0], main_z[1])
        slope = 0.2
        blade_bound = max(max(0.033,z) + abs(x*cos(axis)+y*sin(axis))*sin(radians(16.6))
                          + slope*hypot(x,y,z-0.033)
                          for n in range(3) for axis in [radians(n*120)]
                          for x,y,z in group(369393+4764*n))
        disk = hub_z - slope*1.33 + blade_bound
        # Worst forward reach of each fairing vertex for any caster up to 90 degrees.
        pant = [(y+caster[1], caster[2]-hypot(x, min(0,z))) for x,y,z in group(326253)]
        leg = [(y,z) for x,y,z in group(322911)]
        for n,aft in enumerate(travel):
            pitch = radians(5.0002026 * n/10)
            nose_z = mount[2] + aft + (caster[1]+axle[1])*sin(pitch) + (caster[2]+axle[2])*cos(pitch)
            self.assertAlmostEqual(main_z[0]-nose_z, 7.26*0.3048, places=6)
            nose = mount[2] + aft - slope*mount[1]
            nose += min(y*sin(pitch) + z*cos(pitch) - slope*(y*cos(pitch)-z*sin(pitch))
                        for y,z in pant+leg)
            self.assertGreater((nose - disk)/hypot(1, slope), 0.02)


if __name__ == "__main__":
    unittest.main()
