import itertools
import math
import os
from pathlib import Path
import unittest

import click_rays as rays

FIELD = "sr20g6/field/"
STATE = {FIELD+"enabled": 1, FIELD+"standby_device": 1, "sim/cockpit2/engine/actuators/mixture_ratio[0]": 1}


class Rays(unittest.TestCase):
    def test_nesting_visibility_and_click_through(self):
        mesh = """VT 0 0 0
VT 0 1 0
VT 1 0 0
IDX 0
IDX 1
IDX 2
ANIM_begin
ANIM_trans 2 0 0 2 0 0
ANIM_begin
ANIM_rotate_begin 0 0 1 rotation
ANIM_rotate_key 2 180
ANIM_rotate_key 0 0
ANIM_rotate_end
ATTR_manip_command hand example/inner
TRIS 0 3
ANIM_end
ANIM_hide 0.5 1.5 hidden
ATTR_manip_command hand example/outer
TRIS 0 3
ANIM_end
ANIM_begin
ANIM_trans 1.5 0 .5 1.5 0 .5
ANIM_show 0.5 1.5 blocked
ATTR_manip_noop
TRIS 0 3
ANIM_end
ANIM_begin
ANIM_trans 1.5 0 .75 1.5 0 .75
ATTR_manip_none
TRIS 0 3
ANIM_end"""
        def target(x, **state):
            hits = list(rays.active(mesh, dict(rotation=1, **state)))
            return rays.pick(hits, (x, .2, 1), (x, .2, 0))[1]
        self.assertEqual(target(1.8), "example/inner")
        self.assertEqual(target(1.8, blocked=1), "ATTR_manip_noop")
        self.assertEqual(target(2.2), "example/outer")
        self.assertIsNone(target(2.2, hidden=1))


@unittest.skipUnless(os.getenv("SR20_AIRCRAFT"), "Requires generated aircraft")
class Cabin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(os.environ["SR20_AIRCRAFT"])
        cls.obj = (root/"SR22_cockpit.obj").read_text(encoding="utf8")
        cls.eyes = rays.eyes(root)

    def test_switches_breakers_and_controls(self):
        for pitch, roll, lever in itertools.product((-1, 0, 1), (-1, 0, 1), (0., .55, 1.)):
            refs = STATE | {"sim/cockpit2/controls/total_pitch_ratio": pitch,
                            "sim/cockpit2/controls/total_roll_ratio": roll,
                            "sim/cockpit2/engine/actuators/throttle_beta_rev_ratio[0]": lever}
            targets = list(rays.active(self.obj, refs))
            wanted = {FIELD+"cabin_light_"+mode for mode in ("auto", "off", "on")}
            wanted.update((FIELD+"fuel_release", "sim/ice/alternate_static_port", "sim/autopilot/take_off_go_around"))
            breakers = {t.command for t in targets if t.command.startswith(FIELD+"cb_")}
            self.assertEqual(len(breakers), 47)
            controls = {"sim/autopilot/ap_disc_trim_interrupt", "sim/flight_controls/aileron_trim_left",
                        "sim/flight_controls/aileron_trim_right", "sim/flight_controls/pitch_trim_down_elec",
                        "sim/flight_controls/pitch_trim_up_elec"}
            for command in controls:
                self.assertEqual(sum(t.command == command for t in targets), 2, command)
            self.assertTrue(wanted.issubset({t.command for t in targets}))
            for t in targets:
                if t.command in wanted | breakers | controls:
                    for eye in self.eyes:
                        with self.subTest(pitch=pitch, roll=roll, lever=lever, eye=eye, cmd=t.command):
                            self.assertEqual(rays.pick(targets, eye, t.center)[1], t.command)

    def test_standby_knob_face(self):
        # Sample where the button and ring are painted, not at the
        # centre of the (hollow) rotary target's bounding rectangle.
        sine = .256
        cosine = math.sqrt(1-sine*sine)
        targets = list(rays.active(self.obj, STATE))
        for i in range(16):
            a = math.tau*(i+.25)/16
            for r, command in ((.002, "standby_push"), (.00525, "standby_right")):
                x, y = r*math.cos(a), r*math.sin(a)-.004
                aim = (-.28961+x, 1.38144+y*cosine+.0138*sine, -.77222-y*sine+.0138*cosine)
                for eye in self.eyes:
                    with self.subTest(i=i, radius=r, eye=eye):
                        d, first = rays.pick(targets, eye, aim)
                        self.assertEqual(first, FIELD+command)
                        self.assertTrue(.995 < d < 1.)
