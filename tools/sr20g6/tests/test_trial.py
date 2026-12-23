"""Offline checks of the flight-card adapter. No simulator traffic."""
from contextlib import redirect_stdout
import base64
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import trial
import capture
import lifecycle


class FlightCards(unittest.TestCase):
    def test_air_start_adjustment_is_local_to_the_fixture(self):
        for offshore, offset, expected in ((False, None, 6790), (True, None, 6000),
                                           (False, 0., 6000), (True, -3., 5997)):
            args = SimpleNamespace(alt=6000, climbing=False, lead=55, offset=offset,
                                   wb_route=offshore, isa=0)
            req = trial.request(args, {"ktas":144})["data"]["lle_air_start"]
            self.assertEqual(req["latitude"], 32. if offshore else 0.)
            self.assertAlmostEqual(req["elevation_in_meters"]/.3048, expected)

    def test_systems_sync_at_both_sites_without_moving_a_performance_start(self):
        for site in (False, True):
            args = SimpleNamespace(wb_route=site, version=139, baseline=False,
                                   acf="Aircraft/SR20 G6 Field Trials/u139b/SR20_G6.acf")
            self.assertTrue(trial.require_live_heading(args))
            args.baseline = True
            self.assertEqual(trial.require_live_heading(args), site)
            args.baseline, args.version = False, 138
            self.assertEqual(trial.require_live_heading(args), site)
        self.assertFalse(trial.require_live_heading(SimpleNamespace(version=139)))

    def test_offshore_sync_waits_for_a_valid_flight_sample(self):
        from unittest.mock import Mock
        blank = dict(time=0., kias=0., hdg=0., bank=.42, fpm=0., rpm=0., avionics=1,
                     paused=0, path_override=0, running=1)
        for heading, bug in [(49., 49.2), (0., 359.8)]:
            api = Mock()
            api.get_scalar.return_value = bug
            log = {"paused": [blank]}
            rows = [blank, blank, dict(blank, time=.16, hdg=heading, kias=128., rpm=2730.)]
            with patch("trial.snapshot", side_effect=rows) as take, patch("trial.time.sleep"):
                trial.synchronize_heading(api, log, True)
            self.assertEqual(take.call_count, 3)
            api.command.assert_called_once_with("sim/autopilot/heading_sync", .2)
            self.assertAlmostEqual(log["heading_sync"]["error"], .2)
        for key, value in (("bank", 20.4), ("time", 2.1), ("fpm", -3550.), ("path_override", 1)):
            api = Mock()
            with self.subTest(key=key), patch("trial.snapshot", return_value={**blank, key:value}):
                with self.assertRaises(RuntimeError):
                    trial.synchronize_heading(api, log, True)
                api.command.assert_not_called()
        with patch("trial.snapshot", return_value=dict(rows[-1], hdg=49.)):
            api.get_scalar.return_value = 0.
            with self.assertRaisesRegex(RuntimeError, "compass"):
                trial.synchronize_heading(api, log, True)
        api = Mock()
        trial.synchronize_heading(api, {}, False)
        api.command.assert_called_once_with("sim/autopilot/heading_sync", .2)
        api.get_scalar.assert_not_called()

    def test_screen_validates_new_flight_before_skipping_load_wait(self):
        from unittest.mock import Mock
        api = Mock()
        path = "Aircraft/SR20 G6 Field Trials/r136c/SR20_G6.acf"
        api.get_raw.return_value = path.encode()
        api.get_scalar.return_value = 1
        clock, speed, version = trial.REFS["time"], trial.POS+"groundspeed", trial.MOD+"version"
        ready = {clock: .1, speed: 0., version: 136, trial.PAUSED: 1}
        api.get_batch.side_effect = [ready | {clock: 33}, ready | {speed: 5},
                                     ready | {version: 135}, ready]
        args = SimpleNamespace(acf=path, baseline=False, version=136)
        log = dict(request=dict(data=dict(runway_start={})), screen=dict(rate=4))
        with patch.object(trial, "pause"), patch.object(trial.time, "sleep") as sleep:
            trial.load(api, args, log)
        self.assertEqual(log["screen"]["ready"], ready)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [.5, .5, .5])

    def test_all_cruise_interpolation_knots(self):
        for record in trial.rows("cruise"):
            sample = dict(record, isa_delta=record["isa_delta_c"])
            result = trial.cruise_at_sample(record, sample)
            for key in ("ktas", "power_pct", "gph", "map_inhg"):
                self.assertAlmostEqual(result[key], record[key])
            self.assertEqual(result["boundary_checks"], [])

    def test_climb_and_flow(self):
        self.assertAlmostEqual(trial.climb_targets(3150, 6000)["fpm"], 522)
        self.assertAlmostEqual(trial.climb_targets(3150, 5000)["fpm"], 579)
        self.assertAlmostEqual(trial.climb_targets(2600, 6000, 0)["fpm"], 771)
        self.assertAlmostEqual(trial.max_flow(6000), 17.)
        with self.assertRaises(ValueError):
            trial.climb_targets(3150, 16000)
        # The schedule is for a standard day. It falls in warmer air only.
        self.assertAlmostEqual(trial.max_flow(6000, 3.11), 17., places=2)
        self.assertAlmostEqual(trial.max_flow(6000, -20.), 17.)
        self.assertAlmostEqual(trial.max_flow(6000, 23.11), 17 * (276.263 / 296.26) ** .5, places=3)
        self.assertEqual(trial.climb_targets(3150, 2000, flaps=100)["kias"], 78)
        self.assertEqual(trial.climb_targets(3150, 2000, 20, flaps=50)["fpm"], 658)

    def test_off_standard_cruise_rows(self):
        hot = trial.targets(SimpleNamespace(alt=6000, map=22.3, rpm=2500, climbing=False, isa=30))
        base = trial.targets(SimpleNamespace(alt=6000, map=22.3, rpm=2500, climbing=False))
        self.assertEqual((hot["isa_delta_c"], hot["ktas"], base["ktas"]), (30, 145., 144.))
        # Fuel per horsepower is carried over from the standard-day row.
        self.assertAlmostEqual(hot["gph"] / hot["power_pct"], base["gph"] / base["power_pct"])
        self.assertLess(hot["gph_published"], hot["gph"])
        args = SimpleNamespace(isa=30)
        self.assertGreater(trial.geometric(args, 6000), 6600)
        self.assertEqual(trial.geometric(SimpleNamespace(), 6000), 6000)

    def test_settings(self):
        e, cd = trial.ACF + "parts/acf_e", trial.ACF + "bodies/acf_fuse_cd"
        self.assertEqual(trial.setting(f"{cd}=.11", .103), (cd, .11))
        self.assertEqual(trial.setting(f"{cd}*=2", .1), (cd, .2))
        self.assertEqual(trial.setting(f"{e}[2:4]*=2", [1., 1., .5, .5, .5]), (e, [1., 1., 1., 1., .5]))
        self.assertEqual(trial.setting(f"{e}[1]=.9", [1., 1., .5]), (e, [1., .9, .5]))
        self.assertEqual(trial.setting(f"{e}=.9", [1., 1.]), (e, [.9, 1.]))
        for bad in ("sim/time/paused=1", f"{e}[9]=1", f"{cd}[0]=1", f"{cd}=fast", cd):
            with self.assertRaises(ValueError):
                trial.setting(bad, [1., 1.] if bad.startswith(e) else .1)

        store = {e: [.8] * 4, cd: .103}
        names = {name: 0 for name in trial.TUNABLE}
        api = SimpleNamespace(datarefs=names, get_raw=lambda name: store.get(name, 0.),
                              get_batch=lambda items: {name: store.get(name, 0.) for name in items},
                              set_dataref=store.__setitem__)
        log = {}
        trial.apply_settings(api, SimpleNamespace(set=[f"{e}[1:3]*=1.25", f"{e}[2]=.5", f"{cd}=.12"]), log)
        self.assertEqual(store[e], [.8, 1., .5, .8])
        self.assertEqual(log["settings_before"], {e: [.8] * 4, cd: .103})
        self.assertEqual(log["settings"][cd], .12)
        trial.restore(api, log)
        self.assertEqual(store, {e: [.8] * 4, cd: .103})

    def test_synthetic_window_and_rejection(self):
        args = SimpleNamespace(alt=6000, map=22.3, rpm=2500, climbing=False)
        target = trial.targets(args)
        self.assertEqual(target["ktas"], 144.)
        sample = dict(target, kg=2600 * trial.KG, kias=131., fpm=0., bank=0., trim=.2,
                      isa_delta=0., servos=1, heading_status=2, vertical_mode=6, alt_status=2,
                      wind_mps=0., flaps=0., fuel_0=48., fuel_1=48., throttle=.8, mixture=.78)
        log = dict(target=target, samples=[dict(sample, time=i * .75) for i in range(15)])
        with redirect_stdout(io.StringIO()):
            trial.score(args, log)
            self.assertEqual(log["status"], "within_tolerance_pending_log_review")
            for row in log["samples"]:
                row["power_pct"] -= 2
            trial.score(args, log)
            self.assertEqual(log["status"], "out_of_tolerance")
            self.assertAlmostEqual(log["comparison"]["power_delta_pp"], -2)
            log["samples"][8]["bank"] = 4.
            trial.score(args, log)
            self.assertEqual(log["status"], "rejected")
            self.assertIn("bank", log["measurement_rejections"][0])
        self.assertTrue(trial.mode_ok(sample, False))
        self.assertFalse(trial.mode_ok(dict(sample, alt_status=1), False))

    def test_fixed_inputs_during_probe(self):
        class Spy:
            def set_dataref(self, *args):
                raise AssertionError(f"Unexpected control input {args}")

        args = SimpleNamespace(climbing=False, throttle=.9, mixture=.6)
        state = dict(map_inhg=20., gph=12.)
        self.assertFalse(trial.adjust(Spy(), state, args, dict(map_inhg=23., gph=13., rpm=2500)))

    def test_power_bounds_and_stability(self):
        args = SimpleNamespace(climbing=False, throttle=None, mixture=None, baseline=False)
        command = {}
        spy = SimpleNamespace(set_dataref=command.__setitem__)
        target = dict(map_inhg=22.3, gph=11., rpm=2500)
        s = dict(map_inhg=15., gph=10., throttle=.72, mixture=.8, rpm=2500, governor_rpm=2500)
        trial.adjust(spy, s, args, target)
        self.assertAlmostEqual(command[trial.THROTTLE], .765)
        trial.adjust(spy, dict(s, throttle=.86), args, target)
        self.assertEqual(command[trial.THROTTLE], .875)
        settled = dict(s, **target)
        self.assertTrue(trial.power_stable([settled] * 4, args, target))
        self.assertFalse(trial.power_stable([settled] * 3 + [dict(settled, rpm=2600)], args, target))

    def test_capture_toggles_are_paired(self):
        state = {trial.PAUSED: 1, trial.MOD + "version": 100,
                 capture.VIEW + "view_type": 1026, capture.VIEW + "view_is_external": 0}
        commands = []
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shots = root / "Output/screenshots"
            shots.mkdir(parents=True)
            args = SimpleNamespace(xplane=root, out=root, baseline=False, exterior=True)
            def command(name, duration):
                commands.append(name)
                self.assertEqual(duration, .2)
                if name in (capture.CIRCLE, capture.COCKPIT):
                    state[capture.VIEW + "view_is_external"] = int(name == capture.CIRCLE)
                if name == capture.SHOT:
                    (shots / f"{len(commands)}.png").write_bytes(
                        bytes.fromhex("89504e470d0a1a0a0000000049454e44ae426082"))
            api = SimpleNamespace(get_batch=lambda names: {name: state[name] for name in names},
                                  get_raw=lambda name: base64.b64encode(trial.PATH.encode()).decode(),
                                  get_scalar=state.__getitem__, command=command, datarefs=state,
                                  commands={capture.MONITOR, capture.MFD}, refresh_catalogs=lambda: None)
            log = dict(captures={})
            with patch.object(capture.time, "sleep"), redirect_stdout(io.StringIO()):
                capture.capture(api, args, log)
            self.assertEqual(log["before"], log["after"])
            self.assertEqual(set(log["captures"]), {"cockpit", "monitor", "mfd", "exterior"})
            self.assertEqual(commands.count(capture.MONITOR), 2)
            self.assertEqual(commands.count(capture.MFD), 2)
            self.assertEqual(commands[-1], capture.COCKPIT)

    def test_fuel_map_release_from_scaled_pause(self):
        first = dict(version=138, bsfc_ratio=.9966, mixture=.55)
        first.update(dict.fromkeys(lifecycle.MAP_POINTS, .9966 * 8e-8))
        native = first | dict.fromkeys(lifecycle.MAP_POINTS, 8e-8) | {"bsfc_ratio": 1.}
        self.assertTrue(lifecycle.fuel_matches(first, first, 1))
        self.assertTrue(lifecycle.fuel_matches(first, native, 0))
        self.assertFalse(lifecycle.fuel_matches(first, first, 0))
        for key in lifecycle.MAP_POINTS:
            self.assertFalse(lifecycle.fuel_matches(first, native | {key: first[key]}, 0))
        for bad in (0., float("nan"), .5, 2.1):
            self.assertFalse(lifecycle.fuel_matches(first | {"bsfc_ratio": bad}, native, 0))

    def test_descent_map_release_preserves_cruise_and_legacy_bounds(self):
        first = dict(version=138, bsfc_ratio=2.5, running=1, power_loss=0.,
                     mixture=1., rpm=2112., map_inhg=10.5)
        first.update(dict.fromkeys(lifecycle.MAP_POINTS, 2e-7))
        native = first | dict.fromkeys(lifecycle.MAP_POINTS, 8e-8) | {"bsfc_ratio": 1.}
        self.assertTrue(lifecycle.fuel_matches(first, first, 1))
        self.assertTrue(lifecycle.fuel_matches(first, native, 0))
        self.assertFalse(lifecycle.fuel_matches(first, first, 0))
        for k, v in (("version", 137), ("map_inhg", 12.), ("map_inhg", 7.2), ("rpm", 1800.),
                     ("rpm", 2400.), ("mixture", .62), ("running", 0), ("power_loss", .1),
                     ("bsfc_ratio", 3.01), (lifecycle.MAP_POINTS[0], 1.e-6)):
            changed = first | {k: v}
            with self.subTest(change=k):
                self.assertFalse(lifecycle.fuel_matches(changed, changed, 1))

    def test_lifecycle_and_recovery(self):
        for version, disturb in ((100, False), (100, True), (138, False), (138, True)):
            state = dict(paused=1, time=0., servos=1, vertical_mode=6, alt_status=2, heading_status=2, mixture=.95,
                         enabled=1, running=1, kias=125., aircraft_match=1, version=version, state_ok=1)
            writes = []
            def command(name, duration):
                self.assertIn(name, ("sim/operation/pause_on", "sim/operation/pause_off"))
                self.assertEqual(duration, .2)
                state["paused"] = int(name.endswith("_on"))
            def set_value(name, value):
                self.assertEqual(name, trial.MOD + "enabled")
                writes.append(value)
                state["enabled"] = value
                if disturb and not value:
                    state["servos"] = 0
            def read(names):
                if not state["paused"]:
                    state["time"] += .2
                active = int(state["enabled"] and (version == 138 or not state["paused"]))
                state.update(active=active, coupled=active, throttle_override=active, prop_override=active,
                             ias_active=active, ias_override=active)
                state["bsfc_ratio"] = 1.25 if active else 1.
                for point in lifecycle.MAP_POINTS:
                    state[point] = state["bsfc_ratio"] * 8e-8
                return {v: state.get(k, 0.) for k, v in lifecycle.READS.items() if v in names}
            api = SimpleNamespace(refresh_catalogs=lambda: None, require_datarefs=lambda names: None,
                                  get_raw=lambda name: base64.b64encode(trial.PATH.encode()).decode(),
                                  get_batch=read, get_scalar=lambda name: read([name])[name],
                                  command=command, set_dataref=set_value)
            log = dict(version=version, trace={})
            with patch.object(trial.time, "sleep"), redirect_stdout(io.StringIO()):
                if disturb:
                    with self.assertRaisesRegex(RuntimeError, "active HDG"):
                        lifecycle.run(api, log)
                else:
                    lifecycle.run(api, log)
                    self.assertEqual(log["status"], "pass")
            self.assertEqual(writes, [0, 1])
            self.assertEqual(state["paused"], 1)

    def test_offline_full_card(self):
        # A simulated API contract only. The fixture does not model flight.
        for climbing in (False, True):
            args = SimpleNamespace(alt=6000, map=22.3, rpm=2500, climbing=climbing,
                                   case="climb" if climbing else "cruise", weight=3150,
                                   lead=55, offset=0, bug_offset=0, baseline=False, version=100,
                                   throttle=None, mixture=None)
            t = trial.targets(args)
            state = {name: 0. for name in trial.REFS.values()}
            initial = dict(kg=t["weight_lb"] * trial.KG, kias=t.get("kias", 130), time=0.,
                           tas_mps=t.get("ktas", 103) * trial.MPS, running=[1], servos=1,
                           shaft_w=[t.get("power_pct", 90) * 215 * 745.7 / 100],
                           heading_status=2, vertical_mode=5 if climbing else 6,
                           alt_status=2, speed_status=2, avionics=1, fuel=[0.] * 9,
                           stations=[0.] * 9, path_override=[0] * 20, prop_override=1, throttle_override=1,
                           pa_ft=6000., oat_c=3.12, fpm=t.get("fpm", 0.), rpm=[t["rpm"]],
                           fuel_kg_s=[t["gph"] * trial.KG * 6 / 3600], map_inhg=[args.map])
            state.update({trial.REFS[key]: value for key, value in initial.items()})
            state.update({trial.MOD + "version": 100, trial.MOD + "active": 1,
                          trial.MOD + "governor_rpm": t["rpm"], trial.MOD + "throttle_cmd": .8,
                          "sim/aircraft/view/acf_relative_path": base64.b64encode(trial.PATH.encode()).decode()})
            for key in ("wind_speed_kts", "shear_speed_kts", "turbulence"):
                state[trial.WX + key] = [0., 0.]
            commands = []
            def command(name, duration):
                commands.append((name, duration))
                if name.endswith("pause_on"):
                    state[trial.PAUSED] = 1
                elif name.endswith("pause_off"):
                    state[trial.PAUSED] = 0
            def sleep(seconds):
                if not state[trial.PAUSED]:
                    state[trial.REFS["time"]] += seconds
            api = SimpleNamespace(get_batch=lambda names: {name: state[name] for name in names},
                                  get_raw=state.__getitem__, get_scalar=state.__getitem__,
                                  set_dataref=state.__setitem__, command=command, datarefs=state,
                                  require_datarefs=lambda names: self.assertTrue(set(names) <= set(state)),
                                  refresh_catalogs=lambda: None,
                                  load_flight=lambda body: self.assertEqual(body["data"]["aircraft"]["path"], trial.PATH))
            log = dict(request=trial.request(args, t), target=t)
            with patch.object(trial.time, "sleep", sleep), redirect_stdout(io.StringIO()):
                trial.load(api, args, log)
                trial.setup(api, args, log)
                trial.fly(api, args, log)
                trial.score(args, log)
            self.assertTrue(all(duration == .2 for _, duration in commands))
            self.assertEqual(log["status"], "within_tolerance_pending_log_review")
            self.assertEqual(len(log["samples"]), 15)


if __name__ == "__main__":
    unittest.main()
