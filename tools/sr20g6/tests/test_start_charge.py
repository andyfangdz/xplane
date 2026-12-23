"""Check that a BAT 1 run observes the circuit and reports the full hold."""
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from start_card import Card, charge_response, check_probe_options, measured_probes, probe_refs, soak_parked


def recorded(pct=96.):
    trace = [dict(phase="crank", starter_amps=150., bat1_amps=-170.),
             dict(phase="acquire_1000", time=19.2, generators=[0, 0], bat1_amps=-10.)]
    for i in range(500):
        t = i/4
        phase = ("post_start" if not i else "acquire_1600" if t < 4. else "warmup" if t < 115 else "idle")
        trace.append(dict(time=20.+t, phase=phase, running=1, alt1_online=1, alt2_online=1, battery=[1, 1],
                          generators=[1, 1], m1_volts=27.65, alt1_amps=19.8, alt2_amps=12.9,
                          bat1_alert=0, starter_amps=0., external_amps=0., bat1_amps=5.,
                          bat1_charge_pct=min(100., pct+t*.95*5./396.)))
    trace.append(dict(phase="shutdown"))
    return dict(trace=trace, starter_seen=True, warmup=True)


class StartupProbes(unittest.TestCase):
    def test_late_starter_release_gets_one_verified_key_reset_at_rest(self):
        from start_card import MAG
        stopped = dict(parked=1, applied=1., field_rpm=0., key=3, starter=0, running=0,
                       battery=[0,0], generators=[0,0], avionics=0, strobe=0, pump=0,
                       selector=0, tanks=0, throttle_override=0, prop_override=0, throttle=0., mixture=0.)
        pilot = SimpleNamespace(origin=True, log={}, api=Mock(), cmd=Mock(), refs={},
                                read=Mock(side_effect=[dict(stopped, key=4, starter=1), stopped,
                                                       dict(stopped, key=0)]))
        with patch("start_card.time.sleep"), patch("start_card.t.pause"):
            Card.restore(pilot)
        self.assertTrue(pilot.log["key_off_retry"])
        self.assertEqual(pilot.read.call_count, 3)
        self.assertEqual(sum(c.args == (MAG+"off_1",) for c in pilot.cmd.call_args_list), 2)
        self.assertEqual(pilot.log["restored"]["key"], 0)

    def test_restart_checks_are_scoped_to_this_crank(self):
        def attempt(prime=0., mixture=0., starter=1):
            pilot = SimpleNamespace(
                api=Mock(), cmd=Mock(), set_rpm=Mock(), warm=True,
                args=SimpleNamespace(rich_crank=False, crank_sec=2.),
                log={"warm_stopped": {"time": 89.}},
                trace=[dict(time=5., phase="crank", mixture=0., prime_s=3.2, starter=1, crank_s=1.4),
                       dict(time=6., phase="pressure", starter=0, crank_s=2.)],
            )
            def read(phase):
                row = dict(phase=phase, time=90., running=0, starter=0, key=3,
                           oil_f=160., field_rpm=0., mixture=0., prime_s=0.)
                pilot.trace.append(row)
                return row
            def wait(name, limit, condition, *extra):
                row = dict(phase=name, time=91., running=1, starter=starter, crank_s=.3,
                           prime_s=prime, mixture=mixture, oil_psi=4.)
                if name != "crank":
                    row.update(time=92., oil_psi=44., starter=0, mixture=1., coupled=1, rpm=815.,
                               avionics=True, pump=0, generators=[1,1])
                self.assertTrue(condition(row, 2.))
                pilot.trace.append(row)
                return row
            pilot.read, pilot.wait = read, wait
            with patch("start_card.time.sleep"):
                Card.crank(pilot)
            return pilot.log

        result = attempt()
        self.assertEqual(result["max_crank_sec"], .3)
        self.assertTrue(result["starter_seen"])
        self.assertFalse(attempt(starter=0)["starter_seen"])
        for invalid in (dict(prime=.8), dict(mixture=.45)):
            with self.assertRaisesRegex(RuntimeError, "before restart"):
                attempt(**invalid)

    def test_temperatures_keep_the_four_individual_cylinders(self):
        self.assertEqual(measured_probes([0., 100., 20., 10., 200.]), [32., 212., 68., 50.])
        for invalid in ([], 1400., [0., 0., 0.], [0., 1., float('nan'), 3.]):
            with self.assertRaises(RuntimeError):
                measured_probes(invalid)

    def test_diagnostic_options(self):
        trial = "Aircraft/SR20 G6 Field Trials/u139i/SR20_G6.acf"
        options = dict(probes=True, version=139, warmup=True, warmup_rpm=1200, acf=trial,
                       hot_hold=False, measure_charge=False)
        check_probe_options(SimpleNamespace(**options))
        for change in (dict(warmup=False), dict(acf="Aircraft/Other/test.acf"), dict(version=138),
                       dict(probes=False), dict(measure_charge=True), dict(hot_hold=True)):
            with self.assertRaises(ValueError):
                check_probe_options(SimpleNamespace(**{**options, **change}))

    def test_prompt_advance_requires_heated_restart_and_short_pulse(self):
        args = dict(version=139, warmup=True, probes=True, warmup_rpm=1600, hot_hold=False,
                    acf="Aircraft/SR20 G6 Field Trials/u139m/SR20_G6.acf",
                    warm_restart=True, measure_charge=False, direct_warmup=True, heated_restart=True,
                    prompt_throttle=True, soak_seconds=135, crank_sec=1.25)
        check_probe_options(SimpleNamespace(**args))
        for changes in (dict(warm_restart=False), dict(heated_restart=False), dict(soak_seconds=0),
                        dict(crank_sec=2.), dict(direct_warmup=False)):
            with self.assertRaises(ValueError):
                check_probe_options(SimpleNamespace(**(args | changes)))

    def test_lean_hold_only_on_a_separate_cold_probe_comparison(self):
        args = dict(version=139, warmup=True, probes=True, warmup_rpm=1600, hot_hold=False,
                    acf="Aircraft/SR20 G6 Field Trials/u139m/SR20_G6.acf",
                    warm_restart=False, measure_charge=False, lean_hold=True)
        check_probe_options(SimpleNamespace(**args))
        for changes in (dict(warm_restart=True), dict(warmup_rpm=1200), dict(warmup=False),
                        dict(probes=False), dict(hot_hold=True), dict(measure_charge=True)):
            with self.assertRaises(ValueError):
                check_probe_options(SimpleNamespace(**(args | changes)))

    def test_probes_separate_early_throttle_and_warm_soak(self):
        args = dict(version=139, warmup=True, probes=True, warmup_rpm=1600, hot_hold=False,
                    acf="Aircraft/SR20 G6 Field Trials/u139m/SR20_G6.acf",
                    warm_restart=False, measure_charge=False, direct_warmup=True)
        check_probe_options(SimpleNamespace(**args))
        for changes in (dict(warm_restart=True), dict(warmup_rpm=1200), dict(soak_seconds=1),
                        dict(probes=False), dict(warmup=False)):
            with self.assertRaises(ValueError):
                check_probe_options(SimpleNamespace(**(args | changes)))
        args.update(warm_restart=True, warmup_rpm=1000, direct_warmup=False, soak_seconds=28)
        check_probe_options(SimpleNamespace(**args))
        for changes in (dict(warm_restart=False), dict(soak_seconds=91), dict(soak_seconds=-1)):
            with self.assertRaises(ValueError):
                check_probe_options(SimpleNamespace(**(args | changes)))

    def test_heated_cycle_requires_direct_probes_and_a_bounded_soak(self):
        args = dict(version=139, warmup=True, probes=True, warmup_rpm=1600, hot_hold=False,
                    acf="Aircraft/SR20 G6 Field Trials/u139n/SR20_G6.acf", warm_restart=True,
                    measure_charge=False, direct_warmup=True, heated_restart=True, soak_seconds=135)
        check_probe_options(SimpleNamespace(**args))
        check_probe_options(SimpleNamespace(**(args | dict(warmup_rpm=1200))))
        check_probe_options(SimpleNamespace(**(args | dict(warmup_rpm=1000, moderate_heat=True))))
        check_probe_options(SimpleNamespace(**(args | dict(hot_oil=True, soak_seconds=640))))
        for seconds in (270, 465, 640, 720):
            check_probe_options(SimpleNamespace(**(args | dict(warmup_rpm=1200, soak_seconds=seconds))))
        for changes in (dict(warm_restart=False), dict(direct_warmup=False), dict(warmup_rpm=1100),
                        dict(heated_restart=False, moderate_heat=True, direct_warmup=False, soak_seconds=20),
                        dict(warmup_rpm=1200, prompt_throttle=True, crank_sec=1.25),
                        dict(hot_oil=True, moderate_heat=True),
                        dict(hot_oil=True, heated_restart=False, direct_warmup=False, soak_seconds=20),
                        dict(soak_seconds=721), dict(soak_seconds=0), dict(probes=False), dict(hot_hold=True)):
            with self.assertRaises(ValueError):
                check_probe_options(SimpleNamespace(**(args | changes)))

    def test_wait_checks_the_pilots_socket_before_a_control_callback(self):
        from trial import MOD
        for phase in ("warm_idle", "preheat", "hot_idle", "soak", "warmup", "fixed_control", "dry_cool"):
            now = [0.]
            pilot = SimpleNamespace(args=SimpleNamespace(version=139), trace=[dict(time=0.)], api=Mock())

            def get_sample(name):
                self.assertEqual(name, phase)
                return dict(time=now[0])

            def advance(dt):
                now[0] += dt

            pilot.read = get_sample
            pilot.api.get_scalar.return_value = 139
            with patch("start_card.time.sleep", advance), patch("start_card.time.monotonic", lambda: now[0]):
                end = Card.wait(pilot, phase, 85, lambda p, dt: dt >= 74., .25)
                self.assertEqual(end["time"], 74.)
                self.assertEqual(pilot.api.get_scalar.call_count, 14)
                pilot.api.get_scalar.assert_called_with(MOD+"version")
                now[0] = 0.
                pilot.api.get_scalar.return_value = 138
                callback = Mock(return_value=False)
                with self.assertRaisesRegex(RuntimeError, "Trial changed"):
                    Card.wait(pilot, phase, 85, callback, .25)
                self.assertEqual(callback.call_count, 19)
                pilot.api.set_dataref.assert_not_called()
                pilot.api.command.assert_not_called()

    def test_wait_does_not_retry_a_write_after_losing_the_link(self):
        def fail(row, dt):
            pilot.api.set_dataref("test", 1.)

        pilot = SimpleNamespace(args=SimpleNamespace(version=139), trace=[dict(time=0.)],
                                read=Mock(return_value=dict(time=5.5)), api=Mock())
        pilot.api.get_scalar.return_value = 139
        pilot.api.set_dataref.side_effect = ConnectionAbortedError("closed")
        with patch("start_card.time.sleep"), self.assertRaises(ConnectionAbortedError):
            Card.wait(pilot, "preheat", 410, fail)
        pilot.api.set_dataref.assert_called_once()

    def test_heating_profiles_need_oil_and_heads_then_stable_idle(self):
        from trial import THROTTLE
        for moderate, hot, oil, head, limit in ((True, False, 150., 296., 292.),
                                               (False, False, 166., 322., 315.),
                                               (False, True, 186., 350., 315.)):
            args = SimpleNamespace(moderate_heat=moderate, hot_oil=hot, version=139)
            pilot = SimpleNamespace(args=args, set_rpm=Mock(), api=Mock(), trace=[dict(time=0.)], log={})

            def wait(name, _, check, interval):
                row = dict(time=35., rpm=1600., mixture=1., throttle=.27, oil_f=oil, raw_cht_f=[head]*4,
                           key=3, generators=[1,1], pump=0, oat_c=20.)
                if name == "preheat":
                    self.assertFalse(check(row | dict(oil_f=oil-.1), 35.))
                    self.assertFalse(check(row | dict(raw_cht_f=[head-.1]*4), 35.))
                    self.assertFalse(check(row, 29.))
                    self.assertTrue(check(row, 35.))
                else:
                    self.assertEqual(name, "hot_idle")
                    row.update(time=60., throttle=0., rpm=720., raw_cht_f=[limit]*4)
                    self.assertFalse(check(row | dict(raw_cht_f=[limit+.1]*4), 25.))
                    self.assertFalse(check(row, 19.))
                    self.assertTrue(check(row, 20.))
                return row

            pilot.wait = wait
            self.assertEqual(Card.heat_before_stop(pilot)["rpm"], 720.)
            pilot.set_rpm.assert_called_once_with(1600)
            pilot.api.set_dataref.assert_called_once_with(THROTTLE, 0.)

    def test_heating_requires_stationary_idle_before_adding_power(self):
        from start_card import settled_for_heat
        rows = [dict(phase="warm_idle", time=i/4, brake=1., applied=1., throttle=0.,
                     groundspeed=.0004) for i in range(10)]
        self.assertTrue(settled_for_heat(rows))
        self.assertFalse(settled_for_heat([]))
        self.assertFalse(settled_for_heat(rows[-8:]))
        self.assertFalse(settled_for_heat(rows[:4]+rows[6:]))
        for update in (dict(groundspeed=.0034), dict(brake=0.), dict(applied=.9),
                       dict(phase="warm_initial"), dict(throttle=.12)):
            self.assertFalse(settled_for_heat([*rows[:-2], rows[-2] | update, rows[-1]]))
            self.assertTrue(settled_for_heat([rows[0] | update, *rows[1:]]))

    def test_rocking_prop_during_soak_delays_the_restart(self):
        s = dict(active=1, parked=1, running=0, field_rpm=.114, mixture=0., oil_f=118.,
                 battery=[0, 0], generators=[0, 0], key=0, starter=0, pump=0, avionics=0, coupled=0)
        self.assertFalse(soak_parked(s))
        self.assertTrue(soak_parked(dict(s, field_rpm=0.)))
        for updates in (dict(field_rpm=1.), dict(parked=0), dict(running=1),
                        dict(key=3), dict(battery=[1, 0]), dict(starter=1)):
            with self.assertRaises(RuntimeError):
                soak_parked(s | updates)

    def test_samples_and_clock(self):
        api = Mock(datarefs={})
        args = SimpleNamespace(version=139, warmup=True, probes=True)
        c = Card(api, args, {})
        self.assertTrue(set(probe_refs(api)) <= set(c.refs))
        values = dict.fromkeys(c.refs.values(), 0.)
        for k in ("rate", "speed"):
            values[c.refs[k]] = 1
        values[c.refs["version"]] = 139
        values[c.refs["raw_egt_f"]] = [600., 620., 660., 700., 0.]
        values[c.refs["raw_cht_f"]] = [120., 150., 187., 210.]
        values[c.refs["egt1_f"]] = 1300.
        api.get_batch.return_value = values
        row = c.read("probe")
        self.assertEqual(row["raw_egt_f"], [1112., 1148., 1220., 1292.])
        self.assertEqual(row["egt1_f"], 1300.)
        for k in ("speed", "rate", "replay"):
            api.get_batch.return_value = dict(values, **{c.refs[k]: 2.})
            with self.assertRaisesRegex(RuntimeError, "clock changed"):
                c.read("other")


class Meter(unittest.TestCase):
    def test_measured_and_full_charge(self):
        for start in (96., 99.):
            result = charge_response(recorded(start))
            self.assertEqual(result["start_pct"], start)
            self.assertAlmostEqual(result["end_pct"], min(100., start+124.75*5*.95/396.))
            self.assertLess(result["max_error_pct"], .00001)
            self.assertEqual(result["measured_a"]["120"], 5.)
            self.assertNotIn("180", result["measured_a"])

    def test_one_sample_spike_does_not_replace_median(self):
        log = recorded()
        log["trace"][2+12]["bat1_amps"] = 9.
        result = charge_response(log)
        self.assertEqual(result["measured_a"]["3"], 5.)

    def test_reject_external_power_missed_crank_missing_time_and_charge_disagreement(self):
        for index, key, value in (
            (0, "bat1_amps", 0.), (0, "starter_amps", 0.), (1, "time", 17.), (1, "bat1_amps", 1.),
            (10, "time", 50.), (10, "bat1_charge_pct", 96.9), (11, "alt1_amps", 0.),
            (21, "starter_amps", 78.), (52, "external_amps", 2.), (42, "m1_volts", 24.),
            (70, "alt2_online", 0), (80, "bat1_alert", 1), (10, "running", 0),
            (90, "phase", "shutdown"), (100, "phase", "warm_stop"),
        ):
            log = recorded()
            log["trace"][index][key] = value
            with self.assertRaises(RuntimeError, msg=key):
                charge_response(log)
