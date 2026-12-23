"""Exercise the static operating-point review independently of X-Plane."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import static_power as s  # noqa: E402
import meter_balance  # noqa: E402


def sweep(targets=s.TARGETS):
    log = dict(starter_seen=True, version=137, restore_errors=[], mixture=.8, idle={"stable": True})
    rows = log["trace"] = [dict(phase="post_start", time=1, interruptions=1)]
    for i, target in enumerate(targets, 1):
        for j in range(60):
            row = dict.fromkeys(s.FIELDS+s.TEMPS, 1.)
            row.update(phase=f"step_{target}", time=i*20+j/5, rpm=target, oil_f=130, oil_psi=75, oat_c=20,
                       mixture=.8, version=137, pump=0, interruptions=1, key=3, throttle=.3,
                       battery=[1, 1], generators=[1, 1], avionics=1, path_override=0, paused=0,
                       applied=1, drift_m=.1, groundspeed=.01, gear=[1, 1, 1], running=1, active=1,
                       coupled=1, throttle_override=1, prop_override=1)
            rows.append(row)
    rows.append(dict(phase="idle", time=400, mixture=1., interruptions=1))
    return log


class StaticComparison(unittest.TestCase):
    @staticmethod
    def metered(period=.201):
        log = sweep(s.SERIES["upper"])
        log.update(series="upper", watch_tanks=True)
        for i, row in enumerate(log["trace"][1:-1]):
            row.update(time=2+i*period, tanks=1, right_kg=65., left_kg=70.-(i//5)*7*6*s.t.KG/3600,
                       delivered_gph=7., gph=6.93)
        return log

    def test_parked_mass_excludes_the_first_debit(self):
        log = self.metered()
        summary = meter_balance.parked(log)
        self.assertEqual(summary["updates"], 47)
        self.assertAlmostEqual(summary["tank_kg"], 46*7*6*s.t.KG/3600)
        self.assertAlmostEqual(summary["mean_step_s"], 1.005)
        self.assertAlmostEqual(summary["debit_error_pct"], 0.)
        self.assertAlmostEqual(summary["gauge_error_pct"], -1.)
        self.assertAlmostEqual(summary["tank_error_pct"], 100*(1/1.005-1))
        raw = s.fuel_balance(log["trace"], s.SERIES["upper"])
        self.assertFalse(raw["within_2pct"])
        self.assertAlmostEqual(raw["left_kg"], 47*7*6*s.t.KG/3600)

    def test_parked_uses_the_original_sweep_and_observes_both_tanks(self):
        for key, change in (("right_kg", .0001), ("left_kg", .0001), ("tanks", 1), ("pump", 1)):
            log = self.metered()
            log["trace"][43][key] += change
            with self.assertRaises(ValueError):
                meter_balance.parked(log)
        with self.assertRaises(ValueError):
            meter_balance.parked(sweep())

    def test_missing_or_slow_parked_updates(self):
        log = self.metered()
        for i in range(41, 46):
            log["trace"][i]["left_kg"] = log["trace"][40]["left_kg"]
        with self.assertRaisesRegex(ValueError, "Irregular parked"):
            meter_balance.parked(log)
        with self.assertRaisesRegex(ValueError, "mean parked"):
            meter_balance.parked(self.metered(.22))

    def test_descending_keeps_all_steps_in_a_distinct_order_with_same_limits(self):
        sequence = s.SERIES["descending"]
        self.assertCountEqual(sequence, s.TARGETS)
        j = sweep(sequence)
        with self.assertRaises(ValueError):
            s.review(j)
        j["series"] = "descending"
        self.assertEqual(tuple(r["target"] for r in s.review(j)), sequence)
        j["trace"][61]["cht2_f"] = 410.1
        with self.assertRaises(ValueError):
            s.review(j)

    def test_transition_sweeps_are_independent_of_the_original_schedule(self):
        for name in ("lower", "upper"):
            j = sweep(s.SERIES[name])
            with self.assertRaises(ValueError):
                s.review(j)
            j.update(series=name, mixture=.66)
            for row in j["trace"]:
                if row["phase"].startswith("step"):
                    row["mixture"] = .66
            self.assertEqual(tuple(q["target"] for q in s.review(j)), s.SERIES[name])
            with self.assertRaises(ValueError):
                s.review(dict(j, warm_oil=True))
            with self.assertRaises(ValueError):
                s.review(dict(sweep(), series=name))

    def test_meter_matches_one_real_tank(self):
        flow = 7.
        rows = [dict(phase="step_1000" if i < 100 else "step_2200", time=i/4,
                     delivered_gph=flow, gph=flow*.99,
                     tanks=1, left_kg=70.-flow*i/4*6*s.t.KG/3600, right_kg=65.) for i in range(801)]
        summary = s.fuel_balance(rows)
        self.assertTrue(summary["within_2pct"])
        self.assertLess(summary["gauge_kg"], summary["delivered_kg"])
        rows[-1]["left_kg"] += .1
        self.assertFalse(s.fuel_balance(rows)["within_2pct"])
        rows[-1]["right_kg"] -= .1
        with self.assertRaises(ValueError):
            s.fuel_balance(rows)
        rows[-1]["right_kg"] = 65
        rows[45]["tanks"] = 3
        with self.assertRaises(ValueError):
            s.fuel_balance(rows)
        rows[45]["tanks"] = 1
        del rows[10:20]
        with self.assertRaises(ValueError):
            s.fuel_balance(rows)

    def test_preheated_sweep_needs_measured_heat_and_final_idle(self):
        j = sweep()
        j.update(warm_oil=True)
        with self.assertRaises(ValueError):
            s.review(j)
        for row in j["trace"][1:]:
            row["time"] += 200
        j["trace"][1:1] = [
            dict(phase="warmup", time=2+i*.4, oil_f=175, mixture=1., rpm=1600, interruptions=1)
            for i in range(301)]
        self.assertEqual(len(s.review(j)), 14)
        j["trace"][298]["oil_f"] = 139.
        with self.assertRaises(ValueError):
            s.review(j)
        j["trace"][298]["oil_f"] = 176.
        j["trace"][-1]["time"] = 130.
        with self.assertRaises(ValueError):
            s.review(j)

    def test_all_targets(self):
        rows = s.review(sweep())
        self.assertEqual(tuple(row["rpm"] for row in rows), s.TARGETS)
        self.assertTrue(all(r["steady"] for r in rows))

    def test_unsteady_point_remains_in_results(self):
        j = sweep()
        j["trace"][52]["throttle"] += .08
        self.assertFalse(s.review(j)[0]["steady"])

    def test_no_gaps_or_other_power_settings(self):
        for name in ("interruptions", "time", "key", "oat_c", "mixture", "paused", "drift_m"):
            j = sweep()
            j["trace"][69][name] += 2
            with self.assertRaises(ValueError):
                s.review(j)


if __name__ == "__main__":
    unittest.main()
