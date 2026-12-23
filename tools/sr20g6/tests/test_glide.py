"""Offline glide measurement, control and cleanup checks."""
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import glide as g


def trace():
    return [dict(time=i/10, elevation_m=1800-i/2, groundspeed=55.,
                 latitude=math.degrees(5.5*i/6371000), longitude=-140.,
                 kias=100., kcas=100., tas_mps=55.2, bank=0., beta=0., Q=0., g=1.,
                 fpm=-5/.00508, pa_ft=5900., wind_mps=0., fs=g.FS, kg=3150*g.t.KG,
                 rpm=2050., blade_deg=6.5, fuel_kg_s=.001, shaft_w=-15000.,
                 thrust_n=-420., pitch_in=.03) for i in range(101)]


def windmill_trace():
    return [dict(row, version=118, aircraft_match=1, running=0, active=1, coupled=0,
                 prop_override=0, throttle_override=0, ias_override=1, ias_active=1,
                 flaps=0., throttle=0., throttle_cmd=0., thro_use=0., mixture=0.,
                 mixture_engine=0., mixture_override=0, fuel_flow_override=0, starter=0,
                 fuel_kg_s=0., prop_rpm=2050., engine_rpm=2050., vertical_mps=-5.)
            for row in trace()]


class GlideTests(unittest.TestCase):
    def test_handbook_reference_depends_on_weight_and_flaps(self):
        weights, fs = g.LOADINGS[2600]
        self.assertEqual(sum(map(sum, weights.values())) + 2184, 2600)
        self.assertAlmostEqual(fs, 142.92, delta=.01)
        rows = [dict(r, kg=2600*g.t.KG, fs=fs, kias=92.) for r in windmill_trace()]
        self.assertIsNone(g.measure(rows, True))
        with patch.dict(g.TARGET, weight=2600, kias=92.):
            self.assertEqual(g.measure(rows, True)["reference_approx_ratio"], 9.)
            g.TARGET["kias"] = 92.3
            self.assertIsNone(g.measure(rows, True)["reference_approx_ratio"])
            g.TARGET.update(kias=92., flaps=.5)
            self.assertIsNone(g.measure([dict(r,flaps=.5) for r in rows], True)["reference_approx_ratio"])

    def test_energy_diagnostic_does_not_replace_geometric_ratio(self):
        rows = windmill_trace()
        for r in rows:
            r["tas_mps"] -= .02*r["time"]
        result = g.measure(rows, True)
        self.assertAlmostEqual(result["windmill_glide_ratio"], 11.)
        self.assertGreater(result["speed_loss_m"], 0.)
        self.assertAlmostEqual(result["energy_ratio"], 550 / (50 + (55.2**2 - 55**2)/(2*9.80665)))
        rows[-1]["tas_mps"] -= .11
        self.assertIsNone(g.measure(rows, True))

    def test_high_speed_entry_seeds_inputs_and_keeps_trim(self):
        self.assertEqual(g.entry_pitch(dict(kias=120, flaps=0)), 0.)
        self.assertEqual(g.entry_pitch(dict(kias=110, flaps=1.)), 0.)
        with patch.dict(g.TARGET, kias=125., flaps=0.):
            self.assertEqual(g.Pilot().pitch, -.1)
            self.assertEqual(g.SETTINGS[g.t.REFS["trim"]], .16)
            self.check_cleanup(False)

    def test_smooth_entry_and_instantaneous_path_damping(self):
        # First two seconds of the original 118b entry had VSI lag.
        # Ensure small first input and recovery before the gauge catches up.
        pilot = g.Pilot()
        entry = dict(kias=100.9, vertical_mps=-.43, groundspeed=57., fpm=-24.,
                     Q=1.19, g=1.029, bank=.35, P=1.)
        first = pilot.step(entry, .18)
        self.assertLess(abs(first["pitch"]), .05)
        self.assertAlmostEqual(pilot.target, math.degrees(math.atan2(-.43, 57.))-.36)
        plunge = dict(entry, kias=99.5, vertical_mps=-5.13, fpm=-281., Q=-7.37, g=.367)
        self.assertGreater(pilot.step(plunge, .08)["pitch"], .12)
        self.assertEqual(g.Pilot().step(entry, .12), g.Pilot().step(dict(entry, fpm=-1800.), .12))

    def test_ratio_from_range_and_height(self):
        result = g.measure(trace())
        self.assertAlmostEqual(result["horizontal_m"], 550.)
        self.assertAlmostEqual(result["displacement_m"], 550.)
        self.assertAlmostEqual(result["loss_m"], 50.)
        self.assertAlmostEqual(result["idle_glide_ratio"], 11.)
        self.assertAlmostEqual(result["sink_fpm"], 5/.00508)
        self.assertEqual(sum(map(sum, g.LOADS.values()))+2184, 3150)
        self.assertAlmostEqual(g.FS, 146.87239, places=5)

    def test_horizontal_projection(self):
        rows = [dict(s, local_vx=33., local_vy=-5., local_vz=44., vertical_mps=-5.,
                     groundspeed=math.hypot(55., 5.)) for s in trace()]
        self.assertAlmostEqual(g.measure(rows)["idle_glide_ratio"], 11.)

    def test_window_rejections(self):
        self.assertIsNone(g.measure(trace()[:-1]))
        self.assertIsNone(g.measure(trace()[:40]+trace()[50:]))
        for change in (dict(latitude=0.), dict(elevation_m=1800.), dict(fpm=-850.),
                       dict(kias=100.5), dict(tas_mps=54.), dict(bank=4.)):
            with self.subTest(change=change):
                rows = trace()
                rows[-1].update(change)
                self.assertIsNone(g.measure(rows))

    def test_ownership_idle_and_weather(self):
        s = dict(trace()[0], version=118, aircraft_match=1, running=1, active=1,
                 coupled=1, prop_override=1, throttle_override=1, ias_override=1,
                 ias_active=1, flaps=0., throttle=0., throttle_cmd=0., thro_use=0.)
        self.assertTrue(g.configured(s, 118))
        for key in ("throttle", "thro_use", "throttle_cmd", "wind_mps", "fs",
                    "ias_override", "prop_override", "flaps", "running"):
            self.assertFalse(g.configured(dict(s, **{key: .5}), 118), key)

    def test_windmill_requires_continuous_release_and_no_fuel(self):
        rows = windmill_trace()
        result = g.measure(rows, True)
        self.assertAlmostEqual(result["windmill_glide_ratio"], 11.)
        self.assertNotIn("idle_glide_ratio", result)
        self.assertEqual(result["vertical_mps"], -5.)
        self.assertAlmostEqual(result["horizontal_mps"], 55.)
        for key in ("running", "coupled", "prop_override", "throttle_override", "mixture",
                    "fuel_kg_s", "starter", "prop_rpm", "engine_rpm", "mixture_engine",
                    "fuel_flow_override", "mixture_override"):
            with self.subTest(key=key):
                bad = rows.copy()
                bad[50] = dict(rows[50], **{key: 1})
                self.assertIsNone(g.measure(bad, True))

    def test_cutoff_delay_and_relight(self):
        api = Mock()
        log = dict(version=118, windmill=True)
        off = windmill_trace()[0]
        on = dict(off, running=1, coupled=1, prop_override=1, throttle_override=1,
                  mixture=.8, mixture_engine=.8, fuel_kg_s=.001, time=3.)
        self.assertFalse(g.power_ready(api, log, on))
        api.set_dataref.assert_called_once_with(g.t.MIXTURE, 0.)
        self.assertFalse(g.power_ready(api, log, dict(on, time=5.)))
        self.assertFalse(g.power_ready(api, log, dict(off, time=6.)))
        self.assertTrue(g.power_ready(api, log, dict(off, time=7.)))
        with self.assertRaises(RuntimeError):
            g.power_ready(api, log, dict(on, time=8.))
        with self.assertRaises(RuntimeError):
            g.power_ready(api, dict(version=118, windmill=True, cutoff_s=3.), dict(on, time=16.))

    def test_diagnostic_friction_only_on_unpowered_clean_engine(self):
        off = dict(windmill_trace()[0], drag_ratio=1., time=6.)
        api = Mock()
        log = dict(version=118, windmill=True, cutoff_s=3., friction=.30)
        self.assertFalse(g.power_ready(api, log, off))
        api.set_dataref.assert_called_once_with(g.FRICTION, .30)
        self.assertEqual(log["friction_applied"], 1.)
        self.assertFalse(g.power_ready(api, log, dict(off, time=6.2, drag_ratio=.30)))
        self.assertTrue(g.power_ready(api, log, dict(off, time=7.3, drag_ratio=.30)))
        with self.assertRaisesRegex(RuntimeError, "friction readback"):
            g.power_ready(api, log, dict(off, time=7.4, drag_ratio=.91))

    def test_diagnostic_refuses_existing_override(self):
        api = Mock()
        log = dict(version=118, windmill=True, cutoff_s=3., friction=.30)
        with self.assertRaisesRegex(RuntimeError, "friction owner"):
            g.power_ready(api, log, dict(windmill_trace()[0], time=5., drag_ratio=.88))
        api.set_dataref.assert_not_called()

    def test_error_restores_pause_and_axes(self):
        self.check_cleanup(False)

    def test_no_live_relight_when_pause_fails(self):
        self.check_cleanup(True)

    def check_cleanup(self, lost_pause):
        api = Mock()
        api.get_raw.side_effect = lambda ref: [x*g.t.KG for x in g.LOADS[ref.split("m_")[-1]]]
        state = dict.fromkeys([*g.c.YOKE.values(), *g.c.FOREIGN, g.c.LOCK, *g.SETTINGS,
                               g.REFS["mixture_override"], g.REFS["fuel_flow_override"]], 0.)
        state.update({g.t.PAUSED: 1, g.t.MOD+"version": 118, g.t.THROTTLE: .54,
                      g.t.MIXTURE: 1., g.t.REFS["trim"]: .3})
        api.get_scalar.side_effect = lambda r: state.get(r, 0)
        api.set_dataref.side_effect = state.__setitem__
        api.get_batch.side_effect = lambda refs: {r: state[r] for r in refs}
        log = dict(windmill=True)

        def pause(api, on, timeout):
            if on and lost_pause:
                raise TimeoutError("pause lost")
            state[g.t.PAUSED] = on

        def interrupt(api, log):
            self.assertEqual(state[g.c.YOKE["pitch"]], g.Pilot().pitch)
            state[g.t.MIXTURE] = 0.
            log["cutoff_s"] = 3.
            raise RuntimeError("interruption")

        with (patch.object(g.t, "load"), patch.object(g.time, "sleep"),
              patch.object(g.t, "pause", side_effect=pause), patch.object(g, "fly", side_effect=interrupt)):
            with self.assertRaisesRegex(RuntimeError, "Check pause" if lost_pause else "interruption"):
                g.run(api, Mock(version=118), log)
        if lost_pause:
            self.assertEqual(state[g.t.MIXTURE], 0.)
            self.assertEqual(state[g.t.THROTTLE], 0.)
            self.assertEqual(state[g.c.LOCK], 0.)
            self.assertTrue(log["restore_errors"])
            return
        self.assertEqual(log["after"], {**log["before"], g.t.PAUSED: True})
        self.assertFalse(log["restore_errors"])


if __name__ == "__main__":
    unittest.main()
