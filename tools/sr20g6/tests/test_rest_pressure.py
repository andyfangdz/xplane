"""Synthetic acceptance tests, independent of simulator captures."""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rest_pressure as p


def fixture(qnh=p.STD, field="KCDW", cycle=False, panels=False, version=138):
    acf = f"Aircraft/SR20 G6 Field Trials/r{version}r/SR20_G6.acf"
    ft = p.sc.ground.RUNWAYS[field][-1]
    pa = p.sc.ground.pressure_altitude(qnh, ft)
    air = p.reference_pressure.pressure(pa)
    raw = air*28.92/29.92
    base = dict(active=1, version=version, state_ok=1, aircraft_match=1, gear=[1]*3, groundspeed=0.,
                applied=.99, drift_m=.01, battery=[1, 1], volts=[24]*3, paused=0, path_override=0,
                starter=0, running=0, coupled=0, rpm=-.02, parked=1, elev_m=ft*.3048, pressure_alt_ft=pa,
                ambient_pa=air*p.PA_PER_INHG, map_inhg=raw, gauge_map_inhg=raw, field_map_inhg=raw,
                eis_registered=1, eis_selected=1, eis_map_inhg=air, mp_fault=0, gea_fault=0)
    rows = []

    def segment(phase, **changes):
        for _ in range(21):
            rows.append(dict(base, phase=phase, time=len(rows)*.2, **changes))

    segment("rest")
    if panels:
        segment("fuel_prompt", fuel_stage=1, fuel_init=65., fuel_used=3., eis_compact_draws=10)
        if version >= 139:
            segment("fuel_undo", fuel_stage=1, fuel_init=65., fuel_used=3., eis_compact_draws=15)
        segment("fuel_cancel", fuel_stage=0, fuel_init=65., fuel_used=3., eis_compact_draws=20)
        for i, key in enumerate(p.PANELS):
            counter = "eis_full_draws" if i else "eis_compact_draws"
            rows.append(dict(base, phase=key+"_before", time=len(rows)*.2, **{counter: 1}))
            segment(key, fuel_stage=0, mode=3 if i else 0, mp_fault=6 if i == 2 else 0, **{counter: 2})
        segment("failed", mp_fault=6, eis_map_inhg=-1.)
        segment("repaired")
    if cycle:
        segment("crank", starter=1)
        segment("idle", running=1, parked=0, rpm=727., coupled=1, map_inhg=9.2, field_map_inhg=9.201,
                gauge_map_inhg=9.21, eis_map_inhg=9.2, throttle=0., mixture=1.)
        segment("stopped")
    weather = dict.fromkeys(p.WEATHER, 101325.)
    views = {k: dict(readback={p.capture.EIS: 0 if n == 0 else 3}) for n, k in enumerate(p.PANELS)}
    return dict(status="diagnostic_only", version=version, acf=acf, field=field, qnh=qnh, sample_refs=p.REFS | p.EDITOR,
                sources=p.sources(), request=p.request(acf, field, qnh), cycle=cycle, panels=panels,
                captures=views if panels else {}, panel_after=0, trace=rows, weather_before=weather,
                magnetos=dict(passes=True),
                weather_after=weather.copy(), starter_seen=True, idle=dict(stable=True), paused_after=True,
                restore_errors=[], restored=dict(base, battery=[0, 0]))


class Pressure(unittest.TestCase):
    def test_139_requires_fuel_undo_and_matched_trial(self):
        trace = fixture(panels=True, version=139)
        p.review(trace)
        for key, bad in (("fuel_stage", 0), ("fuel_init", 52.), ("fuel_used", 0.)):
            edited = copy.deepcopy(trace)
            row = next(r for r in reversed(edited["trace"]) if r["phase"] == "fuel_undo")
            row[key] = bad
            with self.assertRaises(ValueError):
                p.review(edited)
        for key, value in (("acf", fixture()["acf"]), ("version", 138)):
            with self.assertRaises(ValueError):
                p.review(dict(trace, **{key:value}))
        cleared = [r for r in trace["trace"] if r["phase"] != "fuel_undo"]
        with self.assertRaises(ValueError):
            p.review(dict(trace, trace=cleared))

    def test_elevated_pressure_input_and_reset(self):
        def setting(target, sea, measured):
            return p.region_setting(target, dict(zip(p.WEATHER, (sea, measured))))

        self.assertAlmostEqual(setting(983, 98300, 99001.46), 975.9854)
        self.assertAlmostEqual(setting(1040, 104000, 104572.79), 1034.2721)
        self.assertAlmostEqual(setting(983, 101343.79, 101324.945), 983.18845)
        self.assertEqual(setting(983, 100000, 104000), 971)
        with self.assertRaises(ValueError):
            setting(1040, float("nan"), 98000)

    def test_detects_an_extra_or_missing_return_on_shutdown(self):
        states = [("ready", 1), ("crank", 1), ("idle", 1), ("coast", 1), ("coast", 2), ("stopped", 2)]
        rows = [dict(phase=phase, map_rests=count, time=i, starter=phase == "crank",
                     eis_map_inhg=18., field_map_inhg=18.) for i, (phase, count) in enumerate(states)]
        p.verify_switches(rows)
        for index, value in ((1, 2), (2, 2), (4, 3), (5, 1), (5, 3)):
            with self.subTest(index=index, value=value), self.assertRaises(ValueError):
                bad = copy.deepcopy(rows)
                bad[index]["map_rests"] = value
                p.verify_switches(bad)
        rows[1]["eis_map_inhg"] = 29.
        with self.assertRaises(ValueError):
            p.verify_switches(rows)

    def test_local_pressure_instead_of_sea_level_setting(self):
        for field in ("KCDW", "KSLC"):
            for qnh in (983., p.STD, 1040.):
                x = p.review(fixture(qnh, field))["rest"]
                self.assertLess(x["ambient_inhg"], qnh*100/p.PA_PER_INHG)
                self.assertAlmostEqual(x["max_error"], 0.)
                self.assertLess(x["map_inhg"], x["ambient_inhg"]-.75)

    def test_stopped_running_stopped(self):
        data = fixture(cycle=True)
        phases = p.review(data)
        self.assertEqual(list(phases), ["rest", "idle", "stopped"])
        self.assertEqual(phases["idle"]["eis_map_inhg"], 9.2)
        data["trace"][54]["eis_map_inhg"] += 1
        with self.assertRaises(ValueError):
            p.review(data)

    def test_dropped_source_and_recovery(self):
        data = fixture(panels=True)
        self.assertEqual(p.review(data)["failed"]["eis_map_inhg"], -1.)
        next(r for r in reversed(data["trace"]) if r["phase"] == "failed")["eis_map_inhg"] = 29.73
        with self.assertRaises(ValueError):
            p.review(data)

    def test_cancel_and_require_fresh_panel_draws(self):
        for phase, name, val in (("fuel_cancel", "fuel_init", 70.), ("fuel_cancel", "fuel_used", 0.),
                                 ("fuel_cancel", "fuel_stage", 1), ("fuel_cancel", "eis_compact_draws", 10),
                                 ("map_strip", "eis_compact_draws", 1), ("map_dial", "eis_full_draws", 1),
                                 ("map_failed", "mp_fault", 0), ("map_repaired", "fuel_stage", 1)):
            with self.subTest(phase=phase, key=name), self.assertRaises(ValueError):
                d = fixture(panels=True)
                next(r for r in reversed(d["trace"]) if r["phase"] == phase)[name] = val
                p.review(d)

    def test_only_one_bad_sample_fails(self):
        original = fixture()
        for key, value in dict(map_inhg=29.4, gauge_map_inhg=29.7, field_map_inhg=29.7, rpm=-1.2,
                               ambient_pa=float("nan"), pressure_alt_ft=0., eis_selected=0, gea_fault=6,
                               eis_map_inhg=28.7, starter=1, parked=0, drift_m=1, time=90.).items():
            data = copy.deepcopy(original)
            data["trace"][12][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                p.review(data)

    def test_no_reuse_or_incomplete_evidence(self):
        data = fixture(983.)
        for key, value in dict(restore_errors=["fault"], sources={}, sample_refs={}, paused_after=False,
                               acf="Aircraft/SR20 G6 Field Edition/SR20_G6.acf", qnh=1025.,
                               weather_after=dict.fromkeys(p.WEATHER, 98300.), trace=data["trace"][:5]).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                p.review(dict(data, **{key: value}))

    def test_return_original_weather_even_on_error(self):
        class Api:
            values = dict.fromkeys(p.WEATHER, 101325.)

            def get_scalar(self, ref):
                return 1

            def get_batch(self, refs):
                return {k: self.values[k] for k in refs}

            def set_dataref(self, ref, value):
                self.values[ref] = value

        args = p.argparse.Namespace(qnh=983., acf=fixture()["acf"])
        log = {}
        with patch.object(p.sc, "verify_aircraft"), patch.object(p.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "interrupt"):
                with p.weather(Api(), args, log):
                    self.assertEqual(Api.values[p.WEATHER[0]], 98300.)
                    raise RuntimeError("interrupt")
        self.assertEqual(log["weather_before"], log["weather_after"])


if __name__ == "__main__":
    unittest.main()
