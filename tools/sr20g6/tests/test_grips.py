"""Read back the actual grip geometry from a converted aircraft.

Do not rely on an invisible target's bounding box to pick a visible switch.
"""
from itertools import product
import math
import os
from pathlib import Path
import re
import unittest

import click_rays as rays


def linkage(obj):
    """Read the pivot, axis and endpoints on both sides in this object."""
    lines = [row.split() for row in obj.splitlines() if row.lstrip().startswith("ANIM_")]
    positions = {}
    for i, row in enumerate(lines):
        if row[-1] != "sim/cockpit2/controls/total_roll_ratio":
            continue
        mount = tuple(map(float, lines[i-1][1:4]))
        if (lines[i-1][0] != "ANIM_trans" or tuple(map(float, row[1:4])) != (0., 0., -1.)
                or lines[i+6][-1] != "sim/cockpit2/controls/total_pitch_ratio"):
            raise ValueError("Unexpected grip linkage")
        angle = {int(k[1]): float(k[2]) for k in lines[i+1:i+3]}
        displacement = tuple(map(float, lines[i+5][1:4]))
        ends = {int(k[1]): rays.plus(displacement, tuple(map(float, k[2:]))) for k in lines[i+7:i+9]}
        positions[mount[0] > 0] = mount, angle, ends
    return positions


def positions(obj, ranges):
    verts, indices = [], []
    for row in obj.splitlines():
        if row.startswith("VT\t"):
            verts.append(tuple(map(float, row.split()[1:4])))
        elif row.startswith(("IDX\t", "IDX10\t")):
            indices.extend(map(int, row.split()[1:]))
    return [{verts[i] for i in indices[lo:lo+size]} for lo, size in ranges]


def visible_points(right):
    # Local cap, hat and hand positions measured on the visible meshes.
    cap = (-.0019, .1455, .2116) if right else (.0063, .1437, .2079)
    hub = (.00203, .13125, .24244) if right else (.00929, .12941, .23888)
    normal = (.018, .757, .653) if right else (.046, .756, .653)
    rim = rays.minus(hub, rays.scale(normal, .0015))
    for dx, dy in ((0., 0.), (.001, 0.), (-.001, 0.), (0., .001), (0., -.001)):
        yield "ap_disc_trim_interrupt", rays.plus(cap, (dx*2, -dy*.68, dy*1.882))
        for command, ux, uy in (("pitch_trim_down_elec", 0, 1), ("pitch_trim_up_elec", 0, -1),
                                ("aileron_trim_left", -1, 0), ("aileron_trim_right", 1, 0)):
            x, y = .006*ux+dx, .006*uy+dy
            yield command, rays.plus(rim, (x, .653*y, -.757*y))
    yield "yoke_pitch_ratio", (-.001, .062, .232) if right else (.006, .062, .229)


@unittest.skipUnless(os.getenv("SR20_AIRCRAFT"), "Requires generated aircraft")
class LinkedGrips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(os.environ["SR20_AIRCRAFT"])
        cls.cockpit = (root/"SR22_cockpit.obj").read_text(encoding="latin1")
        cls.eyes = rays.eyes(root)
        cls.links = linkage(cls.cockpit)
        console, interior = [(root/f"objects/SR22_int{i}.obj").read_text(encoding="latin1") for i in (1, 2)]
        cls.console = console
        cls.interior = interior
        cls.visible = [linkage(console), linkage(interior)]
        cls.caps = positions(console, [(315453, 4968), (310167, 5286)])
        cls.grips = positions(interior, [(404973, 10377), (394596, 10377)])
        cls.indices = positions(interior, [(415350, 318), (415668, 318)])

    def test_animated_caps_stay_within_both_grip_draw_ranges(self):
        for start, size, base in ((315453, 4968, 315465), (310167, 5286, 310167)):
            commands = [(int(i), int(n)) for i, n in re.findall(r"\bTRIS\s+(\d+) (\d+)", self.console)
                        if start <= int(i) < start+size]
            covered = [k for i, n in commands for k in range(i, i+n)]
            self.assertEqual(sorted(covered), list(range(start, start+size)))
            self.assertRegex(self.console, rf"disconnect_held\s+TRIS\s+{base+432} 324\s+TRIS\s+{base+1188} 642")
            self.assertRegex(self.console, rf"pitch_rocker\s+ANIM_rotate[^\n]+roll_rocker\s+"
                             rf"ANIM_trans[^\n]+\s+TRIS\s+{base+1830} 3126")

    def test_roll_index_rotates_without_pitch_translation(self):
        for side, command, zero in ((False, 415350, -6.84), (True, 415668, -6.57)):
            # Read the added strip immediately after the stationary tab, outside
            # the pitch animation. Compare with the printed zero on the bezel.
            pattern = rf"TRIS\s+{command} 318\s+TRIS\s+(\d+) 12\s+ANIM_begin"
            start = int(re.search(pattern, self.interior)[1])
            points, = positions(self.interior, [(start, 6)])
            self.assertEqual(len(points), 4)
            angle = self.links[side][1]
            line = math.degrees(math.atan2(sum(p[0] for p in points), sum(p[1] for p in points)))
            self.assertAlmostEqual(line+(angle[-1]+angle[1])/2, zero, delta=.2)

    def test_stops_sleeve_overlap_and_takeoff_mark(self):
        self.assertEqual(set(self.links), {False, True})
        for link in self.visible:
            self.assertEqual(link, self.links)
        for side, (_, angle, ends) in self.links.items():
            self.assertEqual(angle[1]-angle[-1], 90.)
            self.assertAlmostEqual(ends[1][2]-ends[-1][2], .15)
            for pos in ends.values():
                self.assertEqual(pos[:2], (0., 0.))
            grip, tab = self.grips[side], self.indices[side]
            # Centroid of distinct vertices at the switch plate above 110 mm.
            points = [v for v in grip | self.caps[side] if v[1] > .110]
            native = math.degrees(math.atan2(sum(v[0] for v in points), sum(v[1] for v in points)))
            self.assertAlmostEqual(native+(angle[1]+angle[-1])/2, -45 if side else 45, delta=.15)
            front = min(v[2] for v in grip)
            edge = max(v[2] for v in tab)
            # The printed strip ends before 153 mm on both models. The
            # first ring behind it is the forward end of the yoke cover.
            sleeve = min(v[2] for v in grip if v[2] > .16)
            self.assertLess(front+ends[1][2], min(v[2] for v in tab))
            self.assertGreater(sleeve+ends[-1][2], edge+.003)
            rest = (ends[-1][2]+ends[1][2])/2
            self.assertAlmostEqual(sleeve+rest-edge, .0688, delta=.0127)
            scale = [v[2] for v in grip if .01 < v[2] < .16]
            self.assertEqual(len(scale), 4)
            self.assertAlmostEqual(max(scale)-min(scale), .13028, delta=.00001)
            self.assertAlmostEqual(rest+(max(scale)+min(scale))/2, edge, delta=.0001)

    def test_switch_faces_and_drag_area(self):
        for roll, pitch in product((-1., -.5, 0., .5, 1.), (-1., 0., 1.)):
            refs = {"sim/cockpit2/controls/total_pitch_ratio": pitch, "sr20g6/field/enabled": 1,
                    "sim/cockpit2/controls/total_roll_ratio": roll, "sr20g6/field/standby_device": 1}
            targets = list(rays.active(self.cockpit, refs))
            for side, (mount, angles, ends) in self.visible[0].items():
                angle = angles[-1]+(roll+1)*(angles[1]-angles[-1])/2
                dz = ends[-1][2]+(pitch+1)*(ends[1][2]-ends[-1][2])/2
                for command, point in visible_points(side):
                    p = rays.rotated(rays.plus(point, (0., 0., dz)), (0., 0., -1.), angle)
                    for eye in self.eyes:
                        with self.subTest(roll=roll, pitch=pitch, side=side, cmd=command, eye=eye):
                            d, hit = rays.pick(targets, eye, rays.plus(mount, p))
                            self.assertIsNotNone(hit)
                            self.assertEqual(hit.split("/")[-1], command)
                            self.assertTrue(.9 < d < 1.)
