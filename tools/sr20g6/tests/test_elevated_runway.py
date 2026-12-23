"""No alternate pavement can replace an original high-field takeoff."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import elevated_runway as alt


class AlternateTest(unittest.TestCase):
    acf = "Aircraft/SR20 G6 Field Trials/q138u/SR20_G6.acf"

    def test_standard_request_only_moves_to_seventeen(self):
        for day in ("ISA", "30"):
            for weight in (2600, 3150):
                card = alt.capture(self.acf, 138, weight, day)
                self.assertFalse(card["pavement"]["release_eligible"])
                original = alt.takeoff.request(self.acf, card["requested_oat_c"], alt.QNH, "KSLC")
                self.assertEqual(original["data"]["runway_start"]["runway"], "16L")
                original["data"]["runway_start"]["runway"] = "17"
                original["data"]["weather"]["definition"].update(
                    latitude_in_degrees=40.7989268, longitude_in_degrees=-111.9620876)
                self.assertEqual(card["request"], original)
                self.assertAlmostEqual(card["expected_pa_ft"], 4227.)
                self.assertAlmostEqual(card["requested_oat_c"], 30. if day == "30" else 6.63054)

    def test_restores_after_exception(self):
        primary = alt.takeoff.RUNWAYS["KSLC"]
        with self.assertRaisesRegex(ValueError, "Unexpected primary"):
            with alt.alternate():
                self.assertAlmostEqual(alt.takeoff.RUNWAYS["KSLC"][3], 179.99621, places=4)
                with alt.alternate():
                    self.fail("Nested geometry change accepted")
        self.assertEqual(alt.takeoff.RUNWAYS["KSLC"], primary)

    def test_reject_wrong_build_and_regular_gate(self):
        for key, value in (("acf", self.acf.replace("q138u", "r138u")), ("day", "22"),
                           ("version", 137), ("weight", 2900)):
            data = dict(acf=self.acf, day="30", version=138, weight=2600)
            data[key] = value
            with self.assertRaises(ValueError):
                alt.capture(**data)
        a = alt.capture(self.acf, 138, 2600, "ISA")
        a.update(acf=self.acf, trace=[{}], after={alt.takeoff.c.LOCK: 0, alt.takeoff.t.PAUSED: 1})
        with self.assertRaisesRegex(ValueError, "invalid start"):
            alt.runway_gate.check_capture("supplement", "takeoff", a)
