"""Offline checks of the handling cards' references and pilot loops. No X-Plane required."""
import io
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import maneuvers as m  # noqa: E402


def sample(**k):
    s = dict(bank=0., P=0., Q=0., R=0., g=1., fpm=0., kias=80., stalled=0., beta=0.)
    s.update(k)
    return s


class Maneuvers(unittest.TestCase):
    def test_entry_trim_rate_and_pilot_relief(self):
        writes = []
        api = SimpleNamespace(set_dataref=lambda key, x: writes.append((key, x)))
        pilot = m.Pilot(-.25)
        self.assertTrue(m.center_pitch(api, pilot, .16, .1))
        self.assertAlmostEqual(writes[-1][1], .153)
        self.assertGreater(pilot.elevator, -.25)
        with self.assertRaises(RuntimeError):
            m.center_pitch(api, pilot, -.949, .1)
        self.assertFalse(m.center_pitch(api, m.Pilot(.001), .2, .1))
        self.assertEqual(len(writes), 1)

    def test_turn_feedback_uses_bank_rate_and_respects_stops(self):
        # Constant bank with positive yaw rate in a nose-up turn gives negative P.
        s = sample(bank=30., pitch=10., R=5., beta=-2.)
        s["P"] = -math.tan(math.radians(10))*5.*math.cos(math.radians(30))
        roll, yaw = m.track_turn(m.Pilot(), s, 30., .05)
        self.assertAlmostEqual(roll, 0.)
        self.assertAlmostEqual(yaw, .12)
        s.update(bank=12., beta=10.)
        self.assertEqual(m.track_turn(m.Pilot(), s, 30., .05), (.8, -.4))

    def test_banked_rate_damping_leaves_steady_turn_alone(self):
        for side in (-1, 1):
            phi, theta = math.radians(30.*side), math.radians(6.)
            yaw = 6.6*side
            s = sample(bank=30.*side, pitch=6., kias=81., throttle=1., warning=0,
                       P=-yaw*math.sin(theta), Q=yaw*math.sin(phi)*math.cos(theta),
                       R=yaw*math.cos(phi)*math.cos(theta), g=math.cos(theta)/math.cos(phi))
            bank_rate, pitch_rate = m.attitude_rates(s)
            self.assertAlmostEqual(bank_rate, 0.)
            self.assertAlmostEqual(pitch_rate, 0.)
            self.assertGreater(abs(s["Q"]), 3.)
            self.assertTrue(m.steady_turn(s, m.ROLL_CONFIG["takeoff"], side, 1.))
            pilot = m.Pilot(.1)
            self.assertAlmostEqual(pilot.bank(s, 30.*side, .1, bank_rate=bank_rate), 0.)
            self.assertAlmostEqual(pilot.climb_speed(s, 81., .1, pitch_rate=pitch_rate), .1)
            s.update(kias=84.4)
            self.assertFalse(m.steady_turn(s, m.ROLL_CONFIG["takeoff"], side, 1.))
            self.assertGreater(pilot.climb_speed(s, 81., .1, pitch_rate=pitch_rate), .1)

    def test_limit_study_requires_actual_stops_both_sides(self):
        row = dict(elevator=1., elev_deg=-25., elev_right_deg=-25., warning=1)
        self.assertTrue(m.at_aft_stop(row))
        for key, value in dict(elevator=.97, elev_deg=-24.9, elev_right_deg=-25.1, warning=0).items():
            self.assertFalse(m.at_aft_stop(row | {key: value}))

    def test_turning_stalls_have_matched_entries(self):
        for bank in (-30, 30):
            self.assertEqual(m.stall_entry_kias(0, bank, None), 98.)
            self.assertEqual(m.stall_entry_kias(100, bank, .15), 96.)
        self.assertEqual(m.stall_entry_kias(50, 0, None), 84.)

    def test_go_arrest_uses_pitch_and_fades_with_speed_or_sink(self):
        def step(speed, fpm, arrest=True):
            return m.Pilot().speed(sample(kias=speed, fpm=fpm), 81., .1, .1, arrest=arrest)
        self.assertLess(step(80., -450., False), 0.)
        self.assertGreater(step(80., -450.), 0.)
        self.assertEqual(step(80., -1500.), step(80., -450.))
        self.assertLess(step(80., -50.), step(80., -450.))
        for speed, sink in ((80., 0.), (80., 50.), (76., -450.), (75., -450.)):
            self.assertEqual(step(speed, sink), step(speed, sink, False))

    def test_stall_panels_are_paired_by_span_not_array_half(self):
        for start in (0, 20):
            area, flags, aoa = [0.]*100, [0]*100, [0.]*100
            for pair, size in enumerate((4.27, 1.72, .58)):
                for side in (0, 1):
                    i = start + 20*pair + 10*side
                    area[i] = size
                    flags[i] = 1-side
                    aoa[i] = 12.+2*side
            idx = m.stalls.main_wing(area)
            row = m.wing_sample(idx, area, flags, aoa)
            self.assertAlmostEqual(row["stalled_l"], 1.)
            self.assertEqual(row["stalled_r"], 0.)
            self.assertAlmostEqual(row["stalled"], .5)
            self.assertAlmostEqual(row["mean_alpha"], 13.)
            self.assertEqual(row["max_alpha"], 14.)
            self.assertEqual(row["separated_elements"], idx[::2])
            self.assertEqual(row["element_alpha"], [12., 14.]*3)

    def test_climb_speed_allows_less_than_one_g_in_steady_climb(self):
        pilot = m.Pilot(.12)
        s = sample(kias=85., pitch=12., g=math.cos(math.radians(12.)))
        self.assertAlmostEqual(pilot.climb_speed(s, 85., .1), .12)
        self.assertLess(pilot.climb_speed(s, 95., .1), .12)
        self.assertGreater(m.Pilot().climb_speed(s, 75., .1), 0.)

    def test_stick_trend_sorts_by_airspeed_and_requires_separation(self):
        def held(kias, stick, rng=.001):
            return dict(kias=dict(mean=kias), pa_ft=dict(mean=7500.-kias*10),
                        elevator=dict(mean=stick, low=stick-rng, high=stick+rng))
        points = {115: held(115, -.02), 105: held(105, .03), 95: held(95, -.05), 85: held(85, -.055)}
        trend = m.stick_trend(points)
        self.assertEqual([x["reversal"] for x in trend], [False, True, False])
        self.assertAlmostEqual(trend[1]["delta_stick"], .08)
        self.assertAlmostEqual(trend[1]["delta_ft"], -100.)
        points[105] = held(105, .03, .09)
        self.assertFalse(m.stick_trend(points)[1]["reversal"])
        self.assertEqual(m.stick_trend({100: held(100, .1)}), [])

    def test_stability_points_require_finite_samples_and_keep_extrema(self):
        row = dict.fromkeys(("kias fpm kg cg_offset_m pa_ft pitch Q elevator elev_deg throttle "
                             "trim alpha rpm thrust_n g bank wind_mps").split(), 0.)
        readings = [row | dict(elevator=v) for v in (.15, .12, .09)]
        point = m.point_stats(readings)
        self.assertAlmostEqual(point["elevator"]["mean"], .12)
        self.assertEqual((point["elevator"]["low"], point["elevator"]["high"]), (.09, .15))
        self.assertNotIn("wash_nm", point)
        with self.assertRaisesRegex(RuntimeError, "thrust_n"):
            m.point_stats([row | dict(thrust_n=float("nan"))])

    def test_release_returns_to_mean_stick_with_no_speed_feedback(self):
        state = {}

        class Loop:
            time = 0.
            def next(self, phase):
                self.time += .125
                return sample(time=self.time, elevator=state[m.c.YOKE["pitch"]], throttle=1.,
                              kias=100.+self.time, pitch=6.), .125

        api = SimpleNamespace(set_dataref=state.__setitem__)
        pilot = m.Pilot()
        history = []
        result = m.release_pitch(api, Loop(), pilot, history.append, dict(time=0.), -.1, -.04)
        self.assertAlmostEqual(history[0]["elevator"], -.14)
        self.assertEqual(history[-1]["elevator"], -.1)
        self.assertEqual(result["pulse_s"], 1.5)
        self.assertEqual(result["kias"], [104.5, 107.5, 113.5, 119.5])
        self.assertIsNone(pilot.last_kias)
        self.assertNotIn(m.t.REFS["trim"], state)
        with self.assertRaisesRegex(RuntimeError, "saturate"):
            m.release_pitch(api, Loop(), pilot, history.append, dict(time=0.), -.99, -.04)

    def test_clean_sweep_holds_inputs_and_restarts_the_settling_clock(self):
        state = {}
        api = SimpleNamespace(set_dataref=state.__setitem__)
        entry = sample(time=0., version=128, active=1, coupled=1, conflict=0, trim=.16, flaps=0.,
                       running=1, wind_mps=0., kg=3150*m.t.KG, cg_offset_m=.13, warning=0, pitch=0.,
                       elevator=.04, elev_deg=-2., throttle=.6, rpm=2500., kias=95., pa_ft=6000.,
                       alpha=5., thrust_n=1300.)
        args = SimpleNamespace(version=128, weight=3150, trim=.16, kias=95., pulse=None, descending=True, interleave=False, ramp=0.)
        phases = {}

        class Loop:
            time = 0.
            def next(self, phase):
                self.time += .125
                n = phases[phase] = phases.get(phase, 0) + 1
                kias = 95. if phase == "power_step" else float(phase.split("_")[1])
                # An out-of-band RPM sample must restart the three-second window.
                rpm = 2600. if phase == "climb_115" and n == 20 else 2700.
                return entry | dict(time=self.time, kias=kias, rpm=rpm, throttle=state[m.t.THROTTLE],
                                    elevator=state[m.c.YOKE["pitch"]]), .125

        log = dict(entries=[])
        with patch.object(m, "Loop", return_value=Loop()), patch.object(m, "stabilize"), \
                patch.object(m, "settle", return_value=entry):
            m.stability(api, log, args)
        self.assertEqual(log["summary"]["step"]["elapsed"], 4.)
        self.assertEqual(list(log["summary"]["points"]), [115, 105, 95, 85])
        self.assertGreaterEqual(phases["climb_115"], 45)
        self.assertEqual(log["summary"]["points"][115]["rpm"]["low"], 2700.)
        self.assertNotIn(m.t.REFS["trim"], state)
        self.assertNotIn(m.c.FLAPS, state)

        args.descending, args.ramp = False, 3.
        with patch.object(m, "Loop", return_value=Loop()), patch.object(m, "stabilize"), \
                patch.object(m, "settle", return_value=entry):
            m.stability(api, log, args)
        self.assertAlmostEqual(log["summary"]["full_at_s"], 3.125)
        self.assertEqual(log["summary"]["points"], {})

    def test_rejects_unmatched_stability_cards(self):
        for opts in (["stability", "--flaps","50"], ["stability", "--kias","100"],
                     ["stability", "--pulse", ".15"], ["trim", "--pulse", "0."],
                     ["roll", "--roll-lever", ".85"], ["slip", "--roll-lever", ".30"],
                     ["roll", "--config", "approach", "--roll-lever", ".63", "--center-entry"],
                     ["go", "--center-entry"], ["roll", "--config", "cruise", "--center-entry"],
                     ["stall", "--limit-study"], ["stall", "--track-turn"],
                     ["stall", "--limit-study", "--confirm-recovery", "--onset-recovery", "--power", ".5"],
                     ["stall", "--track-turn", "--confirm-recovery", "--onset-recovery", "--bank", "-20"],
                     ["stability", "--release-seconds", "90"], ["go", "--release-seconds", "30"],
                     ["stability", "--pulse", "-.04", "--release-seconds", "91"],
                     ["stability", "--pulse", ".04", "--release-seconds", "17"],
                     ["stability", "--descending", "--pulse", ".03"], ["trim", "--descending"],
                     ["stability", "--interleave", "--pulse", "-.04"], ["roll", "--interleave"],
                     ["stability", "--ramp", "4"], ["stability", "--ramp", "3", "--pulse", ".04"]):
            with patch.object(sys, "argv", ["maneuvers.py", *opts, "--port", "1", "--out", "unused"]), \
                    patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
                m.main()

    def test_poh_stall_by_bank(self):
        self.assertEqual(m.poh_stall(0, 0), dict(kias=71., kcas=69.))
        self.assertEqual(m.poh_stall(100, 30, "fwd"), dict(kias=65., kcas=64.))
        self.assertAlmostEqual(m.poh_stall(50, 37.5)["kias"], (68 + 74) / 2)
        with self.assertRaises(ValueError):
            m.poh_stall(0, 70)

    def test_break_needs_flow_separation_and_a_symptom(self):
        self.assertFalse(m.broke(sample(Q=-8.), 1., 0.))
        self.assertTrue(m.broke(sample(stalled=.2, Q=-8.), 1., 0.))
        self.assertTrue(m.broke(sample(stalled=.2, bank=44.), 1.41, 30.))
        self.assertFalse(m.broke(sample(stalled=.2, bank=30., g=1.38), 1.41, 30.))

    def test_slip_reversal_counts_bank_and_aileron(self):
        def step(beta, bank, aileron, heading_error=0.):
            return dict(beta=beta, bank=bank, aileron=aileron, heading_error=heading_error)
        good = [step(0, 0, 0), step(3, -2, .1), step(6, -4, .2), step(9, -6, .3), step(12, -8, .45)]
        self.assertTrue(m.slip_without_reversal(good))
        # Sideslip still grows, but bank and aileron reverse at full rudder
        # and the heading runs off (SR20FE_SQ2 slip-f0 on the capped pilot).
        bad = good[:4] + [step(13, 14, -.6, 22.)]
        self.assertFalse(m.slip_without_reversal(bad))
        self.assertFalse(m.slip_without_reversal(good[:4] + [step(13, -9, .1)]))
        # Heading drift alone (the pilot's proportional heading hold) is not a reversal.
        self.assertTrue(m.slip_without_reversal(good[:4] + [step(12, -8, .45, 8.7)]))
    def test_trim_phase_writes_its_summary(self):
        class Api:
            def __init__(self):
                self.writes = []

            def set_dataref(self, name, value):
                self.writes.append((name, value))

        class Loop:
            def __init__(self):
                self.t = 0.

            def next(self, phase):
                self.t += .1
                return sample(time=self.t, kias=95., elevator=.1, pitch=3. + min(self.t, 1.), alt_ft=6000 + 10*self.t,
                              fpm=0.), .1

        api, log, out = Api(), {}, {}
        entry = sample(time=0., kias=95., elevator=.1, pitch=3., alt_ft=6000.)
        m.fixed_then_held(api, Loop(), m.Pilot(.1), log, out, "flaps_0_50", entry, 95., lambda s, e: .6)
        phase = log["summary"]["flaps_0_50"]
        self.assertAlmostEqual(phase["fixed_pitch_change_deg"], 1., places=6)
        self.assertTrue(phase["steady"])
        self.assertGreater(phase["altitude_gained_ft"], 0)
        self.assertTrue(api.writes)

    def test_free_response_holds_the_stick_and_reports_each_second(self):
        writes = []

        class Api:
            def set_dataref(self, name, value):
                writes.append((name, value))

        class Loop:
            def __init__(self, *_):
                self.t = 0.

            def next(self, phase):
                self.t += .1
                return sample(time=self.t, kias=100. - 2*self.t, pitch=4. + 3*self.t, pa_ft=6000. + 5*self.t,
                              flaps=min(1., .5 + self.t/4)), .1

        entry = sample(time=0., kias=100., pitch=4., pa_ft=6000., elevator=.07, throttle=.4)
        args = SimpleNamespace(kias=100., start_flaps=50, flaps=100, seconds=5., cg="mid")
        log = {}
        with patch.object(m, "Loop", Loop), patch.object(m, "stabilize", lambda *_: None), \
                patch.object(m, "settle", lambda *_: entry):
            log["entries"] = []
            m.free(Api(), log, args)
        s = log["summary"]
        self.assertEqual(len(s["pitch_change_deg"]), 5)
        self.assertAlmostEqual(s["pitch_change_deg"][1], 6., delta=.4)
        self.assertAlmostEqual(s["speed_ratio"][3], .92, delta=.004)
        self.assertEqual(s["height_change_ft"][3], 20)
        self.assertEqual({v for n, v in writes if n == m.c.YOKE["pitch"]}, {.07})
        self.assertEqual({v for n, v in writes if n == m.t.THROTTLE}, {.4})

    def test_settle_waits_for_speed_height_and_throttle(self):
        """A point-mass speed model: the entry ends only near equilibrium."""
        class World:
            t, kias, throttle = 0., 104., .3

            def set_dataref(self, name, value):
                if name == m.t.THROTTLE:
                    self.throttle = value

            def next(self, phase):
                self.t += .05
                self.kias += .05*(6*(self.throttle - .52) - .05*(self.kias - 100.))
                return sample(time=self.t, kias=self.kias, throttle=self.throttle), .05

        world = World()
        s = m.settle(world, world, m.Pilot(0.), 100.)
        self.assertLess(abs(s["kias"] - 100.), 1.)
        self.assertLess(abs(s["throttle"] - .52), .03)

    def test_go_around_holds_the_stick_and_can_split_power_from_flaps(self):
        entry = sample(time=0., kias=80., pitch=1., fpm=-500., elevator=.1, throttle=.3, shaft_w=52900., moment_prop=-40.,
                       tas_mps=45., trim=.16, flaps=1., alt_ft=5000., active=1, coupled=1, conflict=0, rpm=2500.)

        class Loop:
            def __init__(self, *_):
                self.t = 0.

            def next(self, phase):
                self.t += .1
                return sample(time=self.t, kias=80., pitch=1. - self.t, fpm=-500., flaps=max(0., 1 - self.t/4),
                              shaft_w=150000., moment_aero=-100., moment_prop=-60., rpm=2700.,
                              prop_loss_n=0., alt_ft=5000.-self.t, active=1, coupled=1, conflict=0, trim=.16, elevator=.1), .1

        for hold, lever, ramp in ((False, 1., 0.), (True, .3, 0.), (False, 1., 3.)):
            writes, log = [], dict(entries=[])
            api = SimpleNamespace(set_dataref=lambda name, value: writes.append((name, value)))
            args = SimpleNamespace(kias=80., flaps=0, seconds=5., cg="mid", approach_power=33., hold_power=hold,
                                   start_flaps=0, path_deg=None, ramp=ramp, staged=False, hold_kias=False)
            with patch.object(m, "Loop", Loop), patch.object(m, "stabilize", lambda *_: None), \
                    patch.object(m, "approach", lambda *_: entry):
                m.go(api, log, args)
            self.assertEqual(len(log["summary"]["pitch_change_deg"]), 5)
            self.assertAlmostEqual(log["summary"]["pitch_change_deg"][3], -4., delta=.2)
            self.assertEqual({v for n, v in writes if n == m.c.YOKE["pitch"]}, {.1})
            power = [v for n, v in writes if n == m.t.THROTTLE]
            if ramp:
                self.assertAlmostEqual(power[0], .3)
                self.assertAlmostEqual(power[15], .65)
                self.assertAlmostEqual(power[30], 1.)
                self.assertEqual(power, sorted(power))
            else:
                self.assertEqual(set(power), {lever})
            self.assertEqual(log["summary"]["peak_rpm"], 2700.)
            self.assertEqual(log["summary"]["height_change_ft"][-1], -5.1)

    def test_go_rpm_response_does_not_join_two_excursions(self):
        readings = [2500, 2750, 2731, 2720, 2735, 2702, 2698]
        rows = [dict(time=10+i, rpm=v) for i, v in enumerate(readings)]
        result = m.rpm_response(rows[0], rows)
        self.assertEqual(result["longest_over_2730_s"], 2.)
        self.assertEqual(result["longest_2710_2730_s"], 1.)
        ends = [dict(time=i, rpm=v) for i, v in enumerate([2710., 2730., 2731.])]
        self.assertEqual(m.rpm_response(ends[0], ends)["longest_2710_2730_s"], 2.)
        self.assertEqual(result["settled_2700_s"], 5.)
        partial = m.rpm_response(rows[0], rows[:5])
        self.assertIsNone(partial["settled_2700_s"])
        self.assertTrue(partial["ended_over_2730"])

    def test_height_dip_is_relative_to_a_preceding_high_point(self):
        rows = [dict(alt_ft=x) for x in (6049, 6055, 6054, 6051, 6060, 6058)]
        self.assertEqual(m.height_dip(rows), 4.)
        self.assertEqual(m.height_dip(rows[:2]), 0.)

    def test_balance_requires_five_steady_seconds_at_the_measured_trim(self):
        args = SimpleNamespace(version=130, weight=3150, kias=95., flaps=50)
        rows = [sample(time=i/10, active=1, running=1, version=130, coupled=1, conflict=0, warning=0,
                       trim=-.32, flaps=.5, kg=3150*m.t.KG, cg_offset_m=.132, wind_mps=0.,
                       elevator=-.003, kias=95., rpm=2500., throttle=.72) for i in range(51)]

        def ok(w):
            return m.balance_window(w, args, -.32, .132, True)

        self.assertTrue(ok(rows))
        self.assertFalse(ok(rows[1:]))
        self.assertFalse(ok(rows[:10]+rows[13:]))
        for k, value in dict(active=0, warning=1, conflict=1, version=129, kias=95.4, trim=-.31,
                             cg_offset_m=.14, kg=1100., flaps=.4, elevator=.02, fpm=100., rpm=2470.,
                             throttle=.74, Q=1., wind_mps=1.).items():
            self.assertFalse(ok([*rows[:20], rows[20] | {k: value}, *rows[21:]]), k)
        self.assertTrue(m.balance_window([r | dict(elevator=-.4) for r in rows], args, -.32, .132, False))

    def test_cleanup_uses_actual_flap_position_and_simulated_seconds(self):
        rows = [dict(time=i/10, kias=81.+i*.08, flaps=max(0., .5-i*.025), throttle=1.,
                     elevator=.02, alt_ft=6000.-min(20, i)-max(0, i-34), fpm=200. if i < 35 else -100.)
                for i in range(51)]
        stats = m.cleanup_stats(rows)
        self.assertEqual(stats["travel_s"], 2.)
        self.assertEqual(stats["travel_dip_ft"], 20.)
        self.assertEqual(stats["after_travel_dip_ft"], 16.)
        self.assertEqual(stats["descent_after_travel_s"], 1.5)
        self.assertAlmostEqual(stats["max_accel_kt_s"], .8)
        with self.assertRaises(RuntimeError):
            m.cleanup_stats(rows[:35])
        with self.assertRaises(RuntimeError):
            m.cleanup_stats([*rows, rows[-1] | dict(flaps=.5)])

    def test_climb_rate_integrates_to_the_speed_reference(self):
        for a in (.3, .8, 1.2):
            end = 15./a + 4.
            self.assertEqual(m.climb_reference(0., a), (81., 0.))
            self.assertEqual(m.climb_reference(end+1., a), (96., 0.))
            for t in (0., 1., 4., 10., 15./a, end-1., end):
                target, rate = m.climb_reference(t, a)
                self.assertTrue(81. <= target <= 96. and 0 <= rate <= a+1e-12)
                ds = m.climb_reference(t+.0001, a)[0] - m.climb_reference(t-.0001, a)[0]
                self.assertAlmostEqual(ds/.0002, rate, delta=.00001)
        for v in (.2, 2., float("nan")):
            with self.assertRaises(ValueError):
                m.climb_reference(3., v)

    def test_rate_feedback_opposes_excess_acceleration(self):
        def axis(rate, damping):
            pilot = m.Pilot()
            pilot.kias_dot = rate
            return pilot.speed(sample(kias=85.), 85., .1, .1, damping=damping)
        self.assertGreater(axis(1., .12), axis(1., .04))
        self.assertLess(axis(-1., .12), axis(-1., .04))
        self.assertEqual(axis(0., .12), axis(0., .04))

    def test_climb_gate_needs_speed_clearance_and_half_flaps(self):
        entry = dict(alt_ft=6000.)
        s = dict(kias=81., alt_ft=6050., flaps=.5, throttle=1., fpm=200.)
        self.assertTrue(m.climb_gate(s, entry))
        for k, v in dict(kias=80., alt_ft=6049., flaps=.6, throttle=.8, fpm=0.).items():
            self.assertFalse(m.climb_gate(s | {k: v}, entry), k)

    def test_staged_go_advances_then_flies_both_notches(self):
        writes, log = [], dict(entries=[])
        api = SimpleNamespace(set_dataref=lambda name, value: writes.append((name, value)))
        entry = sample(time=0., pitch=1., fpm=-450., elevator=.1, throttle=.3, shaft_w=52900., moment_prop=-40.,
                       tas_mps=45., trim=.16, flaps=1., alt_ft=5000., active=1, coupled=1, conflict=0,
                       rpm=2500., prop_loss_n=0., moment_aero=-100.)

        class Loop:
            def __init__(self, *_):
                self.t = 0.

            def next(self, phase):
                self.t += .25
                levers = dict(writes)
                return entry | dict(time=self.t, alt_ft=5000.+10*self.t, kias=82., fpm=600., rpm=2700.,
                                    throttle=levers[m.t.THROTTLE], flaps=levers.get(m.c.FLAPS, 1.)), .25

        args = SimpleNamespace(kias=80., flaps=0, seconds=30., cg="mid", approach_power=33., hold_power=False,
                               start_flaps=0, path_deg=3., ramp=3., staged=True, accel=.8, damping=.04, smooth_climb=False,
                               hold_kias=False, arrest_sink=False)
        with patch.object(m, "Loop", Loop), patch.object(m, "stabilize"), patch.object(m, "approach", return_value=entry):
            m.go(api, log, args)
        self.assertEqual([v for n, v in writes if n == m.c.FLAPS], [.5, 0.])
        self.assertGreater(log["summary"]["half_at_s"], 3.)
        self.assertEqual(log["summary"]["clean_at_s"], 5.)
        self.assertGreater(log["summary"]["clean_height_ft"], 0.)

        class RetractingLoop(Loop):
            def next(self, phase):
                row, dt = super().next(phase)
                if row["flaps"] == 0.:
                    row["flaps"] = max(0., .5 - (row["time"]-5.)*.25)
                log["trace"].append(row)
                return row, dt

        writes.clear()
        log = dict(entries=[], trace=[])
        args.smooth_climb = True
        args.damping = .12
        with patch.object(m, "Loop", RetractingLoop), patch.object(m, "stabilize"), patch.object(
                m, "approach", return_value=entry):
            m.go(api, log, args)
        marks = {row["time"]: row for row in log["trace"]}
        for t in (5., 6., 7.):
            self.assertEqual(marks[t]["target_kias"], 81.)
            self.assertEqual(marks[t]["target_rate_kt_s"], 0.)
        self.assertEqual(marks[9.]["target_rate_kt_s"], .4)
        self.assertEqual(marks[11.]["target_rate_kt_s"], .8)
        self.assertEqual(marks[30.]["target_kias"], 96.)
        self.assertEqual(marks[30.]["target_rate_kt_s"], 0.)

    def test_last_notch_can_continue_the_entry_pilot(self):
        writes = {}
        entry = sample(time=0., pitch=6., fpm=550., elevator=-.12, throttle=1., shaft_w=120000.,
                       moment_prop=-40., tas_mps=45., trim=.16, flaps=.5, alt_ft=5000., active=1,
                       coupled=1, conflict=0, warning=0, rpm=2700., prop_loss_n=0., moment_aero=-100.)

        class Loop:
            def __init__(self, *_):
                self.t = 0.

            def next(self, phase):
                self.t += .1
                pitch = writes.get(m.c.YOKE["pitch"], entry["elevator"])
                return entry | dict(time=self.t, kias=81., flaps=max(.5-.25*self.t, 0.),
                                    elevator=pitch, warning=warning), .1

        args = SimpleNamespace(kias=80., flaps=0, seconds=8., cg="mid", approach_power=33.,
                               hold_power=False, start_flaps=50, path_deg=None, ramp=0.,
                               staged=False, hold_kias=True)
        api = SimpleNamespace(set_dataref=writes.__setitem__)
        with patch.object(m, "Loop", Loop), patch.object(m, "stabilize"), patch.object(
                m, "approach", return_value=entry):
            log = dict(entries=[])
            warning = 0
            m.go(api, log, args)
            self.assertGreater(log["summary"]["max_stick_change"], .002)
            self.assertAlmostEqual(log["summary"]["cleanup"]["travel_s"], 2.)
            self.assertEqual(log["summary"]["min_fpm"], 550.)
            self.assertEqual(writes[m.c.FLAPS], 0.)
            warning = 1
            with self.assertRaisesRegex(RuntimeError, "Incomplete speed-hold"):
                m.go(api, dict(entries=[]), args)

    def test_go_paths_and_climb_entry(self):
        self.assertAlmostEqual(m.path_angle(sample(tas_mps=44.71, fpm=-460.6)), -3., delta=.01)
        for opts in (["--hold-kias"], ["--hold-kias","--start-flaps","50","--seconds","4"],
                     ["--ramp","3","--hold-power"], ["--path-deg","0"], ["--staged","--flaps","50"],
                     ["--accel", ".5"], ["--staged", "--accel", "0"], ["--damping", ".1"],
                     ["--staged", "--damping", ".2"], ["--smooth-climb"],
                     ["--set", "sim/flightmodel/position/Q=1"], ["--set", m.t.MOD+"tune/unlisted=1"],
                     ["--start-flaps","50","--flaps","50"], ["--start-flaps","50","--path-deg","3"]):
            with patch.object(sys, "argv", ["maneuvers.py", "go", "--port", "1", "--out", "unused", *opts]), \
                    patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
                m.main()

    def test_path_entry_waits_for_the_last_sample_to_be_on_slope(self):
        api = SimpleNamespace(set_dataref=lambda name, value: None)

        class Loop:
            t = 0

            def next(self, phase):
                self.t += 1
                # All inside the 26 fpm window, only the last at 3 degrees.
                return sample(time=self.t, fpm=-440. if self.t < 12 else -460.6, tas_mps=44.71,
                              flaps=1., shaft_w=42000.), .1

        entry = m.approach(Loop(), api, m.Pilot(), 80., 33., path=3.)
        self.assertEqual(entry["time"], 12)

    def test_half_flap_climb_requires_positive_rate(self):
        writes = []
        api = SimpleNamespace(set_dataref=lambda name, value: writes.append((name, value)))
        class Loop:
            t = 0
            def next(self, phase):
                self.t += 1
                return sample(time=self.t, fpm=-10 if self.t<10 else 500, flaps=.5,
                              shaft_w=120000., throttle=1.), .1
        entry = m.approach(Loop(), api, m.Pilot(), 80., 33., climb=True)
        self.assertGreaterEqual(entry["time"], 16.)
        self.assertEqual({v for n,v in writes if n == m.c.FLAPS}, {.5})
        self.assertEqual({v for n,v in writes if n == m.t.THROTTLE}, {1.})

    def test_free_response_needs_a_larger_flap_setting(self):
        for extra in (["--flaps", "50", "--start-flaps", "50"], ["--flaps", "100", "--kias", "120"]):
            with patch.object(sys, "argv", ["maneuvers.py", "free", "--port", "1", "--out", "unused", *extra]), \
                    patch.object(sys, "stderr", io.StringIO()), self.assertRaises(SystemExit):
                m.main()

    def test_pilot_outputs_are_bounded_and_signed(self):
        p = m.Pilot()
        self.assertGreater(p.bank(sample(bank=-10.), 0., .05), 0.)
        p = m.Pilot()
        fast = [p.speed(sample(kias=100.), 80., .05) for _ in range(40)][-1]
        p = m.Pilot()
        slow = [p.speed(sample(kias=60.), 80., .05) for _ in range(40)][-1]
        self.assertGreater(fast, slow)
        for _ in range(2000):
            out = p.level(sample(fpm=-5000.), .1)
        self.assertLessEqual(out, 1.)

    def test_recovery_can_only_lower_the_original_pullout_threshold(self):
        log = {"trace": [dict(phase="entry", stalled=.2, alpha=6.),
                         dict(phase="approach", stalled=.01, alpha=8.),
                         dict(phase="approach", stalled=.22, alpha=15.1)]}
        late = dict(alpha=18.)
        self.assertEqual(m.pullout_limit(log, late, False), 16.)
        self.assertEqual(m.pullout_limit(log, late, True), 14.1)
        self.assertEqual(m.pullout_limit(log, dict(alpha=15.), True), 13.)

    def test_recovery_requires_both_reattachment_and_no_warning(self):
        row = sample(fpm=250., active=True, running=True, throttle=1., coupled=1, conflict=0, warning=0)
        self.assertTrue(m.recovery_clear(row))
        for k, v in dict(fpm=0., bank=6., warning=1, stalled=.15, throttle=.5, coupled=0, conflict=1).items():
            self.assertFalse(m.recovery_clear(row | {k: v}))

    def test_stall_summary_from_a_synthetic_trace(self):
        def row(t, phase, **k):
            r = sample(time=t, phase=phase, warning=1, hdg=200., alt_ft=6000., pitch=10., alpha=15., kcas=67.,
                       elevator=.6, stalled_l=.3, stalled_r=.2, stalled=.25)
            r.update(k)
            return r
        brk = row(10., "approach", kias=68.)
        trace = [row(10.5, "hold", bank=8.), row(11.5, "hold", bank=-4., hdg=203.),
                 row(12., "recovery", alt_ft=5920., stalled=0., kias=76.),
                 row(13., "recovery", alt_ft=5900., g=1.8, stalled=.2), row(15., "recovery", fpm=50.)]
        log = {"break": brk, "warning": row(3., "approach", kias=75.), "trace": [brk, *trace],
               "lowest": trace[3], "recovered": trace[4], "unloaded": trace[2]}
        args = type("A", (), dict(flaps=0, bank=0., power=0., weight=3150, cg="aft", pull=None,
                                  rate=1., aileron=0., hold=1.5))()
        m.analyze_stall(log, args)
        out = log["summary"]
        self.assertEqual(out["warning_margin_kias"], 7.)
        self.assertEqual(out["roll_excursion_deg"], 8.)
        self.assertEqual(out["yaw_excursion_deg"], 3.)
        self.assertEqual(out["altitude_loss_ft"], 100.)
        self.assertTrue(out["secondary_stall"])
        self.assertEqual(out["error_kias"], 68. - 71.)

        # Separation can return well below the original break angle.
        for row in trace[2:]:
            row["alpha"] = 12.
        m.analyze_stall(log, args)
        self.assertFalse(log["summary"]["secondary_stall"])
        self.assertTrue(log["summary"]["separation_returned"])
        self.assertEqual(log["summary"]["warning_at_climb"], 1)
        self.assertIsNone(log["summary"]["confirmed_s"])
        trace[2]["stalled"] = .3
        m.analyze_stall(log, args)
        self.assertIsNone(log["summary"]["separation_returned"])
        trace[-1]["stalled"] = 0.
        m.analyze_stall(log, args)
        self.assertFalse(log["summary"]["separation_returned"])

        args.power = .75
        m.analyze_stall(log, args)
        self.assertEqual(log["summary"]["break_kcas"], 67.)
        for field in ("poh", "error_kias", "error_kcas"):
            self.assertIsNone(log["summary"][field])

    def test_wrap(self):
        self.assertEqual(m.wrap(350.), -10.)
        self.assertEqual(m.wrap(-190.), 170.)


if __name__ == "__main__":
    unittest.main()
