import json
from pathlib import Path
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET

import telemffb_profile as field


def surface(input_axis, trim):
    return input_axis + (1 - abs(input_axis)) * trim


class TestProfile(unittest.TestCase):
    def test_control_observations(self):
        # Neutral and +/- 10% input, trim -0.017. Both elevator halves agree.
        for axis, elevator in ((0, .1785), (.1, -2.23225), (-.1, 1.66065)):
            d = surface(axis, -.017 * field.PITCH_DOWN)
            self.assertAlmostEqual(d * (-25 if d > 0 else -15), elevator, places=5)
        for axis, left in ((0, .125), (.1, 1.3625), (-.1, -1.1375)):
            self.assertAlmostEqual(surface(axis, .01) * 12.5, left)

    def test_neutral_error_bounds(self):
        s = field.settings()
        points = json.loads(s["joystick_trim_follow_curve_y"])["curves"][0]["points"]
        self.assertTrue(all(a["offs"] < b["offs"] for a, b in zip(points, points[1:])))
        gain = float(s["joystick_trim_follow_gain_physical_x"])
        for i in range(-1000, 1001):
            trim = i / 1000
            j = min((i + 1000) // 20, 99)
            a, b = points[j:j+2]
            offset = a["offs"] + (b["offs"] - a["offs"]) * (trim - a["t"]) / (b["t"] - a["t"])
            t = trim * (field.PITCH_UP if trim > 0 else field.PITCH_DOWN)
            self.assertLess(abs(surface(-offset, t)), .00005)
            self.assertLess(abs(surface(-gain * trim, trim * field.ROLL)), .029)
            self.assertGreaterEqual(offset * trim, 0)

    def test_scope(self):
        self.assertTrue(re.match(field.MODEL, field.AIRCRAFT))
        for other in ("Cirrus SR20 (G1000)", "Cirrus SR-22", field.AIRCRAFT + " copy"):
            self.assertIsNone(re.match(field.MODEL, other))
        for e in field.entries():
            self.assertEqual(e.findtext("sim"), "XPLANE")
            self.assertEqual(e.findtext("model"), field.MODEL)

    def test_rollback(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "userconfig_v3.xml"
            original = b"<TelemFFB_v3>\r\n<!--keep--><models><model>Cirrus SR20.*</model></models>\r\n</TelemFFB_v3>"
            path.write_bytes(original)
            backup = field.install(path)
            self.assertEqual(backup.read_bytes(), original)
            changed = path.read_bytes()
            self.assertTrue(field.installed(changed))
            self.assertIsNone(field.install(path))
            self.assertEqual(ET.fromstring(changed).find("models/model").text, "Cirrus SR20.*")
            path.write_bytes(changed + b"\r\n")
            with self.assertRaises(ValueError):
                field.restore(path, backup)
            path.write_bytes(changed)
            field.restore(path, backup)
            self.assertEqual(path.read_bytes(), original)
            with self.assertRaises(ValueError):
                field.patched(changed.replace(b"CENTER", b"OTHER"))
            with self.assertRaises(ValueError):
                field.patched(b"<unsupported/>")


if __name__ == "__main__":
    unittest.main()
