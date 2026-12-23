"""Unit checks for the stationary recorder comparison."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_start_thermal as m


def sample():
    fields = (*m.KEYS, "gs_kt", "kias", "fpm")
    a = np.zeros(130, dtype=[(key, float) for key in fields]).view(np.recarray)
    a.oat_c.fill(20.)
    a.pa_ft.fill(150.)
    a.oil_f.fill(60.)
    a.gph.fill(3.)
    a.rpm[6:] = 1200.
    for key in m.CYLINDERS:
        a[key].fill(100. if key.startswith("cht") else 1000.)
    return a


def flight():
    rows = [dict(phase="crank", rpm=250., time=9.)]
    for sec in range(122):
        r = dict.fromkeys(m.CYLINDERS, 100.)
        r.update(phase="warmup" if sec else "pressure", time=10.+sec, rpm=1200., gph=3., map_inhg=11.,
                 eis_map_inhg=12.5, oil_f=60., oat_c=20., pa_ft=150., paused=0, replay=0, speed=1, rate=1,
                 active=1, aircraft_match=1, gear=[1, 1, 1], groundspeed=0., mixture=1., running=1, power_loss=0., egt_cruise_weight=0.,
                 raw_egt_f=[900.]*4, raw_cht_f=[100.]*4)
        for k in m.CYLINDERS[:4]:
            r[k] = 1010.
        rows.append(r)
    return dict(status="diagnostic_only", trace=rows, script_sha256=m.digest(Path(m.start_card.__file__)),
                version=139, probes=True, acf="Aircraft/SR20 G6 Field Trials/u139i/SR20_G6.acf",
                warmup=True, warmup_rpm=1200, warm_restart=False, hot_hold=False, starter_seen=True,
                rich_crank=False, idle_ratio=None, idle=dict(stable=True, mean=718.),
                initial=dict(dict.fromkeys(m.CYLINDERS, 75.), time=3., running=0, parked=1, field_rpm=0.),
                restore_errors=[], restored=dict(parked=1, field_rpm=.1, running=0, key=0, starter=0,
                                                pump=0, selector=0, battery=[0, 0], generators=[0, 0]))


class TestGround(unittest.TestCase):
    def test_no_moving_events_or_partial_records(self):
        self.assertEqual(len(list(m.crossings(sample()))), 1)
        for key, index, value in (("rpm", 2, 300.), ("rpm", 10, 450.), ("gs_kt", 10, 7.),
                                  ("cht4_f", 16, 0.), ("egt3_f", 48, np.nan), ("map_inhg", 47, np.nan), ("gph", 7, 0.)):
            x = sample()
            x[key][index] = value
            self.assertFalse(list(m.crossings(x)))
        self.assertFalse(list(m.crossings(sample()[:126])))

    def test_match_on_conditions_one_start_per_file(self):
        x, before = next(m.crossings(sample()))
        y = x.copy()
        y[:, 6:] += 250.
        events = [(2, 1, (x, before)), (2, 1, (y, before)), (3, 2, (x, before))]
        counts, choices, _ = m.matched(events, 1200, 60., 20.)
        self.assertEqual(counts, {1: 1, 2: 1})
        np.testing.assert_array_equal(choices, [x, x])
        for args in ((1000, 60., 20.), (1200, 110., 20.), (1200, 60., 35.)):
            with self.assertRaises(ValueError):
                m.matched(events, *args)

    def test_native_and_indicated_are_scored_separately(self):
        events = [(1, 2, next(m.crossings(sample())))]
        report = m.compare(events, flight())
        self.assertEqual(report["native_mae"]["rise"]["egt_f"], 100.)
        self.assertEqual(report["displayed_mae"]["late"]["egt_f"], 10.)
        self.assertEqual(report["displayed"]["map_inhg"], [12.5]*len(m.POINTS))
        self.assertEqual(report["native"]["map_inhg"], [11.]*len(m.POINTS))

    def test_percentiles_use_each_files_mean(self):
        x, before = next(m.crossings(sample()))
        events = []
        for i in range(4):
            y = x.copy()
            y[:, 6+i] += (i+1)*40
            events.append((i, 1, (y, before)))
        r = m.compare(events, flight())
        self.assertEqual(r["before_start"]["mean_egt"]["percentiles"], [1000.]*3)
        self.assertEqual(r["before_start"]["mean_cht"]["displayed"], 75.)
        self.assertEqual(r["p10"]["mean_egt"][0], 1013.)
        self.assertEqual(r["median"]["mean_egt"][0], 1025.)
        self.assertEqual(r["p90"]["mean_egt"][0], 1037.)

    def test_warm_start_uses_verified_stop(self):
        log = flight()
        log["warm_restart"] = True
        log["warm_stopped"] = dict(log["initial"], time=6., oil_f=110.)
        log["warm_stopped"]["egt1_f"] = 475.
        for row in log["trace"][1:]:
            row["oil_f"] = 110.
        x, before = next(m.crossings(sample()))
        x[:, 3] = 110.
        report = m.compare([(1, 1, (x, before))], log)
        self.assertEqual(report["before_start"]["mean_egt"]["displayed"], 175.)
        log["warm_stopped"]["time"] = 11.
        with self.assertRaises(ValueError):
            m.simulated(log)

    def test_separate_lean_comparison_preserves_the_full_rich_guard(self):
        log = flight()
        log["warmup_rpm"] = 1600
        log["post_start"] = dict(time=11.)
        for r in log["trace"][1:]:
            r.update(rpm=1600.)
            if r["phase"] == "warmup":
                r["mixture"] = .92
        with self.assertRaisesRegex(ValueError, "instrumentation"):
            m.simulated(log)
        log["lean_hold"] = True
        m.simulated(log)
        log["trace"][32]["mixture"] = 1.
        with self.assertRaisesRegex(ValueError, "instrumentation"):
            m.simulated(log)

    def test_reject_short_or_gapped_trace_and_incomplete_restoration(self):
        for i in range(3):
            log = flight()
            if i == 0:
                del log["trace"][-3:]
            elif i == 1:
                del log["trace"][23]
            else:
                log["restored"]["battery"][1] = 1
            with self.subTest(case=i), self.assertRaises(ValueError):
                m.simulated(log)

    def test_restart_phase_uses_fixed_files_and_the_actual_simulator_stream(self):
        # One file starts hotter than the other. The measured rise is
        # identical in both and matches only the unshifted simulation.
        t = np.arange(0., 7., .25)
        y = np.zeros((len(t), 14))
        y[:, 0] = 850.+200.*t
        y[:, 1] = 4.
        y[:, 2] = 14.
        y[:, 6:10] = (500.+t[:, None]**2)
        sample = np.zeros((2, 9, 8))
        sample[:, 3:] = m.curves(y[::4][:6])
        sample[1, 3:, 6] += 20.
        z = m.restart_sensitivity(t, y, sample)
        self.assertEqual([row["seconds"] for row in z], [0., .25, .5, .75, 1.])
        self.assertEqual(z[0]["egt_mae_f"], 10.)
        self.assertEqual(z[0]["egt_rise_mae_f"], 0.)
        self.assertEqual(z[0]["file_mae_range_f"], [0., 20.])
        self.assertEqual(z[2]["first_six_mae"], dict(rpm=100., gph=0., map_inhg=0.))
        # 5*.5 + .5**2, not linear interpolation of the 1 Hz series.
        self.assertEqual(z[2]["egt_mae_f"], 7.25)
        self.assertEqual(z[2]["first_six_egt_mae_f"], 7.25)
        long_t = np.arange(17.)
        flat = np.full((len(long_t), 14), 800.)
        reference = np.full((1, 19, 8), 800.)
        reference[0, 9:, 6] += 80.
        r = m.restart_sensitivity(long_t, flat, reference)[0]
        self.assertEqual(r["egt_mae_f"], 50.)
        self.assertEqual(r["first_six_egt_mae_f"], 0.)
        with self.assertRaises(ValueError):
            m.restart_sensitivity(t[:22], y[:22], sample)

    def test_fixed_controls_keep_the_same_recordings_when_the_simulator_changes(self):
        a, _ = next(m.crossings(sample()))
        x = np.stack([a, a])
        x[:, :, 2] = 11.
        x[1, :, 1] += .5
        x[1, :, 6:10] += 50.
        shown = x[1].copy()
        key = "rpm_flow_map"
        self.assertEqual(m.late_match(x, shown)[key]["median_egt_mae_f"], 0.)
        fixed = m.late_match(x, shown, controls=(1200., 3., 11.))
        self.assertEqual(fixed[key]["count"], 1)
        self.assertEqual(fixed["displayed"]["gph"], 3.5)
        self.assertEqual(fixed["controls"], [1200., 3., 11.])
        self.assertEqual(fixed[key]["median_egt_mae_f"], 50.)
        self.assertEqual(fixed[key]["pooled_separation_f"], 25.)
        self.assertEqual(fixed["rpm"]["pooled_separation_f"], 0.)
        # Large discrepancies of opposite sign on adjacent channels
        # can give the same bank mean. The four-probe error still has
        # a nonzero lower bound for any one simulated trace.
        x[1, :, 6:10] = x[0, :, 6:10] + np.array([40., -40., 40., -40.])
        for bias in (-40., 0., 10., 45.):
            sim = x[0].copy()
            sim[:, 6:10] += bias
            s = m.late_match(x, sim)
            self.assertEqual(s[key]["pooled_separation_f"], 20.)
            self.assertGreaterEqual(s[key]["median_egt_mae_f"] + s["rpm"]["median_egt_mae_f"], 20.)
        for controls in ((1200., 3.), (1200., np.nan, 11.), (1200., 3., -1.)):
            with self.assertRaises(ValueError):
                m.late_match(x, shown, controls=controls)

    def test_joint_support_and_stopped_readings(self):
        a, _ = next(m.crossings(sample()))
        rows = np.stack([a]*4)
        rows[1, 61:, 2] += .6
        rows[2, 61:, 1] += .3
        rows[3, 61:, 0] -= 51.
        rows[0, 61:, 6:10] += 20.
        rows[1, 61:, 6:10] -= 70.
        matches = m.late_match(rows, a)
        self.assertEqual(matches["rpm_flow_map"]["median_egt_mae_f"], 20.)
        self.assertEqual(matches["rpm_flow_map"]["all_egt_mae_f"], 20.)
        self.assertEqual(matches["rpm_flow"]["median_egt_mae_f"], 25.)
        self.assertEqual(matches["rpm_flow"]["range_egt_mae_f"], [20., 70.])
        self.assertEqual([matches[k]["count"] for k in ("rpm", "rpm_flow", "rpm_flow_map")], [3, 2, 1])
        a[:, 2] += 2.
        self.assertIsNone(m.late_match(rows, a)["rpm_flow_map"]["median"])
        r = dict(flight()["trace"][1], phase="restore", running=0, rpm=50., mixture=0., time=5.)
        s = dict(r, time=5.5, rpm=5., raw_egt_f=[300.]*4)
        for k in m.CYLINDERS[:4]:
            s[k] += 500.
        end = m.stopping(dict(trace=[r, s]))
        self.assertEqual(end["restore"]["change_f"], 500.)
        self.assertEqual(end["restore"]["native_f"], [900., 300.])
        self.assertFalse(m.stopping(dict(trace=[r, dict(s, running=1)])))
        self.assertFalse(m.stopping(dict(trace=[r, dict(s, time=7.)])))

    def test_metered_fuel_matches_mass_over_the_same_interval(self):
        log = flight()
        for r in log["trace"][1:]:
            r.update(native_kg_s=3*m.trial.KG/600, tank_kg=120.-r["time"]*3*m.trial.KG/600,
                     eis_used_gal=r["time"]*3/3600, bsfc_ratio=2.2, ground_map_weight=1.,
                     ground_map_scale=1.18, map_scale=1.2, egt_ground_weight=1.)
        rates = m.fuel_balance(log)
        for name in ("indicated", "native", "tank", "used"):
            self.assertEqual(rates[name+"_gph"], 3.)
        self.assertEqual(rates["map_readback_max"], 1.5)
        log["trace"][80]["tank_kg"] += 1.
        with self.assertRaises(ValueError):
            m.fuel_balance(log)

    def test_cumulative_rates_keep_the_final_counter_step_visible(self):
        t = np.arange(61, dtype=float)
        gph = np.full(61, 3.6)
        native = gph*m.trial.KG/600.
        tank = 120.-t*native
        used = t*.001
        rates = m.cumulative_rates(t, gph, native, tank, used)
        self.assertEqual(set(rates["gph"].values()), {3.6})
        self.assertEqual(rates["max_tank_used_gap_gal"], 0.)
        used[-1] = used[-2]
        late = m.cumulative_rates(t, gph, native, tank, used)
        self.assertEqual(late["max_tank_used_gap_gal"], .001)
        self.assertEqual(late["gap_in_seconds_of_flow"], 1.)
        self.assertTrue(3.59 < late["gph"]["used"] < 3.6)
        self.assertEqual(late["gph"]["tank"], 3.6)

    def test_native_spike_and_probe_response_at_cutoff(self):
        rows = [dict(flight()["trace"][1], phase="coast", mixture=0., running=0, rpm=0.,
                     egt_ground_weight=1., time=i/5., raw_egt_f=[650. if i >= 5 else 70.]*4)
                for i in range(51)]
        for i, row in enumerate(rows):
            for key in m.CYLINDERS[:4]:
                row[key] -= i*2.
        coast = m.coast_down(dict(trace=rows))
        self.assertEqual(coast["native_jump_f"], 580.)
        self.assertEqual(coast["simultaneous_change_f"], -2.)
        self.assertEqual(coast["max_rise_f"], 0.)
        for key, value in (("active", 0), ("egt_ground_weight", 0.), ("time", 70.), ("speed", 2)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.coast_down(dict(trace=rows[:8]+[dict(rows[8], **{key: value})]+rows[9:]))

    def test_postflight_match_separates_both_starts_and_requires_a_full_window(self):
        log = flight()
        stop = dict(log["trace"][1], phase="soak", time=6., rpm=0., running=0, oil_f=114.,
                    applied=1., starter=0)
        for key in m.CYLINDERS:
            stop[key] = 640. if key.startswith("egt") else 230.
        log.update(status="checks_passed_pending_log_review", checks=dict(landing=True, restart=True),
                   soak_start=stop, warm_stopped=dict(stop, time=8.), soak_s=135)
        trace = [dict(phase="crank", time=1., rpm=610., starter=1),
                 stop, dict(stop, time=7.), dict(stop, time=8.),
                 dict(stop, time=9., phase="crank", rpm=180., starter=1)]
        trace += [dict(r, oil_f=114., applied=1., starter=0) for r in log["trace"][1:19]]
        log["trace"] = trace
        a = sample()[:22]
        a.oil_f.fill(115.)
        for key in m.CYLINDERS:
            a[key][:6] = stop[key]
        short = [(1, 2, next(m.short_restarts(a)))]
        first = [(1, 2, next(m.short_restarts(a, first_five=True)))]
        def compare(recs):
            return m.cycle_prefix(dict(log, trace=recs), short, first)
        result = compare(trace)
        self.assertEqual(result["hot_restart"]["starts"], 1)
        self.assertEqual(result["hot_restart"]["mae_f"], [10., 0.])
        self.assertEqual(result["restart_first_five"]["starts"], 1)
        for invalid in (trace[:-3], trace[:4]+trace[5:], trace[:10]+trace[11:],
                        trace[:8]+[dict(trace[8], paused=True)]+trace[9:]):
            with self.assertRaises(ValueError):
                compare(invalid)

    def test_stopped_subset_excludes_early_rotation_flow_and_invalid_data(self):
        sample = np.zeros((5, 9, 8))
        sample[:, 0, 0] = [0., 100., 49., 0., 0.]
        sample[:, 0, 1] = [.1, .0, .2, np.nan, -1.]
        sample[0, 3:, 6] = 710.
        sample[0, 3:, 7] = 260.
        shown = np.zeros((6, 8))
        shown[:, 6:] = [700., 265.]
        r = m.stopped_subset(sample, shown)
        self.assertEqual(r, dict(starts=1, mae_f=[10., 5.]))
        sample[0, 0, 0] = 50.
        self.assertEqual(m.stopped_subset(sample, shown), dict(starts=0))

    def test_prefix_classifies_only_the_continuous_following_ten_seconds(self):
        a = sample()[:22]
        a.cht1_f[:] = a.cht2_f[:] = a.cht3_f[:] = a.cht4_f[:] = 205.
        self.assertEqual(m.after_five(a, 6), "sustained")
        self.assertEqual(m.after_five(a[:-1], 6), "incomplete")
        for key, value, label in (("rpm", 2100., "at_or_above_2100"),
                                  ("rpm", 450., "at_or_below_450"),
                                  ("rpm", 5., "below_50"), ("rpm", np.nan, "invalid_rpm"),
                                  ("gs_kt", 7., "failed_other_checks"), ("egt1_f", 0., "failed_other_checks")):
            b = a.copy()
            b[key][12] = value
            (i, x), = m.restart_indices(b, first_five=True)
            self.assertEqual(i, 6)
            np.testing.assert_equal(x, next(m.short_restarts(a, first_five=True)))
            self.assertEqual(m.after_five(b, i), label)

    def test_hot_matching_requires_prestart_heat_and_complete_stationary_prefix(self):
        log = flight()
        log["warm_restart"] = True
        log["warm_stopped"] = dict(log["initial"], time=7., oil_f=112.)
        stop = dict(log["trace"][1], phase="soak", time=7., rpm=0., running=0, oil_f=112.)
        for key in m.CYLINDERS:
            stop[key] = 640. if key.startswith("egt") else 230.
        for row in log["trace"][1:]:
            row["oil_f"] = 112.
        log["trace"][:1] = [dict(stop, time=6.), stop, dict(stop, time=8.), dict(stop, phase="crank", time=9., rpm=200.)]
        a = sample()[:22]
        a.oil_f.fill(115.)
        for key in m.CYLINDERS:
            a[key][:6] = stop[key]
        x = next(m.short_restarts(a))
        cold = x.copy()
        cold[0, 6:10] = 120.
        cool = x.copy()
        cool[0, 10:] = 120.
        self.assertEqual(m.restart_match([(2, 1, cold), (3, 2, cool)], log)["starts"], 0)
        report = m.restart_match([(1, 1, x), (1, 1, x)], log)
        self.assertEqual(report["starts"], 1)
        self.assertEqual(report["before_f"], [640., 230.])
        self.assertEqual(report["mae_f"], [10., 0.])
        self.assertEqual(report["sampling"][0]["egt_mae_f"], report["mae_f"][0])
        self.assertFalse(list(m.short_restarts(a[:-1])))
        # An early stop must never count toward the sustained comparison.
        partial = a.copy().view(np.recarray)
        partial.rpm[12:] = 0.
        self.assertFalse(list(m.short_restarts(partial)))
        prefix = next(m.short_restarts(partial, first_five=True))
        early = m.restart_match([(1, 1, prefix)], log, first_five=True)
        self.assertEqual(early["seconds"], list(range(6)))
        self.assertEqual(early["starts"], 1)
        self.assertEqual(early["after_five"], {"unknown": 1})
        classified = m.restart_match([(1, 1, prefix, "below_50"), (1, 1, prefix, "sustained"),
                                      (2, 3, prefix, "at_or_above_2100")], log, first_five=True)
        self.assertEqual(classified["after_five"], {"below_50": 1, "at_or_above_2100": 1})
        self.assertEqual(classified["turning_at_minus_three"], 0)
        self.assertEqual(classified["mae_f"], early["mae_f"])
        with self.assertRaises(ValueError):
            m.restart_match([(1, 1, prefix)], log)
        prefix[5:, 0] += 150.
        self.assertEqual(m.restart_match([(1, 1, prefix)], log, first_five=True)["starts"], 0)
        self.assertFalse(list(m.short_restarts(partial[:11], first_five=True)))
        a.gs_kt[-1] = 6.
        self.assertFalse(list(m.short_restarts(a)))
        del log["trace"][:2]
        with self.assertRaises(ValueError):
            m.restart_match([(1, 1, x)], log)

    def test_missing_evidence(self):
        for updates in ({"script_sha256": "bad"}, {"restore_errors": ["fail"]}, {"starter_seen": False},
                        {"version": 138}, {"probes": False}, {"status": "incomplete"},
                        {"warm_restart": True}, {"idle": {"stable": False}}, {"rich_crank": True}, {"warmup_rpm": 1600}):
            with self.assertRaises(ValueError):
                m.simulated(dict(flight(), **updates))
        for key, value in (("running", 0), ("time", 0.), ("rpm", 800.), ("raw_egt_f", [800.]),
                           ("groundspeed", np.nan), ("power_loss", .1), ("speed", 2), ("egt_cruise_weight", .2),
                           ("mixture", .6), ("egt4_f", np.nan), ("gear", [1, 0, 1])):
            log = flight()
            log["trace"][35][key] = value
            with self.assertRaises(ValueError):
                m.simulated(log)
