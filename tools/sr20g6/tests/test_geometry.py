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
    def test_wing_tip(self):
        def shell(x, z):
            return geo.shell((x, 1, z, 0, 0, -1, 0, 0))

        self.assertEqual(shell(5.00, 0)[0], 5.00)
        self.assertEqual(shell(0, -2.5)[2], -2.5)  # the cowl keeps its length
        self.assertAlmostEqual(shell(5.7439899, 0)[0], 19.15 * 0.3048)
        self.assertEqual(shell(-5.5, 0)[0], -shell(5.5, 0)[0])

    def test_blade_radius_and_normals(self):
        root = (0, 0.18, 0, 0, 1, 0, 0, 0)
        self.assertEqual(root, geo.blade(root, 1))
        tip = geo.blade((0.6, 0.8, 0.03, 0, 0.8, 0.6, 0.2, 0.3), 1)
        self.assertAlmostEqual(hypot(*tip[:2]), 0.9398)
        self.assertAlmostEqual(hypot(*tip[3:6]), 1)
        self.assertEqual(tip[2], 0.03)
        self.assertEqual(tip[6:], (0.2, 0.3))

    def test_blade_tip_is_round(self):
        # At the donor's end row the corners fall back and the middle stays.
        def end(q, angle=0):
            s, c = 0.99, -0.06223+0.03837*q
            x, y = c*cos(angle)-s*sin(angle), s*cos(angle)+c*sin(angle)
            x, y, *_ = geo.tip((x, y, 0.05, -sin(angle), cos(angle), 0, 0, 0), angle)
            return x*cos(angle)+y*sin(angle), y*cos(angle)-x*sin(angle)

        self.assertAlmostEqual(end(0)[1], 0.99)
        self.assertLess(end(1)[1], 0.935)
        self.assertLess(end(-1)[1], 0.935)
        rows = [end(i/20) for i in range(-20, 21)]
        self.assertTrue(all(a[0] < b[0] for a, b in zip(rows, rows[1:])))
        self.assertTrue(all(a[1] < b[1] for a, b in zip(rows[:20], rows[1:21])))
        for a, b in zip(end(0.5), end(0.5, 2*radians(120))):
            self.assertAlmostEqual(a, b)
        inside = (0.05, 0.9, 0.04, 0, 0, 1, 0, 0)
        self.assertEqual(geo.tip(inside, 0), inside)

    def test_gear_sockets(self):
        socket = (0, 0, -0.02, 0, 1, 0, 0, 0)
        for part in (1, 2, "nose"):
            self.assertEqual(geo.gear(socket, part), socket)
        leg = [geo.gear((0, 0, -i/1000, 0, 0, 1, 0, 0), "nose")[2] for i in range(820)]
        self.assertTrue(all(a > b for a,b in zip(leg, leg[1:])))
        self.assertAlmostEqual(leg[-1], -0.819 + geo.NOSE_DZ)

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
        self.assertEqual(sum(draws.values()), len(indices) - 3012 - 90)
        self.assertNotIn(74511, draws)
        self.assertNotIn(337557, draws)
        self.assertTrue(all(start+n <= len(indices) and n % 3 == 0 for start,n in draws.items()))
        self.assertEqual(draws[383685], result["trim_triangles"] * 3)
        self.assertGreater(result["trim_triangles"], 400)
        self.check_pitch_groups(rows)
        # Two flap skins and six hinge straps.
        self.assertEqual(rows.count("ANIM_rotate_key\t32\t32") + rows.count("ANIM_rotate_key\t32\t-32"), 8)
        lamps = [r.split() for r in rows if r.startswith("LIGHT_PARAM\t") or r.lstrip().startswith("LIGHT_PARAM ")]
        self.assertTrue(all(abs(float(r[2])) > 5 for r in lamps if r[1].startswith("airplane_landing")))
        self.assertEqual([r[9] for r in lamps if r[1].startswith("airplane_strobe")], ["25000cd"]*8)

        # The chin skin is closed: every edge of the new patch has two triangles.
        lamp = {i for a, b in geo.CHIN_LAMP for i in range(a, b, 3)}
        uses, patch = {}, set()
        for i in range(106368, 282213, 3):
            tri = [vertices[k][:3] for k in indices[i:i+3]]
            if len(set(tri)) == 3:
                for edge in (frozenset(e) for e in zip(tri, tri[1:]+tri[:1])):
                    uses[edge] = uses.get(edge, 0) + 1
                    if i in lamp:
                        patch.add(edge)
        self.assertGreater(len(patch), 400)
        self.assertEqual({uses[edge] for edge in patch}, {2})

        def group(start):
            return [vertices[i][:3] for i in indices[start:start+draws[start]]]

        for start in [369393, 374157, 378921]:
            self.assertEqual(draws[start], 4764)
            self.assertAlmostEqual(max(hypot(x,y) for x,y,z in group(start)), 37*0.0254)
        wing = [x for x,y,z in group(77523)]
        self.assertAlmostEqual(max(wing)-min(wing), 38.3*0.3048, places=5)
        # In the neutral position only the fixed hinge cant rotates the rudder.
        # Leave out the static wick, its own range in the same draw. It ends
        # 186 mm behind the trailing edge.
        cant = radians(20.691799)
        rudder = [vertices[i][:3] for i in indices[25101:32337]]
        tail = 4.4636898 + max(y*sin(cant)+z*cos(cant) for x,y,z in rudder)
        for start, height in [(99246, 1.3298301), (353373, 1.33)]:
            hub_z, = [z for x,y,z in pivots if y == height]
            front = hub_z + min(z for x,y,z in group(start))
            self.assertEqual(round((tail-front)/0.3048, 1), 26.0)
        # The ACF propeller sits at the drawn blade sockets.
        self.assertAlmostEqual((hub_z+0.033)/0.3048 + 1.148293972, geo.SETTINGS["_blad/0/_part_z"], places=3)

        # Test a separating plane z - 0.2*y. This accounts for the aftmost
        # blade sections being near the hub, not down at wheel height. Bound
        # downward reach by distance from the hub throughout rotation/pitch.
        mount, = [p for p in pivots if p[1] == 0.74838001]
        caster, = [p for p in pivots if p[1] == -0.36954999]
        axle, = [p for p in pivots if p[1] == -0.15482]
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
        for n in (*range(16), 3.9):
            pitch = radians(5.0002026 * n/10)
            nose_z = mount[2] + (caster[1]+axle[1])*sin(pitch) + (caster[2]+axle[2])*cos(pitch)
            # Exact at the parked deflection. The leg swings through the rest.
            self.assertAlmostEqual(main_z[0]-nose_z, 7.26*0.3048, places=6 if n == 3.9 else None,
                                   delta=None if n == 3.9 else 0.052)
            nose = mount[2] - slope*mount[1]
            nose += min(y*sin(pitch) + z*cos(pitch) - slope*(y*cos(pitch)-z*sin(pitch))
                        for y,z in pant+leg)
            self.assertGreater((nose - disk)/hypot(1, slope), 0.02)


if __name__ == "__main__":
    unittest.main()
