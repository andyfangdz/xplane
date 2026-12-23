"""The surface survey must identify displacement, grade and profile independently."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runway_survey as s


def readings():
    code, _ = s.points()
    vals = [(rw.elevation_ft+.002*x+.01*y)*.3048 for rw in s.conditions.RUNWAYS.values()
            for y in s.OFFSETS for x in s.DISTANCES]
    return [1, code, *vals], [2, code, *vals]


class Survey(unittest.TestCase):
    def test_elevated_grid_requires_same_location_command_and_observer(self):
        code, header = s.points("KSLC")
        self.assertNotEqual(code, s.points()[0])
        self.assertEqual(list(s.SALT_LAKE), ["16L", "16R", "17"])
        self.assertIn("40.80745810000, -111.97695650000", header)
        acf = "Aircraft/SR20 G6 Field Trials/s138u/SR20_G6.acf"
        request = s.scene(acf, "KSLC")
        self.assertEqual(request["data"]["runway_start"], dict(airport_id="KSLC", runway="16L"))
        readings_m = [4227*.3048]*1449
        scans = [[n, code, *readings_m] for n in (11, 12)]
        t = s.trial
        state = {t.PAUSED: 1, t.REFS["running"]: [0], t.POS+"groundspeed": 0.,
                 t.MOD+"version": 138, t.POS+"latitude": 40.8074581, t.POS+"longitude": -111.9769565}
        log = dict(status="pass_pending_log_review", field="KSLC", acf=acf, request=request,
                   version=138, checks=[state.copy() for i in range(4)], scans=scans)
        self.assertEqual(list(s.review(log)["profiles"]), list(s.SALT_LAKE))
        for bad in (dict(request=s.scene(acf, "KCDW")), dict(field="OTHER"),
                    dict(field="KCDW"), dict(scans=readings())):
            with self.assertRaises(ValueError):
                s.review(log | bad)
        with self.assertRaises(RuntimeError):
            s.review(log | dict(checks=[state | {t.POS+"longitude": -74.28}]*4))

    def test_require_dedicated_stationary_cold_run_before_and_after_both_sweeps(self):
        t = s.trial
        acf = "Aircraft/SR20 G6 Field Trials/s138a/SR20_G6.acf"
        rw = s.conditions.RUNWAYS["KCDW"]
        state = {t.PAUSED: 1, t.REFS["running"]: [0], t.POS+"groundspeed": 0.,
                 t.MOD+"version": 138, t.POS+"latitude": rw.threshold_latitude,
                 t.POS+"longitude": rw.threshold_longitude}
        log = dict(status="pass_pending_log_review", acf=acf, request=s.electrical.scene(acf, False),
                   version=138, checks=[state.copy() for i in range(4)], scans=readings())
        self.assertEqual(s.review(log)["points"], 1449)
        for extra in (dict(acf=acf.replace("s138", "q138")), dict(status="rejected"),
                      dict(checks=[state]*3), dict(scans=[log["scans"][0]]),
                      dict(request=s.electrical.scene(acf, True))):
            with self.assertRaises(ValueError):
                s.review(log | extra)
        for index, (k, value) in enumerate(((t.PAUSED, 0), (t.REFS["running"], [1]),
                                           (t.POS+"groundspeed", .6), (t.POS+"latitude", 0.))):
            checks = log["checks"].copy()
            checks[index] = {**state, k: value}
            with self.assertRaises(RuntimeError):
                s.review(log | dict(checks=checks))

    def test_roll_envelope_is_independent_of_measured_liftoff(self):
        lanes = {str(side): [4227-.0015*x+.01*side for x in s.DISTANCES] for side in s.OFFSETS}
        original = s.departure_grades(dict(lanes_ft=lanes))
        self.assertEqual(original["samples"], 3*5*85)
        self.assertAlmostEqual(original["worst_roll_pct"], .15)
        self.assertAlmostEqual(original["worst_local_pct"], .15)
        self.assertAlmostEqual(original["largest_change_pp"], 0.)
        lanes["10"][120] += .25
        changed = s.departure_grades(dict(lanes_ft=lanes))
        self.assertAlmostEqual(changed["largest_change_pp"], 1.)
        self.assertAlmostEqual(changed["worst_local_pct"], .4)
        lanes["10"].pop()
        with self.assertRaises(ValueError):
            s.departure_grades(dict(lanes_ft=lanes))

    def test_separate_slope_and_changes_in_grade(self):
        first, second = readings()
        r = s.compare(first, second)
        self.assertEqual(r["points"], 1449)
        for field in s.conditions.RUNWAYS:
            p = r["profiles"][field]
            self.assertAlmostEqual(p["cross_difference_ft"], .2)
            self.assertAlmostEqual(p["summary"]["grade_pct"], .2)
            self.assertAlmostEqual(p["summary"]["residual_range_ft"], 0.)
            self.assertAlmostEqual(s.rollout(p, 1050, 2251)["grade_pct"], .2)
            with self.assertRaises(ValueError):
                s.rollout(p, 1150, 4140)
        for sweep in (first, second):
            sweep[32] += .3048
        self.assertGreater(s.compare(first, second)["profiles"]["KCDW"]["summary"]["residual_range_ft"], .99)

    def test_reject_different_profiles_misses_and_stale_reads(self):
        first, second = readings()
        for values in (first, second[:-1], [2, 13, *second[2:]], [2, second[1], *([0.]*(len(second)-2))]):
            with self.assertRaises(ValueError):
                s.compare(first, values)
        for change in (float("nan"), -9999, first[50]+.012):
            bad = second[:]
            bad[50] = change
            with self.assertRaises(ValueError):
                s.compare(first, bad)
        for values in (first, second):
            values[2:] = [0.]*(len(values)-2)
        with self.assertRaises(ValueError):
            s.compare(first, second)

    def test_uses_displaced_threshold_and_current_geometry(self):
        code, data = s.points()
        fw = s.conditions.RUNWAYS["KCDW"]
        self.assertIn(f"{fw.threshold_latitude:.11f}", data)
        self.assertNotIn(f"{fw.physical_end_latitude:.11f}", data)
        self.assertTrue(0 < code < 2**24)
        self.assertTrue(all(r.length_ft>4000 for r in s.conditions.RUNWAYS.values()))
