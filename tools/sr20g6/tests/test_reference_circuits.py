"""Synthetic checks only. The public attachment stays outside the package."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_circuits as ref


class Recorder(unittest.TestCase):
    def test_drop_with_rising_pressure_is_distinct_from_high_rpm_settling(self):
        def trace():
            pressures = [15, 20, 24, 24, 25, 26, 27, 28, 28, 29, 29, 29, 29, 29, 29]
            speeds = [1400, 1750, 2320, 2450, 2510, 2550, 2480, 2370, 2330,
                      2380, 2510, 2660, 2690, 2400, 2670]
            return [dict(t=n/5., map_inhg=m, rpm=r, gs_kt=n)
                    for n, (m, r) in enumerate(zip(pressures, speeds, strict=True))]
        samples = trace()
        result = ref.roll_change(samples)
        self.assertEqual((result["dip"], result["fall_s"], result["gs_kt"]), (220, .6, 2))
        self.assertEqual((result["to_high_s"], result["rise_s"]), (1.8, 1.2))
        samples[7]["map_inhg"] = 21.
        with self.assertRaises(ValueError):
            ref.roll_change(samples)
        samples = trace()
        for i in range(5, 11):
            samples[i]["rpm"] = 2530+15*(i-5)
        self.assertEqual(ref.roll_change(samples)["dip"], 0)
        samples[7]["t"] += .12
        with self.assertRaises(ValueError):
            ref.roll_change(samples)

    def test_warmup_uses_elapsed_time_and_distinct_sensor_units(self):
        readings = dict.fromkeys(ref.CHANNELS, 1.)
        readings.update(gs_kt=0., oat_c=20., rpm=1600., cht1_f=106., oil_c=19., bat1_amps=3.)
        rows = [dict(readings, t=-1., rpm=0.)] + [dict(readings, t=i/5) for i in range(621)]
        window = ref.warmup(rows)["windows"][60]
        self.assertEqual((window["samples"], window["oil_c"], window["cht1_f"]), (31, 19, 106))
        with self.assertRaisesRegex(ValueError, "start"):
            ref.warmup(rows[1:])
        with self.assertRaisesRegex(ValueError, "60 seconds"):
            ref.warmup(rows[:300]+rows[305:])
        rows[451]["gs_kt"] = 3.
        with self.assertRaisesRegex(ValueError, "90 seconds"):
            ref.warmup(rows)

    def test_thermal_simulation_must_be_restored_stationary_and_running(self):
        sample = dict.fromkeys(ref.CHANNELS, 1.) | dict(active=1, running=1, coupled=1, paused=0, mixture=1.,
                      applied=1., generators=[1, 1], pump=0, starter=0, avionics=1, phase="warmup",
                      rpm=1590., oil_f=68., oil_psi=66., eis_oil_psi=98., pump_oil_psi=98.,
                      groundspeed=0., drift_m=.05)
        trace = [dict(sample, time=8., phase="cold", rpm=0.)] + [dict(sample, time=10+i*.3) for i in range(416)]
        card = dict(warmup=True, warm_restart=False, rich_crank=False, idle_ratio=None, version=138,
                    starter_seen=True, restore_errors=[], acf="file", status="diagnostic_only",
                    request={"data": {"aircraft": {"path": "file"}}}, trace=trace)
        self.assertAlmostEqual(ref.simulated_warmup(card)["windows"][120]["oil_c"], 20.)
        self.assertEqual(ref.simulated_warmup(card)["windows"][30]["oil_psi"], 98.)
        self.assertEqual(ref.simulated_warmup(card | dict(version=137))["windows"][30]["oil_psi"], 66.)
        with self.assertRaises(ValueError):
            ref.simulated_warmup(card | {"trace": [dict(r, eis_oil_psi=-1) for r in trace]})
        with self.assertRaises(ValueError):
            ref.simulated_warmup(card | dict(restore_errors=["battery"]))
        with self.assertRaisesRegex(ValueError, "shutdown"):
            ref.simulated_warmup(card | dict(warm_restart=True))
        stopped = dict(sample, phase="warm_stopped", time=6., running=0, parked=1, rpm=0., oil_f=180.)
        first = dict(sample, phase="warm_idle", time=2., oil_f=180.)
        hot = card | dict(warm_restart=True, trace=[first, stopped, *trace[1:]], warm_stopped=stopped)
        self.assertEqual(ref.simulated_warmup(hot)["threshold_s"], 10.)
        trace[110]["drift_m"] = 1.
        with self.assertRaises(ValueError):
            ref.simulated_warmup(card)

    def test_hot_hold_and_complete_mixture_return(self):
        sample = dict(phase="warmup", oil_c=79., rpm=1600., gs_kt=.5, mixture=1., oat_c=20., gph=4.)
        rows = [dict(sample, t=i/5) for i in range(601)]
        self.assertEqual(ref.hot_windows(rows, False)[0]["samples"], 41)
        rows[-50]["oil_c"] = 78.
        with self.assertRaisesRegex(ValueError, "temperature"):
            ref.hot_windows(rows, False)
        rows[-50]["oil_c"] = 79.
        for i, f in enumerate((1., .9, .8, .7, .6, 1.)):
            rows.extend(dict(sample, phase=f"thermal_{i}", t=120+20*i+n/5, mixture=f, gph=f*4)
                        for n in range(1, 101))
        hot = ref.hot_windows(rows, True)
        self.assertEqual([s["gph"] for s in hot], [4., 4., 3.6, 3.2, 2.8, 2.4, 4.])
        for bad in (rows[:-100], rows[:690]+rows[693:], rows[:-1]+[dict(rows[-1], mixture=.6)],
                    rows[:-1]+[dict(rows[-1], rpm=1760.)]):
            with self.assertRaises(ValueError):
                ref.hot_windows(bad, True)

    def test_one_warm_hold_each_before_departure_and_no_later_samples(self):
        leg = [dict(start_s=90., end_s=220.), dict(start_s=250., end_s=380.)]
        rows = [dict(t=i/5, gs_kt=1., oil_c=(68 if i < 50 else 80), rpm=1580., gph=4.)
                for i in range(2400)]
        rows[130].update(gs_kt=6.)
        out = ref.warm_holds(rows, leg)
        self.assertEqual([(x["start_s"], x["samples"]) for x in out], [(26.2, 319), (220.2, 149)])
        for row in rows:
            row["oil_c"] = 30.
        self.assertFalse(ref.warm_holds(rows, leg))

    def test_reject_wrong_attachment(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp)/"other.csv"
            file.write_text("sample\n")
            with self.assertRaises(ValueError):
                ref.decode(file)

    def test_completed_legs_only(self):
        speeds = [0]*100 + [80]*400 + [0]*100 + [80]*80 + [0]*100 + [80]*501
        rows = [dict(t=i/5, kias=v, gs_kt=v) for i, v in enumerate(speeds)]
        legs = list(ref.circuits(rows))
        self.assertEqual(len(legs), 1)
        self.assertEqual(legs[0][1:], (20, 99.8))
        self.assertFalse(list(ref.circuits(rows[100:])))

    def test_windows_do_not_infer_gear_or_g(self):
        rows = [dict(t=i/5, kias=60, gs_kt=58, rpm=2600, g=0, fpm=-500, bank=0,
                     map_inhg=15) for i in range(700)]
        result = ref.measures(rows, 0, 120)
        self.assertEqual(result["departure"]["rpm"], 2600)
        self.assertNotIn("g", result["rollout"])
        self.assertIsNone(result["pattern"])
        self.assertIsNone(result["final"])
        self.assertIsNone(result["climb"])

    def test_use_consistent_units_and_reject_gaps_or_acceleration(self):
        card = dict(status="within_tolerance_pending_log_review", restore_errors=[], pilot_profile="later",
                    version=138, acf="example", request={"data": {"aircraft": {"path": "example"}}},
                    weight_lb=3150, trace=[dict(time=i/20., kias=i/5, rpm=2701, map_inhg=29.,
                    groundspeed=30., fuel_kg_s=20*.45359237/600) for i in range(400)])
        dep = ref.simulated("takeoff", card)["departure"]
        self.assertAlmostEqual(dep["gph"], 20.)
        self.assertAlmostEqual(dep["gs_kt"], 58.315, places=3)
        for change in (dict(screen=4), dict(envelope=True), dict(restore_errors=["pitch"]),
                       dict(trace=card["trace"][::6]), dict(pilot_variant=True)):
            with self.assertRaises(ValueError):
                ref.simulated("takeoff", card | change)
