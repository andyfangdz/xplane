"""Tie approach seeds to two loaded terrain sweeps without editing airport data."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import surveyed_roundout as sr


def survey():
    s = sr.runway_survey
    z = {"KCDW": 173.8892, "KEWR": 6.5856, "KHPN": 419.9135}
    samples = [(z[site]+.01*cross-.002*along)*.3048
               for site in s.GRIDS["KCDW"] for cross in s.OFFSETS for along in s.DISTANCES]
    rw, t = s.GRIDS["KCDW"]["KCDW"], s.trial
    readings = {t.PAUSED: 1, t.POS+"groundspeed": 0., t.MOD+"version": 138, t.REFS["running"]: [0],
                t.POS+"latitude": rw.threshold_latitude, t.POS+"longitude": rw.threshold_longitude}
    acf = "Aircraft/SR20 G6 Field Trials/s138k/SR20_G6.acf"
    return dict(status="pass_pending_log_review", acf=acf, request=s.scene(acf, "KCDW"), version=138,
                checks=[readings.copy() for _ in range(4)], scans=[[i, s.points()[0], *samples] for i in (1, 2)])


class Approach(unittest.TestCase):
    def test_order_and_explicit_heights(self):
        packet = survey()
        rows = list(sr.plan(packet))
        self.assertEqual(list(sr.plan(packet, True)), rows[::-1])
        expected = {"KCDW": "173.89", "KEWR": "6.59", "KHPN": "419.91"}
        self.assertEqual(len(rows), 12)
        for field in expected:
            cases = [r for r in rows if r[r.index("--field")+1] == field]
            self.assertCountEqual([r[r.index("--roundout-ft")+1] for r in cases], ["35", "40", "45", "50"])
            for r in cases:
                self.assertIn("--envelope", r)
                self.assertEqual(r[r.index("--runway-ft")+1], expected[field])
        self.assertEqual(sr.landing_conditions.RUNWAYS["KHPN"].elevation_ft, 437.)

    def test_mismatched_survey_rejected(self):
        a = survey()
        for bad in (dict(field="KSLC"), dict(version=137), dict(scans=a["scans"][:1])):
            with self.assertRaises(ValueError):
                list(sr.plan(dict(a, **bad)))
        a["scans"][1][8] += .011
        with self.assertRaises(ValueError):
            list(sr.plan(a))

    def test_runway_and_station_checks(self):
        profile = dict(runway="16", lanes_ft={"0": [420.01]})
        self.assertEqual(sr.threshold({"KHPN": profile}, "KHPN"), 420.01)
        for bad in (dict(runway="34"), dict(lanes_ft={0: []}), dict(lanes_ft={0: [float("inf")]}),
                    dict(lanes_ft={0: [352.]})):
            with self.assertRaises(ValueError):
                sr.threshold({"KHPN": dict(profile, **bad)}, "KHPN")

    def test_wrong_seed_rejected(self):
        profiles = sr.profiles_from(survey())
        packet = dict(field="KHPN", roundout_ft=50., acf=sr.TRIAL, version=138, envelope=True, weight_lb=3150,
                      cg="mid", crosswind_kt=0, requested_oat_c=None, qnh_hpa=None, isa_dev_c=0., runway_ft=437.)
        with self.assertRaises(ValueError):
            sr.configured(packet, profiles)


if __name__ == "__main__":
    unittest.main()
