"""Pressure and geometry guards for the MD302 card."""
from hashlib import sha256
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cockpit_audit as audit
import cockpit_controls as controls
import standby_flight as airborne
from standby_card import check_captures, judge


def sequence():
    data = {}
    for key, delta in (("lit", 0), ("local_up", 1), ("local_down", 0), ("differ", 1), ("primary_down", -1)):
        data[key] = dict(pilot=29.92 + min(delta, 0) * .01, local=29.92 + delta * .01,
                         alt=170 + delta * 9, primary=170 + min(delta, 0) * 9, mode=2)
    for name, mode in (("both_out", 4), ("keep", 3), ("off", 0), ("restored_power", 2)):
        data[name] = dict(mode=mode, showing=int(mode != 0), on_battery=int(mode in (3, 4)), countdown_s=58)
    return data


class Standby(unittest.TestCase):
    def test_capture_sequence_and_integrity(self):
        basic = ["lit", "keep", "restored_power"]
        ground = basic + ["targets", "local_up", "both_out", "off"]
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            for air, version, labels in ((True, 138, basic), (False, 137, ground),
                                         (False, 138, ground + ["menu", "failure", "recovered"])):
                images = {}
                for name in labels:
                    payload = name.encode()
                    (folder / (name + ".png")).write_bytes(payload)
                    images[name] = {"sha256": sha256(payload).hexdigest()}
                log = dict(version=version, captures=images)
                check_captures(folder, log, air)
                for name in labels:
                    with self.subTest(name=name, version=version, air=air):
                        image = images.pop(name)
                        with self.assertRaisesRegex(ValueError, "capture set"):
                            check_captures(folder, log, air)
                        images[name] = image
                (folder / "keep.png").write_bytes(b"off")
                with self.assertRaisesRegex(ValueError, "capture: keep"):
                    check_captures(folder, log, air)

    def test_airborne_feeds_and_glass(self):
        sample = dict(fuses=0, device=1, showing=1, draws=20, charge_pct=99.8, knob_page=0,
                      failed=0, pilot=29.92, local=29.92, alt=6000, primary=5997, standby=130,
                      kias=130, copilot=130, field_kias=130, field_kcas=132, pressure=101325.,
                      tas_mps=132*airborne.t.MPS, sound=340.294, alternate=0, blockage=0,
                      ias_override=1, ias_active=1)
        for label, a, b in airborne.SEQUENCE:
            s = dict(sample, a=a, b=b, breakers=a+b, mode=2+a*b, on_battery=a*b)
            self.assertTrue(airborne.valid(s, a, b), label)
            for key, wrong in (("mode", 4), ("draws", 0), ("a", 1-a), ("on_battery", 1-a*b),
                               ("standby", 133), ("alt", 6030), ("knob_page", 5), ("failed", 1)):
                with self.subTest(feed=label, key=key):
                    self.assertFalse(airborne.valid(s | {key: wrong}, a, b))

    def test_command_responses(self):
        self.assertEqual(judge(sequence()), [])
        for key, knob, wrong in (("local_up", "pilot", 29.93), ("local_up", "alt", 170),
                                 ("local_down", "local", 29.93), ("differ", "primary", 179),
                                 ("primary_down", "local", 29.92), ("both_out", "countdown_s", 60),
                                 ("keep", "on_battery", 0), ("off", "showing", 1)):
            with self.subTest(key=key, knob=knob):
                samples = sequence()
                samples[key][knob] = wrong
                self.assertTrue(judge(samples))

    def test_visible_hull_and_pick_surface_use_same_shaft(self):
        # Perspective from the installed left seat through the centre of
        # the cap must reach the disk inside its radius, at every detent.
        eye = (-.250, 1.825, -.100)
        cap = controls._standby_point(0., 0., 13.8)
        centre = controls._standby_point(0., 0., 15.)
        normal = (0., controls._SIN, controls._COS)
        self.assertAlmostEqual(math.hypot(*normal), 1.)
        direction = [a - b for a, b in zip(eye, cap)]
        dist = .0012 / sum(a*b for a, b in zip(direction, normal))
        hit = [a + dist*b for a, b in zip(cap, direction)]
        self.assertLess(math.dist(hit, centre), .001)
        for point in controls._standby_ring(6.35, 13.2, 48, teeth=.35):
            self.assertLess(math.dist(centre, point), .009)
        obj = ("POINT_COUNTS 1 0 0 1\nVT 0 0 0 0 1 0 0 0\nIDX 0\n")
        mesh = controls._Mesh(obj)
        mesh.obj += controls._standby_target(mesh)
        knob, push = audit.parse_obj(mesh.finish())
        self.assertEqual(knob["center"], [-.290, 1.381, -.757])
        self.assertEqual(knob["triangles"], 96)
        self.assertEqual(knob["kind"], "command_knob")
        self.assertEqual(push["center"], knob["center"])
        self.assertEqual(push["triangles"], 48)
        self.assertEqual(push["targets"], ["sr20g6/field/standby_push"])

    def test_grip_animation(self):
        m = controls._Mesh("POINT_COUNTS 0 0 0 0\n")
        text = controls._standby_knob(m)
        self.assertIn("sr20g6/field/standby_detent", text)
        self.assertIn("ANIM_keyframe_loop\t16", text)
        self.assertIn("ANIM_rotate_key\t16 -360", text)
        self.assertLess(max(m.indices), len(m.points))
        for point in m.points:
            values = [float(s) for s in point.split()[1:]]
            self.assertAlmostEqual(math.hypot(*values[3:6]), 1., places=6)
            self.assertTrue(all(0 <= x <= 1 for x in values[6:]))


if __name__ == "__main__":
    unittest.main()
