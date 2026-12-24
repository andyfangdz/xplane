"""Exercise instrument markings, OBJ8 geometry and optional donor XLua."""

from hashlib import sha256
from math import cos, tau
import os
from pathlib import Path
import re
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageChops, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import avionics as panel


def _hit(eye, point, triangles):
    """Distance along an eye-to-button ray, with 1 at the button itself."""
    def sub(a, b):
        return tuple(x-y for x, y in zip(a, b))

    def det(a, b, c):
        return sum(a[i]*(b[i-2]*c[i-1]-b[i-1]*c[i-2]) for i in range(3))

    nearest = float("inf")
    ray = sub(point, eye)
    for a, b, c in triangles:
        u, v, offset = sub(b, a), sub(c, a), sub(eye, a)
        d = det(u, v, ray)
        if abs(d) < 1e-9:
            continue
        x, y = det(offset, v, ray)/d, det(u, offset, ray)/d
        t = -det(u, v, offset)/d
        if x >= -1e-9 and y >= -1e-9 and x+y <= 1+1e-9 and t > 0:
            nearest = min(nearest, t)
    return nearest


class Instruments(unittest.TestCase):
    def _disconnect_hits(self, obj, indices):
        vertices = [tuple(float(k)*1000 for k in r.split()[1:4])
                    for r in obj.splitlines() if r.startswith("VT\t")]

        def triangles(first, count):
            return [tuple(vertices[k] for k in indices[i:i+3])
                    for i in range(first, first+count, 3)]

        # ACF pilot eye (-.82,2.05,.82 ft) in each moving grip frame,
        # millimeters. Neutral pitch and roll positions 0, -1 and +1.
        for start, center, eyes in (
            (4914, (7,143,208), ((26,472,741), (309,359,741), (-267,391,741))),
            (4788, (-2,145,211), ((-310,793,745), (128,841,745), (-665,532,745))),
        ):
            first, count = re.search(
                rf"TRIS\s+{start} 126\s+ATTR_manip_command\s+hand\s+"
                r"sim/autopilot/ap_disc_trim_interrupt[^\n]*\s+TRIS\s+(\d+) (\d+)", obj).groups()
            button = triangles(int(first), int(count))
            hull = triangles(start, 126)
            x, y, z = center
            for eye in eyes:
                for dx in range(-3,4):
                    for dz in range(-3,4):
                        target = x+dx, y, z+dz
                        self.assertLess(_hit(eye, target, button), min(1, _hit(eye, target, hull)))

    def test_instrument_fields(self):
        other = b"I\r\n1200 Version\r\nACF\r\nP acf/_num_cylinders 4\r\n"
        rows = b"".join(f"P acf/_{key} 1\r\n".encode() for key in panel.LIMITS)
        result = panel._instrument_fields(other + rows)
        self.assertTrue(result.startswith(other))
        self.assertEqual(result.count(b"\r\n"), (other + rows).count(b"\r\n"))
        self.assertEqual(result, panel._instrument_fields(result))
        values = {key: float(value) for _, key, value in
                  (row.split() for row in result[len(other):].decode().splitlines())}
        for key, target in (("Vfe1_kts", 150), ("Vfem_kts", 110), ("Vbg_kts", 100),
                            ("Vx_kts", 81), ("Vy_kts", 96), ("red_hi_pwr", 215),
                            ("red_lo_oilP", 25), ("green_lo_oilP", 55),
                            ("green_hi_oilP", 95), ("red_hi_oilP", 115),
                            ("green_hi_CHT", 435), ("red_hi_CHT", 465),
                            ("red_hi_oilT", 235), ("green_hi_FF", 21)):
            self.assertEqual(values["acf/_" + key], target)
        for malformed in (other, rows + rows, rows.replace(b" 1\r", b" invalid\r")):
            with self.assertRaises(ValueError):
                panel._instrument_fields(malformed)

    def test_automatic_flight_control_options_replace_only_the_two_donor_bits(self):
        flag = b"P acf/_TOGA_discos_servos 1"
        stall = b"P acf/_ESP_stall_discrete 0"
        prefix = b"I\r\n1200 Version\r\nACF\r\nP acf/_disc 12\r\n"
        tail = b"\r\nP acf/_AP_overspeed_prot 1\r\n"
        raw = prefix+flag+tail+stall+b"\n"
        actual = panel._native_afcs(raw)
        self.assertEqual(actual, prefix+flag[:-1]+b"0"+tail+stall[:-1]+b"1\n")
        for contents in (actual, prefix+tail, raw+flag, raw+stall, raw.replace(stall, b""),
                         raw.replace(flag, b""), raw.replace(flag, flag+b"0")):
            with self.assertRaises(ValueError):
                panel._native_afcs(contents)

    def test_standby(self):
        im = Image.new("RGBA", (86, 1024), (8, 9, 10, 11))
        panel._standby(im)
        clear = (255, 255, 255, 0)
        white = (255, 255, 255, 255)
        green = (121, 229, 95, 255)
        yellow = (232, 219, 16, 255)
        red = (255, 0, 0, 255)
        for kts, left, right in ((61, clear, clear), (63, white, clear),
                                 (70, white, clear), (72, white, green),
                                 (109, white, green), (111, green, green),
                                 (163, green, green), (165, yellow, yellow),
                                 (200, yellow, yellow), (202, red, red)):
            y = round(1014 + (kts - 30) * (216 - 1014) / (220 - 30))
            self.assertEqual(im.getpixel((3, y)), left)
            self.assertEqual(im.getpixel((9, y)), right)
            self.assertEqual(im.getpixel((15, y)), (8, 9, 10, 11))

    def test_native_rheostats(self):
        text = "ATTR_cockpit_device G1000_PFD1 4 -1 1\nATTR_cockpit_device G1000_MFD 1 -1 1\n"
        self.assertEqual(panel._displays(text), "ATTR_cockpit_device G1000_PFD1 6 1 1\n"
                         "ATTR_cockpit_device G1000_MFD 3 1 1\n")
        with self.assertRaises(ValueError):
            panel._displays(text.splitlines()[0])

    def test_panel_registration_comes_from_the_aircraft(self):
        row = b"P acf/_descrip x\r\nP acf/_tailnum N123AB\r\nP acf/_disc 12\r\n"
        self.assertEqual(panel._registration(row), "N123AB")
        for bad in (b"", row+row, row.replace(b"N123AB", b""), row.replace(b"N123AB", b"n 1")):
            with self.assertRaises(ValueError):
                panel._registration(bad)

    def test_left_panel_loses_the_schedule_without_a_patch(self):
        # Ideal stripes with the donor's period and a shade from side to side.
        im = Image.new("RGB", (395, 750))
        im.putdata([(round((45+x*.05)*(1+.25*cos(tau*(y*.1133-x*.1018)))),)*3
                    for y in range(750) for x in range(395)])
        clean = im.copy()
        draw = ImageDraw.Draw(im)
        for x, y in ((80, 383), (150, 395), (200, 430), (300, 440), (250, 455)):
            draw.rectangle((x, y, x+12, y+9), (190, 190, 190))
        panel._weave(im)
        box = (76, 380, 322, 468)
        self.assertLess(max(im.crop(box).getdata())[0], 90)
        # Outside the letters nothing may change.
        self.assertEqual(im.getpixel((140, 410)), clean.getpixel((140, 410)))
        for outside in ((0, 0, 395, 380), (0, 468, 395, 750), (0, 380, 76, 468), (322, 380, 395, 468)):
            self.assertEqual(im.crop(outside).tobytes(), clean.crop(outside).tobytes())
        before = im.copy()
        panel._identity(im, "N123AB")
        changed = ImageChops.difference(before, im).getbbox()
        # Clear of the category placard, the key plate and the panel's edge.
        self.assertGreaterEqual(changed[0], 128)
        self.assertGreaterEqual(changed[1], 380)
        self.assertLessEqual(changed[2], 332)
        self.assertLessEqual(changed[3], 610)
        self.assertEqual(before.crop((60, 520, 177, 628)).tobytes(), im.crop((60, 520, 177, 628)).tobytes())

    @unittest.skipUnless(os.getenv("SR20_STOCK_ACF"), "Set SR20_STOCK_ACF to test a local donor")
    def test_local_donor(self):
        donor = Path(os.environ["SR20_STOCK_ACF"])
        with TemporaryDirectory() as temp:
            package = Path(temp)
            for relative in (*panel._STOCK, "plugins/xlua/init.lua"):
                dst = package / relative
                dst.parent.mkdir(exist_ok=True, parents=True)
                copyfile(donor.parent / relative, dst)
            copyfile(donor, package / "SR20_G6.acf")
            panel.convert(package)
            for rel, digest in panel._STOCK.items():
                actual = sha256((package / rel).read_bytes()).hexdigest()
                if rel == panel.cockpit_controls.SCREEN_BASE:
                    self.assertEqual(actual, digest)
                    with Image.open(package / rel) as im:
                        self.assertEqual(im.convert("RGBA").getextrema(), ((0, 0),)*3 + ((255, 255),))
                else:
                    self.assertNotEqual(actual, digest)
            for rel in (panel._COCKPIT, panel._PANEL, panel._CONSOLE):
                obj = (package / rel).read_text(encoding="latin1")
                self.assertEqual(obj.count("ANIM_begin"), obj.count("ANIM_end"))
                self.assertNotIn("tks_", obj)
                self.assertNotIn("switch/ice_", obj)
                nv, ni = map(int, re.search(r"POINT_COUNTS\s+(\d+)\s+0\s+0\s+(\d+)", obj).groups())
                self.assertEqual(obj.count("\nVT\t"), nv)
                indices = [int(v) for line in obj.splitlines() if line.startswith("IDX")
                           for v in line.split()[1:]]
                self.assertEqual(len(indices), ni)
                self.assertTrue(all(0 <= v < nv for v in indices))
                for start, length in re.findall(r"\bTRIS\s+(\d+)\s+(\d+)", obj):
                    self.assertLessEqual(int(start)+int(length), ni)
                    self.assertEqual(int(length) % 3, 0)
                if rel == panel._COCKPIT:
                    self.assertEqual(re.findall(r"^TEXTURE\s+(.+)$", obj, re.M),
                                     [panel.cockpit_controls.SCREEN_BASE])
                    self.assertEqual(obj.count("ATTR_cockpit_device\tSR20_MD302 0 -1 1"), 1)
                    self.assertEqual(obj.count("ATTR_cockpit\t1000"), 1)
                    self._disconnect_hits(obj, indices)
                    for cmd in ("autopilot/ap_disc_trim_interrupt", "flight_controls/pitch_trim_up_elec",
                                "flight_controls/pitch_trim_down_elec", "flight_controls/aileron_trim_left",
                                "flight_controls/aileron_trim_right"):
                        self.assertEqual(obj.count("sim/"+cmd+"\t"), 2)
                    for cmd in ("sim/ice/alternate_static_port", "sim/autopilot/take_off_go_around",
                                "sim/flight_controls/door_toggle_3", "sr20g6/field/fuel_release"):
                        self.assertEqual(obj.count(cmd+"\t"), 1)
                elif rel == panel._CONSOLE:
                    self.assertIn("sr20g6/field/fuel_guard_open", obj)
                else:
                    self.assertIn("sim/cockpit2/switches/alternate_static_air_ratio", obj)
                if rel != panel._PANEL:
                    anim = obj.split("laminar/sr22/switch/boost_pump\n")[1].split("ANIM_rotate_end")[0]
                    self.assertEqual(anim.count("ANIM_rotate_key"), 2)
            lua = (package / panel._LUA).read_text(encoding="latin1")
            self.assertNotIn("simDR_tks_", lua)
            self.assertNotIn("boost_pump_prime", lua)
            if interpreter := os.getenv("SR20_LUA51"):
                test = Path(__file__).with_name("avionics.lua").resolve()
                subprocess.run([interpreter, test], cwd=package, check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
