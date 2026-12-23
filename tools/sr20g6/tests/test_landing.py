"""Synthetic event, pilot and rejection checks. No simulator required."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import landing as l


def trace():
    data = []
    for i in range(-100, 200):
        along = 12*i if i < 100 else min(2053, 1200 + 10*(i-100))
        data.append(dict(time=i/10 + 20, along=along, agl=max(0, 50-along*l.SLOPE),
            gamma=-3, bank=0, cross=0, heading_error=0, kias=78, g=1, beta=0,
            valve=0, overall_brake=0, elevation_m=0,
            left=.5 if i > 105 else 0, right=.5 if i > 105 else 0, pitch=3, fpm=-110,
            throttle=.3 if i<10 else 0, gear=[int(i>=101), int(i>=100), int(i>=100)],
            skid=[0]*3, groundspeed=0 if along==2053 else 40, pa_ft=0, oat_c=15,
            height=50-along*l.SLOPE, P=0, Q=0, R=0))
    return data


class Landing(unittest.TestCase):
    def test_first_frame_weight_must_refresh(self):
        cached = dict(time=.003, kg=2600*l.t.KG, match=1, version=133, paused=0,
                      path_override=0, servos=0, lock=1, toes=1)
        for kg, valid in [(3150*l.t.KG, True), (2600*l.t.KG, False)]:
            log = dict(version=133, trace=[])
            frames = iter([cached, cached, dict(cached, time=.04, kg=kg)])

            def read(api, log, phase):
                row = next(frames)
                log[phase].append(row)
                return row

            with patch.object(l, "read", read), patch.object(l.time, "sleep"):
                if valid:
                    l.wait_for_load(None, log)
                else:
                    with self.assertRaisesRegex(RuntimeError, "mass mismatch"):
                        l.wait_for_load(None, log)
            self.assertEqual(len(log["startup"]), 3)
            self.assertEqual(log["trace"], [])

    def test_touchdown_force_channels(self):
        raw = dict.fromkeys(l.REFS.values(), 0.)
        raw.update({l.REFS["tire_vertical"]: [0., 3300., 3400.] + [0.] * 7,
                    l.REFS["aero_y_n"]: 7300., l.REFS["gear_y_n"]: 6700.})
        for key in ("gear", "skid", *l.WHEELS):
            raw[l.REFS[key]] = [0.] * 10
        log = dict(trace=[], runway_ft=0)
        sample = l.read(SimpleNamespace(get_batch=lambda refs: raw), log)
        self.assertEqual(sample["tire_vertical"], [0., 3300., 3400.])
        self.assertEqual((sample["aero_y_n"], sample["gear_y_n"]), (7300., 6700.))
        raw[l.REFS["tire_vertical"]][2] = float("nan")
        with self.assertRaisesRegex(ValueError, "Nonfinite telemetry"):
            l.read(SimpleNamespace(get_batch=lambda refs: raw), log)
        self.assertEqual(len(log["trace"]), 1)

    def test_progressive_is_time_based(self):
        inputs = []
        for gs in (12., 29.):
            pilot = l.Pilot(.26, progressive=True)
            s = trace()[200]
            commands = []
            for i in range(31):
                s.update(time=30.+i/10., gear=[int(i>=5),1,1], groundspeed=gs,
                         heading_error=1., cross=.2, kias=gs/l.t.MPS)
                left,right = pilot.step(s,.1)[-2:]
                commands.append((left+right)/2)
                if i <= 5:
                    self.assertEqual((left,right),(0.,0.))
            self.assertAlmostEqual(commands[15], .13)
            self.assertAlmostEqual(commands[25], .26)
            self.assertEqual(commands, sorted(commands))
            inputs.append(commands)
            s.update(time=33.1, skid=[0., .3, 0.])
            pilot.step(s,.1)
            self.assertAlmostEqual(pilot.brake,.08)
            s.update(time=33.2,gear=[0,1,1])
            self.assertEqual(pilot.step(s,.1)[-2:],(0.,0.))
        self.assertEqual(*inputs)

    @staticmethod
    def stop_trace(pedal=.13, decel=2., version=118):
        rows = []
        for i in range(165):
            t = i*.1
            gs = max(0.,30.-decel*t)
            rows.append(dict(time=t, groundspeed=gs, along=(900-gs**2)/(2*decel)*l.FT,
                             left=pedal, right=pedal, skid=[1.,0.,.02],
                             tire_brake=[0.,.1,.3], skid_mps=[9.,.2,.3], radius=[.1,.3,.3],
                             omega=[0.,.9*gs/.3,.9*gs/.3], command=[0]*4+[pedal]*2))
        return dict(touchdown=rows[0], trace=rows, brake_limit=pedal, version=version,
                    status="out_of_tolerance", comparison={"observed":{"roll_ft":rows[-1]["along"]}})

    def test_speed_windows(self):
        log = self.stop_trace()
        report = l.brake_report(log)
        band = report["bands_kt"]["50-10"]
        self.assertAlmostEqual(band["seconds"],40*l.t.MPS/2)
        self.assertAlmostEqual(band["decel_mps2"],2.)
        self.assertAlmostEqual(band["command_mean"],.13)
        self.assertAlmostEqual(band["pedal_mean"],.13)
        self.assertAlmostEqual(band["tire_brake_mean"],.2)
        self.assertAlmostEqual(band["skid_peak"],.02)
        self.assertAlmostEqual(band["skid_mps_mean"],.3)
        self.assertAlmostEqual(band["wheel_slip_mean"],.1)
        for row in log["trace"]:
            for key in l.WHEELS:
                del row[key]
        old = l.brake_report(log)
        self.assertIsNone(old["bands_kt"]["50-10"]["wheel_slip_mean"])
        self.assertAlmostEqual(old["bands_kt"]["50-10"]["decel_mps2"],2.)
        log["trace"] = log["trace"][:60]
        self.assertIsNone(l.brake_report(log)["bands_kt"]["50-10"])

    def test_offline_pairing(self):
        with TemporaryDirectory() as directory:
            def save(name, card):
                p = Path(directory)/name
                p.write_text(json.dumps(card), encoding="utf8")
                return p
            paths = [save("a", self.stop_trace()), save("b", self.stop_trace(.26,3.)),
                     save("c", self.stop_trace(version=117)),
                     save("d", dict(self.stop_trace(),technique="progressive")),
                     save("e", dict(self.stop_trace(),pilot_profile="revised")),
                     save("f", dict(self.stop_trace(),flaps_pct=50)),
                     save("g", dict(self.stop_trace(),roundout_ft=36.))]
            result = l.compare(paths)
            self.assertEqual(len(result["pairs"]),1)
            self.assertAlmostEqual(result["pairs"][0]["decel_delta_mps2"]["50-10"],1.)
            with self.assertRaises(ValueError):
                l.compare([save("bad",dict(self.stop_trace(), status="rejected"))])

    def test_brake_readback_uses_versioned_refs(self):
        self.assertEqual(l.telemetry(134), l.REFS)
        self.assertEqual(l.telemetry(135)["brake_factor"], l.t.MOD+"brake_factor")
        self.assertEqual(l.telemetry(135)["brake_main_n"], l.t.MOD+"brake_main_n")
        self.assertEqual(set(l.telemetry(138)) - set(l.telemetry(137)),
                         {"rpm", "map_inhg", "shaft_w", "blade_deg"})
        self.assertNotIn("brake_factor", l.REFS)

    def test_release_on_failure(self):
        values = dict.fromkeys([*l.REFS.values(), *l.c.FOREIGN, *l.POWER], 0.)
        values.update({l.t.PAUSED: 1, l.t.WT+"stations": [0.]*9, l.t.WT+"fuel": [0.]*9})
        values[l.REFS["min_pitch_deg"]] = [10.364, 5.]
        values[l.REFS["rolling_co"]] = .025
        def command(name, duration):
            if name.startswith("sim/operation/pause"):
                values[l.t.PAUSED] = int(name.endswith("on"))
            if name.startswith(l.PUMP):
                values[l.REFS["pump"]] = int(name.endswith("boost"))
        def write(ref, value):
            self.assertIn(ref, (l.c.LOCK, l.TOES, *l.c.YOKE.values(), *l.POWER,
                                l.VALVE, l.BRAKE, l.LEFT, l.RIGHT, l.t.WT+"stations", l.t.WT+"fuel",
                                l.REFS["min_pitch_deg"], l.REFS["rolling_co"]))
            values[ref] = value
        def scalar(k):
            v = values[k]
            return v[0] if isinstance(v, list) else v
        api = SimpleNamespace(get_scalar=scalar, get_raw=values.__getitem__,
                              get_batch=lambda keys: {k: values[k] for k in keys}, command=command,
                              require_datarefs=lambda keys: None, set_dataref=write)
        log = {}
        with (patch.object(l.t, "load"), patch.object(l.time, "sleep"),
              patch.object(l, "fly", side_effect=RuntimeError("fixture failure"))):
            with self.assertRaisesRegex(RuntimeError, "fixture failure"):
                l.run(api, SimpleNamespace(fine_stop=6.5, rolling_co=.06, version=l.VERSION), log)
        self.assertEqual(log["before"], log["after"])
        self.assertEqual(log["settings_before"], log["settings_after"])
        self.assertEqual(log["settings_readback"][l.REFS["min_pitch_deg"]], 6.5)
        self.assertEqual(values[l.t.PAUSED], 1)
        self.assertEqual(log["pump_before"], log["pump_after"])

    def test_target_and_request(self):
        self.assertEqual(l.targets(0, 15)["roll_ft"], 853)
        self.assertEqual(l.targets(500, 15-.00198*500)["total_ft"], (2636+2682)/2)
        with self.assertRaises(ValueError):
            l.targets(-1, 15)
        first = l.request(SimpleNamespace(runway_ft=171, offset=0))["data"]["lle_air_start"]
        a, b = l.RW.position(first["latitude"], first["longitude"])
        self.assertAlmostEqual(a, l.START)
        self.assertAlmostEqual(b, 0)

    def test_crossing(self):
        a = l.crossing(dict(time=1, agl=52, along=8), dict(time=2, agl=46, along=20), "agl", 50)
        self.assertAlmostEqual(a["along"], 12)

    def test_inclusive_runway_distances(self):
        for key in ("roll_ft", "total_ft"):
            for error in (-10.001, -10., -8., 8., 10., 10.001):
                with self.subTest(key=key, error=error):
                    log = dict(trace=trace(), brake_limit=.5)
                    reference = dict(roll_ft=853., total_ft=2053.)
                    reference[key] /= 1.+error/100.
                    with patch.object(l, "targets", return_value=reference), redirect_stdout(io.StringIO()):
                        l.score(log)
                    self.assertEqual(log["status"], "out_of_tolerance" if abs(error) > 10.
                                     else "within_tolerance_pending_log_review")

    def test_score_and_rejections(self):
        for edit in (None, {"kias": 85}, {"gamma": -1}, {"cross": 35}, {"left": .6}):
            log = dict(trace=trace(), brake_limit=.5)
            if edit:
                log["trace"][100].update(edit)
            with redirect_stdout(io.StringIO()):
                l.score(log)
            self.assertEqual(log["status"], "rejected" if edit else "out_of_tolerance")
            self.assertEqual(log["comparison"]["observed"], {"roll_ft": 853, "total_ft": 2053})

    def test_pilot(self):
        p = l.Pilot(.13)
        data = trace()
        for s in data:
            pitch, roll, yaw, throttle, left, right = p.step(s, .1)
            self.assertTrue(-1 <= pitch <= 1 and -1 <= roll <= 1 and -1 <= yaw <= 1)
            self.assertTrue(0 <= left <= 1 and 0 <= right <= 1 and 0 <= throttle <= 1)
            if not any(s["gear"]):
                self.assertEqual((left, right), (0, 0))
            else:
                self.assertEqual(throttle, 0)
        self.assertAlmostEqual(p.brake, .13)

    def test_brake_ramp_only_changes_full_flap_squeeze(self):
        self.assertEqual(l.pressure_rate(50, "gradual"), 1.5)
        self.assertEqual(l.pressure_rate(100, "standard"), 1.5)
        pilots = [l.Pilot(1., maximum=True, pressure_rate=l.pressure_rate(100, mode))
                  for mode in ("standard", "gradual")]
        data = trace()
        for row in data:
            a, b = [p.step(row.copy(), .1) for p in pilots]
            self.assertEqual(a[:4], b[:4])
            if pilots[0].nose is not None:
                break
            self.assertEqual(a, b)
        self.assertAlmostEqual(pilots[0].brake, .15)
        self.assertAlmostEqual(pilots[1].brake, .08)
        for p in pilots:
            p.brake = .6
            p.step(dict(row, skid=[0., 1., 0.]), .1)
            self.assertAlmostEqual(p.brake, .42)

    def test_roundout_variant_keeps_power_and_braking_schedule(self):
        self.assertEqual(l.roundout_height("original", 50), 50.)
        self.assertEqual(l.roundout_height("revised", 50), 36.)
        self.assertEqual(l.roundout_height("revised", 100), 50.)
        for flaps in (50, 100):
            self.assertEqual(l.roundout_height("later", flaps), l.roundout_height("revised", flaps))
        old = l.Pilot(1., maximum=True)
        test = l.Pilot(1., maximum=True, roundout_ft=42.)
        changed = False
        for r in trace():
            a, b = r.copy(), r.copy()
            x, y = old.step(a, .1), test.step(b, .1)
            self.assertEqual(x[1:], y[1:])
            if old.reduce is not None and "target_gamma" in a:
                changed |= b["target_gamma"] < a["target_gamma"]
        self.assertTrue(changed)
        log = dict(trace=trace(), brake_limit=.5, pilot_variant=True)
        with redirect_stdout(io.StringIO()):
            l.score(log)
        self.assertEqual(log["status"], "diagnostic_only")


if __name__ == "__main__":
    unittest.main()
