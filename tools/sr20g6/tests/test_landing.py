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
                     save("d", dict(self.stop_trace(),technique="progressive"))]
            result = l.compare(paths)
            self.assertEqual(len(result["pairs"]),1)
            self.assertAlmostEqual(result["pairs"][0]["decel_delta_mps2"]["50-10"],1.)
            with self.assertRaises(ValueError):
                l.compare([save("bad",dict(self.stop_trace(), status="rejected"))])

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
                l.run(api, SimpleNamespace(fine_stop=6.5, rolling_co=.06), log)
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


if __name__ == "__main__":
    unittest.main()
