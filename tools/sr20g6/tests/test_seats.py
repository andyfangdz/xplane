"""SR20 cockpit position relative to the unchanged donor object mounts."""
import os
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import package


def coordinates(text, key):
    return [tuple(map(float, line.replace(",", "").split()[1:])) for line in text.splitlines()
            if line.split()[:1] == [key]]


class Seats(unittest.TestCase):
    original = b"P acf/_cgY 1.25\r\nP acf/_cgZ -0.50\r\n"
    vr = "A\n1100\nVRCONFIG\n" + (
        "BEGIN_TELEPORT_HOTSPOT SITTING seat\n AABB -1, 0 0 1, 1 1\n PRESET_XYZ 0 .2 .3\n"
        "END_TELEPORT_HOTSPOT\n")*4

    def test_use_original_plane_maker_yz_in_metres_and_keep_box_extents(self):
        output = package.anchor_seats(self.vr, self.original)
        self.assertEqual(coordinates(output, "REF_POINT_ACF"), [(.381, -.1524)])
        self.assertNotIn(",", output)
        self.assertEqual(coordinates(output, "AABB"), coordinates(self.vr, "AABB"))
        self.assertEqual(coordinates(output, "PRESET_XYZ"), coordinates(self.vr, "PRESET_XYZ"))
        with self.assertRaises(ValueError):
            package.anchor_seats(output, self.original)
        for malformed in (self.vr.replace("AABB", "bounds"), self.vr.replace("-1,", "2,")):
            with self.assertRaises(ValueError):
                package.anchor_seats(malformed, self.original)
        with self.assertRaises(ValueError):
            package.anchor_seats(self.vr, self.original*2)

    @unittest.skipUnless(os.getenv("SR20_STOCK_ACF"), "Requires installed SR22")
    def test_stock_coordinates_remain_unchanged_in_cabin(self):
        acf = Path(os.environ["SR20_STOCK_ACF"])
        source = acf.read_bytes()
        text = acf.with_name(acf.stem+"_vrconfig.txt").read_text(encoding="utf8")
        anchored = package.anchor_seats(text, source)
        self.assertEqual(coordinates(anchored, "REF_POINT_ACF"), [(0., .01524)])
        for kind in ("AABB", "PRESET_XYZ", "PRESET_PSI", "PRESET_THE", "PRESET_PHI"):
            self.assertEqual(len(coordinates(text, kind)), 4)
            self.assertEqual(coordinates(text, kind), coordinates(anchored, kind))
        self.assertEqual(text.split("BEGIN_MANIP")[1:], anchored.split("BEGIN_MANIP")[1:])
        if not os.getenv("SR20_AIRCRAFT"):
            return
        trial = Path(os.environ["SR20_AIRCRAFT"])
        if not (trial/package.ACF).exists():
            return
        candidate = (trial/package.ACF).read_bytes()
        def mounts(data):
            return re.findall(rb"^P _obja/\d+/_v10_att_.*$", data, re.MULTILINE)
        self.assertTrue(mounts(source))
        self.assertEqual(mounts(source), mounts(candidate))
        self.assertEqual((trial/"SR20_G6_vrconfig.txt").read_text(encoding="utf8"), anchored)
