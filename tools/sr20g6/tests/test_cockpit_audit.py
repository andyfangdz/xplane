"""The cockpit manipulator audit: its parser, its pinned checklist and, when
a built aircraft is at hand, the audit itself."""
import os
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import cockpit_audit  # noqa: E402

# A converted package (staging folder or trial copy) built from this tree.
AIRCRAFT = Path(os.environ.get("SR20_AIRCRAFT", "-"))
XPLANE = Path(os.environ.get("XPLANE_PATH", r"D:\X-Plane 12"))

OBJ = """I
800
OBJ
POINT_COUNTS 6 0 0 6
VT 0 0 0 0 1 0 0 0
VT 1 0 0 0 1 0 0 0
VT 0 1 0 0 1 0 0 0
VT 0 0 1 0 1 0 0 0
VT 1e-1 0 1 0 1 0 0 0
VT 0 1 1 0 1 0 0 0
IDX 0
IDX 1
IDX 2
IDX 3
IDX 4
IDX 5
ATTR_manip_command\thand\tsim/flight_controls/flaps_down\tFlaps down
TRIS 0 3
ANIM_begin
ANIM_trans 1 2 3 1 2 3 0 1 none
ATTR_manip_command_switch_up_down\tup_down\tsim/electrical/battery_1_on\tsim/electrical/battery_1_off\tBattery 1
ATTR_manip_wheel 1
TRIS 3 3
ANIM_end
ATTR_manip_none
TRIS 0 3
"""

# The checklist controls the audit must find. Add, never silently drop.
PINNED = [
    "BAT 1 switch", "BAT 2 switch", "ALT 1 switch", "ALT 2 switch", "AVIONICS switch",
    "Ignition / starter key", "Throttle", "Mixture", "Fuel selector",
    "Fuel selector OFF release", "Boost pump", "Flaps", "Pitot heat",
    "Alternate induction air", "Alternate static source", "Parking brake", "CAPS handle",
    "CAPS cover and pin", "Autopilot engage", "Autopilot lateral modes",
    "Autopilot vertical modes", "Autopilot LVL", "AP disconnect / trim interrupt",
    "Electric pitch trim", "Electric roll trim", "NAV lights", "Strobe lights",
    "Landing lights", "INSTRUMENT dimmer", "Display backup", "Cabin doors",
    "Cabin fan / air conditioning", "Audio panel COM select", "Standby altimeter setting",
    "Standby control push", "Circuit breakers",
]


class Parser(unittest.TestCase):
    def test_manipulators_targets_and_centres(self):
        m = cockpit_audit.parse_obj(OBJ)
        self.assertEqual([x["kind"] for x in m], ["command", "command_switch_up_down"])
        self.assertEqual(m[0]["targets"], ["sim/flight_controls/flaps_down"])
        self.assertEqual(m[0]["tooltip"], "Flaps down")
        self.assertEqual(m[1]["targets"], ["sim/electrical/battery_1_on", "sim/electrical/battery_1_off"])
        self.assertEqual(m[1]["wheel"], 1.0)
        self.assertEqual(m[0]["center"], [0.333, 0.333, 0.0])
        # Exponent numbers and the static animation offset.
        self.assertEqual(m[1]["center"], [1.033, 2.333, 4.0])
        self.assertEqual(m[1]["triangles"], 1)

    def test_checks_existence_and_writability(self):
        manip = dict(kind="drag_axis", targets=["sim/a[0]", "sim/b"])
        self.assertEqual(cockpit_audit.check(manip, set(), {"sim/a": True, "sim/b": False}), ["sim/b"])
        manip = dict(kind="command", targets=["sim/c", "sim/d"])
        self.assertEqual(cockpit_audit.check(manip, {"sim/c"}, {}), ["sim/d"])


class Checklist(unittest.TestCase):
    def test_pinned_controls(self):
        self.assertEqual([c for c, _, _ in cockpit_audit.CHECKLIST], PINNED)

    @unittest.skipUnless((AIRCRAFT / "SR20_G6.acf").is_file() and XPLANE.is_dir(),
                         "set SR20_AIRCRAFT to a package built from this tree")
    def test_built_aircraft(self):
        result = cockpit_audit.audit(AIRCRAFT, XPLANE)
        self.assertEqual(result["object"], "SR22_cockpit.obj")
        self.assertEqual(result["gaps"], [])
        self.assertEqual(result["broken"], [])
        found = {r["control"] for r in result["checklist"] if r["manipulators"]}
        expected = set(PINNED)
        if any("sr20g6/field/vent_panel" in m["targets"] for m in result["manipulators"]):
            expected.update(c for c, _, _ in cockpit_audit.VENTS)
        self.assertEqual(found, expected)
        self.assertGreaterEqual(len(result["manipulators"]), 220 + 47 + 2)
        baro, = [m for m in result["manipulators"] if "sr20g6/field/standby_right" in m["targets"]]
        self.assertEqual(baro["kind"], "command_knob")
        self.assertEqual(baro["targets"], ["sr20g6/field/standby_right", "sr20g6/field/standby_left"])
        self.assertEqual(baro["center"], [-.290, 1.381, -.757])
        breakers = {t for m in result["manipulators"] for t in m["targets"] if "/cb_" in t}
        self.assertEqual(len(breakers), 47)


if __name__ == "__main__":
    unittest.main()
