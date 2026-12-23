"""Synthetic event, loading and pilot-control checks. No X-Plane required."""
from contextlib import redirect_stdout
import io
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import takeoff as card
import static as sweep


class ScreenClockTests(unittest.TestCase):
    def test_partial_clock_write_is_always_restored(self):
        from unittest.mock import Mock
        api = Mock()
        log = dict(screen=dict(armed=True, changes=[]))
        ground = card.SCREEN_REFS["ground_rate"]
        api.get_batch.side_effect = [{card.RATE: 4, ground: 2}, {card.RATE: 1, ground: 1}]
        with self.assertRaisesRegex(RuntimeError, "rate"):
            card.screen_rate(api, log, 4)
        errors = []
        card.restore_clock(api, log, errors)
        self.assertEqual(errors, [])
        self.assertTrue(log["screen"]["restored"])
        api.set_dataref.assert_called_with(card.RATE, 1)
        api.get_batch.side_effect = RuntimeError("unavailable")
        card.restore_clock(api, log, errors)
        self.assertIn("unavailable", errors[0])


class Fixture:
    def __init__(self):
        self.values = dict.fromkeys([*card.REFS.values(), *card.c.FOREIGN, *card.c.POWER, card.PUMP], 0)
        self.values.update({card.REFS[k]: v for k, v in {
            "paused": 1, "version": 110, "aircraft_match": 1, "active": 1,
            "throttle_override": 1, "prop_override": 1, "valve": 1,
            "true_psi": 209.6, "running": [1], "path_override": [0], "rpm": [2700],
            "kg": 3150 * card.t.KG, "oat_c": 14.66, "pa_ft": 171,
            "fuel_kg_s": [19.9145 * card.t.KG / 600], "gear": [1, 1, 1], "pump": [0],
            "tire_vertical": [750., 6100., 5800.], "tire_deflection": [.004, .025, .023],
        }.items()})
        for name in card.LOADING:
            self.values[card.t.WT + name] = [0.] * 9
        self.require_datarefs = lambda names: [self.values[r] for r in names]
        self.ft = 0

    def get_raw(self, name):
        value = self.values[name]
        return value.copy() if isinstance(value, list) else value

    def get_scalar(self, name):
        raw = self.get_raw(name)
        return raw[0] if isinstance(raw, list) else raw

    def set_dataref(self, name, value):
        if name not in [*card.c.YOKE.values(), *card.c.POWER, card.BRAKE, card.VALVE, card.c.LOCK,
                         *(card.t.WT + n for n in card.LOADING)]:
            raise AssertionError(f"Non-pilot write: {name}")
        self.values[name] = value

    def command(self, name, duration):
        if name.startswith("sim/operation/pause_"):
            self.values[card.t.PAUSED] = int(name.endswith("_on"))
        if name.startswith(card.PUMP):
            self.values[card.REFS["pump"]] = [int(name.endswith("_boost"))]

    def get_batch(self, names):
        if not self.values[card.t.PAUSED]:
            self.values[card.REFS["time"]] += .1
            self.values[card.REFS["flaps"]] = self.values[card.c.FLAPS]
            self.values[card.REFS["applied"]] = self.values[card.BRAKE]
            if not self.values[card.BRAKE]:
                self.ft += 12
                self.values[card.REFS["local_z"]] = -self.ft / card.FEET
                self.values[card.REFS["y_agl"]] = max(0, self.ft - 1710)/17/card.FEET
                self.values[card.REFS["kias"]] = min(75 * self.ft / 1710, 75 + max(0, self.ft - 1710)/140)
                if self.ft > 1710:
                    self.values[card.REFS["gear"]] = [0, 0, 0]
        return {k: self.values[k] for k in names}


def run_sample(api, **options):
    log = dict(settling=[], runup=[], trace=[], version=110)
    with patch.object(card.t, "load"), patch.object(card.time, "sleep"), redirect_stdout(io.StringIO()):
        card.run(api, SimpleNamespace(version=110, **options), log)
    return log


class TakeoffTest(unittest.TestCase):
    def test_gear_rates_keep_sign_and_wheel_identity(self):
        api = Fixture()
        api.values[card.REFS["paused"]] = 0
        api.values[card.c.LOCK] = 1
        api.values.update({card.GEAR_MOTION["deflection_rate_mps"]: [0., -.12, .03],
                           card.GEAR_MOTION["vertical_mps"]: .05, card.GEAR_MOTION["frame_s"]: .006})
        log = dict(trace_refs=card.REFS | card.GEAR_MOTION, settling=[])
        s = card.read(api, log, "settling")
        self.assertEqual((s["deflection_rate_mps_left"], s["deflection_rate_mps_right"]), (-.12, .03))
        self.assertEqual(s["vertical_mps"], .05)

    def test_rotation_loads_are_individual_finite_samples(self):
        api = Fixture()
        flight = run_sample(api)
        r = flight["trace"][0]
        self.assertEqual((r["tire_vertical_nose"], r["tire_vertical_left"], r["tire_vertical_right"]),
                         (750., 6100., 5800.))
        self.assertEqual(r["tire_deflection_left"], .025)
        self.assertEqual(flight["trace"][-1]["gear_right"], 0)
        api.values[card.REFS["tire_vertical"]][2] = float("nan")
        with self.assertRaisesRegex(RuntimeError, "Nonfinite telemetry"):
            run_sample(api)

    def test_weather_and_poh(self):
        data = card.request()["data"]
        self.assertEqual(data["runway_start"], {"airport_id": "KCDW", "runway": "22"})
        self.assertNotIn("lle_air_start", data)
        self.assertEqual(card.reference(0, 15)["roll_ft"], 1685)
        self.assertEqual(card.reference(1000, 10)["total_ft"], 2675)
        self.assertEqual(card.reference(500, 5)["roll_ft"], (1503+1623+1653+1784)/4)
        with self.assertRaises(ValueError):
            card.reference(-1, 15)

    def test_independent_takeoff_runway(self):
        data = card.request(field="KMMU", oat=5.)["data"]
        self.assertEqual(data["runway_start"], {"airport_id": "KMMU", "runway": "23"})
        met = data["weather"]["definition"]
        self.assertAlmostEqual(met["elevation_in_meters"], 187 * .3048)
        self.assertAlmostEqual(met["latitude_in_degrees"], 40.8064135)
        self.assertEqual(met["temperature_in_degrees_celsius"], 5.)
        self.assertAlmostEqual(card.pressure_altitude(1013.25, 187.), 187.)
        with self.assertRaises(KeyError):
            card.request(field="unsupported")

    def test_runway_projection(self):
        angle = math.radians(209)
        origin = dict(psi=209, local_x=500, local_z=100, y_agl=.01)
        s = dict(psi=208, local_x=500+100*math.sin(angle), local_z=100-100*math.cos(angle),
                 y_agl=.01+50*.3048)
        card.relative(s, origin)
        self.assertAlmostEqual(s["height_ft"], 50)
        self.assertAlmostEqual(s["ft"], 100*card.FEET)
        self.assertAlmostEqual(s["lateral_m"], 0)
        self.assertEqual(s["error_deg"], -1)

    def test_interpolation_removes_anticipation_and_preserves_cue(self):
        for ms in (1, 15, 29):
            start, end = 1 + (ms-30)/1000, 1 + ms/1000
            pair = [dict(time=t, kias=71.+2*(t-1)) for t in (start, end)]
            self.assertAlmostEqual(card.cue_time(*pair, 71.), 1.)
        with self.assertRaises(ValueError):
            card.cue_time(*pair, 69.)
        log = run_sample(Fixture(), interpolate_cue=True)
        crossing = next(r for r in log["trace"] if r["kias"] >= 71)
        self.assertLessEqual(log["cue_time_s"], crossing["time"])
        at_cue = dict(crossing, time=log["cue_time_s"], stick_pitch=0.)
        self.assertEqual(card.pilot(at_cue, log["cue_time_s"], 6., .04, 81, .33, .17,
                                    interpolated=True)["pitch"], 0.)

    def test_inclusive_runway_distances(self):
        for key in ("roll_ft", "total_ft"):
            for error in (-10.001, -10., -8., 8., 10., 10.001):
                with self.subTest(key=key, error=error):
                    log = run_sample(Fixture())
                    log["target"].update(roll_ft=1710., total_ft=2560.)
                    log["target"][key] /= 1.+error/100.
                    card.score(log)
                    self.assertEqual(log["status"], "out_of_tolerance" if abs(error) > 10.
                                     else "within_tolerance_pending_log_review")

    def test_event_brackets(self):
        log = run_sample(Fixture())
        self.assertEqual(log["settings_before"], {})
        self.assertEqual(log["status"], "within_tolerance_pending_log_review")
        self.assertAlmostEqual(log["measured"]["roll_ft"], 1710)
        self.assertAlmostEqual(log["measured"]["total_ft"], 2560)
        self.assertTrue(71 <= log["rotation_kias"] < 72)
        self.assertTrue(all(not r["commands"]["pitch"] for r in log["trace"] if r["kias"] < 71))
        self.assertEqual(log["after"][card.VALVE], 1)
        self.assertEqual(log["after"][card.c.LOCK], 0)
        self.assertEqual(log["after"][card.REFS["pump"]], 0)
        self.assertEqual(log["after"][card.t.PAUSED], 1)
        log["trace"][-3]["wheels"] = 1
        log["trace"][2]["rpm"] = 2400
        card.score(log)
        self.assertEqual(log["status"], "rejected")
        self.assertEqual(log["rejections"], ["wheel recontact", "engine"])

    def test_first_liftoff_can_precede_sampled_wheels_clear(self):
        log = run_sample(Fixture())
        rows = log["trace"]
        first = next(i for i, r in enumerate(rows) if not r["wheels"])
        for i, r in enumerate(rows):
            r.update(wheels_off=7 + int(i >= first - 1) + int(i >= first), brake_phase=0)
        card.score(log)
        self.assertEqual(log["measured"]["roll_bracket_ft"], [rows[i]["ft"] for i in (first-2, first-1)])
        self.assertEqual(log["measured"]["liftoff_kias"], sum(rows[i]["kias"] for i in (first-2, first-1))/2.)
        self.assertEqual(card.check_recorder(log, "takeoff")["failures"], ["frame wheel recontact"])
        rows[first-1]["wheels_off"] = 7
        card.score(log)
        self.assertAlmostEqual(log["measured"]["roll_ft"], 1710.)
        window, = card.departure_windows(rows)
        self.assertEqual((window["first"], window["last"]), (1, 2))
        rows[first]["wheels_off"] = 7
        card.score(log)
        self.assertAlmostEqual(log["measured"]["roll_ft"], 1710.)
        rows[first+1]["ft"] = rows[first]["ft"]
        with self.assertRaisesRegex(ValueError, "departure bracket"):
            card.score(log)

    @staticmethod
    def stick(state, rotating, dt=.04, weight=3150, **change):
        usual = card.SPEEDS[weight] | change
        return card.pilot(state, rotating, usual["climb_pitch"], dt, usual["crossing"], usual["feed"], usual["lift"])["pitch"]

    def test_distance_at_book_liftoff_speed(self):
        rows = [dict(kias=60., ft=1000.), dict(kias=68., ft=1100.), dict(kias=70., ft=1150.)]
        self.assertAlmostEqual(card.distance_at_speed(rows, 69.), 1125.)
        self.assertIsNone(card.distance_at_speed(rows, 75.))

    def test_light_weight_pulls_harder(self):
        s = dict(time=5., pitch=-1., Q=0., stick_pitch=.6, bank=0., P=0., R=0., kias=65., error_deg=0., lateral_m=0.)
        heavy, light = (self.stick(s, 2., dt=.1, weight=w) for w in (3150, 2600))
        self.assertGreater(light, heavy)

    def test_pilot_ignores_contact_bounce_and_limits_pitch_rate(self):
        state = dict(time=0, wheels=2, kias=71., pitch=-1.7, bank=0., P=0., Q=1.3, R=0.,
                     error_deg=0., lateral_m=0., stick_pitch=0.)
        for i in range(170):
            sec = i*.03
            state.update(time=sec, pitch=-1.7 + 1.3*sec, kias=71 + 2*sec)
            stick = self.stick(state, 0., dt=.03)
            self.assertEqual(stick, self.stick(dict(state, wheels=0), 0., dt=.03))
            self.assertLessEqual(abs(stick - state["stick_pitch"]), .54*.03 + 1e-9)
            state["stick_pitch"] = stick
        state.update(pitch=5., kias=81, Q=0., stick_pitch=.33)
        self.assertLess(self.stick(state, 0., climb_pitch=5.), self.stick(state, 0., climb_pitch=7.))

    def test_nonstandard_rotation_is_diagnostic(self):
        log = dict(settling=[], runup=[], trace=[], version=110)
        args = SimpleNamespace(rotate_kias=72.8, climb_pitch=5.25)
        with patch.object(card.t, "load"), patch.object(card.time, "sleep"), redirect_stdout(io.StringIO()):
            card.run(Fixture(), args, log)
        self.assertTrue(log["pilot_variant"])
        self.assertTrue(72.8 <= log["rotation_kias"] < 73.4)
        self.assertTrue(all(not r["commands"]["pitch"] for r in log["trace"] if r["kias"] < 72.8))
        self.assertEqual(log["target"]["liftoff_kias"], 75)
        self.assertEqual(log["target"]["crossing_kias"], 81)
        self.assertEqual(log["status"], "diagnostic_only")

    def test_later_cue_preserves_inputs_outside_light_rotation(self):
        settings = card.pilot_settings
        self.assertEqual(settings(3150, "later", "whole"), settings(3150, "later"))
        self.assertEqual(settings(2600, "later", "whole"),
                         settings(2600, "later") | dict(rotate_kias=63., climb_pitch=8.5))
        with self.assertRaises(ValueError):
            settings(2600, "original", "whole")
        self.assertEqual(settings(3150, "later"), settings(3150, "revised"))
        self.assertEqual(settings(2600, "later"),
                         settings(2600, "revised") | dict(rotate_kias=63.25, climb_pitch=8.65))
        self.assertEqual(settings(2600, "original")["rotate_kias"], 61.)
        self.assertEqual(settings(2600, "revised")["rotate_kias"], 62.)
        with self.assertRaises(ValueError):
            settings(2600, "unknown")

    def test_revised_pilot_preserves_original_and_book_speeds(self):
        for weight, cue, target in ((3150, 71., (75, 81)), (2600, 62., (69, 75))):
            original = card.pilot_settings(weight, "original")
            revised = card.pilot_settings(weight, "revised")
            self.assertEqual(revised["rotate_kias"], cue)
            self.assertEqual(original["rotate_kias"], 71. if weight == 3150 else 61.)
            self.assertGreater(original["climb_pitch"], revised["climb_pitch"])
            ref = card.reference(0, 15, weight)
            self.assertEqual((ref["liftoff_kias"], ref["crossing_kias"]), target)
        for lift, status in ((None, "within_tolerance_pending_log_review"), (.12, "diagnostic_only")):
            log = dict(settling=[], runup=[], trace=[], version=131)
            api = Fixture()
            api.values[card.REFS["version"]] = 131
            with patch.object(card.t, "load"), patch.object(card.time, "sleep"), redirect_stdout(io.StringIO()):
                card.run(api, SimpleNamespace(pilot="revised", lift=lift), log)
            self.assertEqual(log["pilot_profile"], "revised")
            self.assertEqual(log["status"], status)

    def test_diagnostic_opt_in_and_restore(self):
        class Tuning(Fixture):
            def set_dataref(self, name, value):
                if name in (card.ROLL, card.FINE):
                    self.values[name] = value
                else:
                    super().set_dataref(name, value)

        for error in (False, True):
            api = Tuning()
            initial = {card.ROLL: .025, card.FINE: [10.36417, 13.4] + [0.]*14}
            api.values.update(initial)
            args = SimpleNamespace(fine_stop=7., rolling_co=.042, version=110)
            log = dict(settling=[], runup=[], trace=[], version=110)
            with patch.object(card.t, "load"), patch.object(card.time, "sleep"), redirect_stdout(io.StringIO()):
                if error:
                    api.values[card.REFS["bank"]] = 19
                    with self.assertRaisesRegex(RuntimeError, "Attitude"):
                        card.run(api, args, log)
                else:
                    card.run(api, args, log)
                    self.assertEqual(log["status"], "diagnostic_only")
                    self.assertEqual(log["settings_readback"], {card.ROLL: .042, card.FINE: 7.})
                    self.assertTrue(all(s["min_pitch_deg"] == 7 and s["rolling_co"] == .042
                                        for s in log["trace"]))
            self.assertEqual(log["settings_before"], initial)
            self.assertEqual(log["settings_after"], initial)
            self.assertEqual(api.get_batch(initial), initial)
            self.assertEqual(api.values[card.c.LOCK], 0)

    def test_override_conflict_and_error_restore(self):
        api = Fixture()
        api.values[card.c.LOCK] = 1
        before = api.values.copy()
        with self.assertRaisesRegex(RuntimeError, "Conflicting"):
            run_sample(api)
        self.assertEqual(api.values, before)
        api = Fixture()
        api.values[card.REFS["bank"]] = 20.
        before = api.get_batch([*card.c.YOKE.values(), *card.c.POWER, card.c.LOCK, card.t.PAUSED,
                                card.VALVE, card.BRAKE, card.REFS["pump"]])
        with self.assertRaisesRegex(RuntimeError, "Attitude"):
            run_sample(api)
        self.assertEqual(api.get_batch(before), before)

    def test_static_native_only_and_release(self):
        class Stationary(Fixture):
            def set_dataref(self, name, value):
                if name == sweep.NATIVE:
                    self.values[name] = value.copy()
                    self.values[sweep.CUSTOM] = value[0]
                    if drift and value[0] < 8:
                        self.values[card.REFS["groundspeed"]] = 1
                else:
                    super().set_dataref(name, value)

        for drift in (False, True):
            api = Stationary()
            for ref in sweep.REFS.values():
                api.values.setdefault(ref, 0)
            pitch = [10.36417] + list(range(15))
            api.values[sweep.NATIVE] = pitch.copy()
            api.values[sweep.CUSTOM] = pitch[0]
            log = dict(version=110, settling=[], runup=[], trace=[], results=[])
            args = SimpleNamespace(stops=[10.36417, 8., 7.])
            with patch.object(card.t, "load"), patch.object(card.time, "sleep"), redirect_stdout(io.StringIO()):
                if drift:
                    with self.assertRaisesRegex(RuntimeError, "moved"):
                        sweep.run(api, args, log)
                else:
                    sweep.run(api, args, log)
                    self.assertEqual(log["status"], "diagnostic_only")
                    self.assertEqual([r["stop_deg"] for r in log["results"]], args.stops)
            self.assertEqual(api.values[sweep.NATIVE], pitch)
            self.assertEqual(api.values[card.c.LOCK], 0)
            self.assertEqual(api.values[card.t.PAUSED], 1)


if __name__ == "__main__":
    unittest.main()
