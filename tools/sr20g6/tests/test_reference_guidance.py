"""Synthetic 1 Hz traces for aggregate SR20 AFCS checks."""
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_guidance as guidance
import reference_garmin as g
from test_reference_garmin import export


def segment(x, y, n):
    return [dict(roll_mode=x, pitch_mode=y, afcs=1., kias=98., roll_cmd=0., pitch_cmd=0.,
                 bank=0., pitch=0., fpm=0., new_run=False) for _ in range(n)]


def entry():
    return segment("LVL", "LVL", 4)+segment("HDG", "LVL", 5)


def approach():
    return [{**s, "fpm": -500. if i < 11 else 300., "gps_vvi": -500. if i < 9 else 50.,
             "pct": .8, "rpm": 2500., "map_inhg": 19., "gph": 9.,
             "pa_ft": abs(i-9)*5., "pitch_cmd": (-3. if i < 7 else 7.)}
            for i, s in enumerate(segment("LOCa", "GS", 6)+segment("GA", "GA", 11))]


class Guidance(unittest.TestCase):
    def test_two_directions_and_no_assumption_that_either_survives(self):
        rows = entry()+segment("LVL", "LVL", 5)+segment("LVL", "FLCIAS", 8)
        report = guidance.assess([(1, rows), (2, entry()[:4]+segment("ROL", "VS", 5))])
        self.assertEqual(report["counts"]["retained"], 2)
        self.assertEqual(report["switches"]["events"], 3)
        self.assertEqual(report["switches"]["files"], 2)
        self.assertEqual(report["level"]["LVL/FLCIAS"]["measurements"]["observed_s"]["median"], 8)
        self.assertEqual(report["level"]["HDG/LVL"]["events"], 1)

    def test_clock_gaps_short_runs_and_nonstandard_codes(self):
        for k in range(1, 9):
            for key, value in (("new_run", True), ("afcs", 5.), ("pitch_mode", "ALT")):
                rows = entry()
                rows[k][key] = value
                self.assertFalse(guidance.assess([(1, rows)])["level"])
        for speed in (math.nan, 59.9, 180.1):
            rows = entry()
            rows[4]["kias"] = speed
            self.assertFalse(guidance.assess([(1, rows)])["level"])

    def test_departure_counts_only_a_first_climbing_transition_after_to(self):
        rows = segment("TO", "TO", 25)+segment("HDG", "FLCIAS", 6)
        for i, r in enumerate(rows):
            r.update(pa_ft=230.+max(0, i-5)*20., gs_kt=20. if i <= 5 else 87.,
                     rpm=2500., fpm=800., afcs=0., pitch_cmd=7.)
        summary = guidance.assess([(1, rows)])["departures"]["HDG/FLCIAS"]
        for key in ("events", "files", "devices", "within_50", "off_both", "five_seconds"):
            self.assertEqual(summary[key], 1)
        self.assertEqual(summary["measurements"]["gain_ft"]["median"], 400.)
        for i, key, value in [(25, "kias", 54.), (25, "fpm", -130.), (22, "new_run", True),
                              (25, "pa_ft", math.nan), (21, "gs_kt", 21.), (25, "rpm", 1800.)]:
            other = rows.copy()
            other[i] = {**rows[i], key: value}
            self.assertFalse(guidance.assess([(7, other)])["departures"])
        rows[25]["roll_mode"] = "unexpected label"
        result = guidance.assess([(1, rows)])["departures"]
        self.assertEqual(list(result), ["unclassified"])
        self.assertEqual(result["unclassified"]["five_seconds"], 0)

    def test_clock_and_coupling_are_independent_gates(self):
        rows = approach()
        rows[-1]["afcs"] = 0.
        rows[-1]["gph"] = math.nan
        data = guidance.assess([(1, rows)])
        self.assertEqual(data["ga_preceding"], {"LOCa/GS": 1})
        self.assertEqual(data["counts"]["remains_coupled"], 0)
        self.assertEqual(data["counts"]["seven_at_zero"], 0)
        self.assertEqual(data["counts"]["seven_after_one"], 1)
        obs = data["ga"]["measurements"]
        self.assertEqual(obs["fpm_positive_s"]["median"], 5.)
        self.assertEqual(obs["gps_vvi_positive_s"]["median"], 3.)
        self.assertEqual(obs["pa_drop_ft"]["median"], 15.)
        self.assertNotIn("t+10_gph", obs)
        for key, value in (("new_run", True), ("pitch_mode", "ALT"), ("bank", 18.)):
            rows = approach()
            rows[7][key] = value
            self.assertFalse(guidance.assess([(1, rows)])["ga_status"])
        for flag in (0., 5., math.nan):
            rows = approach()
            rows[6]["afcs"] = flag
            status = guidance.assess([(1, rows)])
            self.assertEqual(status["ga_status"], {"off" if flag == 0. else "unclassified": 1})
            self.assertEqual(status["ga"]["events"], 0)

    def test_reordered_fields_duplicate_file_no_raw_labels_or_identifiers(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.dict(g.COLUMNS, guidance.EXTRA):
                raw = export(entry()+segment("LVL", "LVL", 4)+segment("PRIVATE", "VS", 5))
            for name in ("a", "b"):
                (root/(name+".csv")).write_bytes(raw)
            result = guidance.analyze([root])
            self.assertEqual(result["input"]["duplicate_files"], 1)
            self.assertEqual(result["level"]["unclassified"]["events"], 1)
            self.assertEqual(result["level"]["HDG/LVL"]["events"], 1)
            text = json.dumps(result, allow_nan=False)
            for part in ("SYNTHETIC_ID", "PRIVATE", "2025-", "10:11", tmp):
                self.assertNotIn(part, text)
            (root/"c.csv").write_bytes(raw.replace(b"PichC", b"PitchC"))
            with self.assertRaises(ValueError):
                guidance.analyze([root])


if __name__ == "__main__":
    unittest.main()
