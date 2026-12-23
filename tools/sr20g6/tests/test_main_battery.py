"""Rundown acceptance independent of any particular real battery duration."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main_battery as b


def sample():
    return dict(time=0., clock=12., version=139, aircraft_match=1, active=1, enabled=1, electrics_ready=1,
                path_override=0, replay=0, paused=0, running=[0], rpm=0., speed=0., park=1., rate=1, ground_rate=1,
                battery=[1, 0], generator=[0, 0], electrics_interruptions=0, ground_power=0, breakers_open=0,
                fuses_open=0, bat2_relay=0, bat1_relay=1, bat1_available=1, bat1_amps=-22., bat1_charge_pct=99.,
                bat1_minutes=25., source_mask=8, backup=1, pfd_powered=1, mfd_powered=1, bus_v=[23.]*3,
                m1_volts=23., m2_volts=22.3, ess_volts=22.3, fan=3, nav=1, strobe=1, landing_sw=1, avionics=1)


def rows():
    on = sample()
    trace = [dict(on, time=i, clock=12+i, bat1_charge_pct=99.-22.*2.**.25*i/396.) for i in range(1450)]
    for i in range(1450, 1459):
        trace.append(dict(on, time=i, clock=12+i, bat1_charge_pct=3.15, bat1_relay=0, bat1_available=0,
                          bat1_amps=0., bat1_minutes=-1., pfd_powered=0, mfd_powered=0, bus_v=[0.]*3, source_mask=0,
                          backup=3, m1_volts=0., m2_volts=0., ess_volts=0., fail_bus1=6, fail_bus2=6, fail_bus3=6))
    return trace


class Main(unittest.TestCase):
    def test_signed_panel_load_measurement(self):
        sample = rows()[0]
        readings = {}
        for i, (key, chosen) in enumerate(b.step_settings()):
            load = 5.+3.*chosen["avionics"]+6.*chosen["landing_sw"]+2.*chosen["fan"]
            readings[key] = dict(sample, **chosen, bat1_amps=-load, bat1_charge_pct=99.-i*.03,
                                 m1_volts=25.7-.038*load, m2_volts=25.-.042*load, time=23.+7.*i,
                                 ground_power=0, breakers_open=0, fuses_open=0)
        result = b.voltage_steps(readings)
        self.assertEqual(result["lights"]["amps"], -6.)
        self.assertEqual(result["unlit"]["amps"], 6.)
        self.assertAlmostEqual(result["blower"]["m2_mv_per_a"], 42.)
        for k, value in (("source_mask", 16), ("bat1_amps", -3.), ("m2_volts", 25.9),
                         ("landing_sw", 0), ("bat1_charge_pct", 100.), ("speed", 3.)):
            with self.assertRaises(RuntimeError):
                b.voltage_steps(dict(readings, lights=dict(readings["lights"], **{k: value})))

    def test_end_of_feed_between_samples(self):
        trace = rows()
        result = b.measured(trace)
        self.assertEqual(result["dropout_s"], [1449, 1450])
        self.assertLess(result["max_error_pct"], .0001)
        self.assertEqual(result["estimate_s"], 1500.)

    def test_requires_load_stable_drain_and_native_disconnection(self):
        trace = rows()
        for i, key, value in ((0, "bat1_charge_pct", 87.), (10, "fan", 1), (20, "pfd_powered", 0),
                              (12, "nav", 0), (30, "source_mask", 24), (333, "speed", .8),
                              (55, "clock", 22), (53, "time", 0), (34, "replay", 1), (870, "ground_rate", 2),
                              (93, "bat1_charge_pct", 99.4), (-2, "bat1_relay", 1), (-1, "fail_bus1", 0),
                              (-1, "bus_v", [25., 24., 24.]), (-1, "backup", 2)):
            change = trace.copy()
            change[i] = dict(trace[i], **{key: value})
            with self.assertRaises(RuntimeError, msg=key):
                b.measured(change)
        with self.assertRaisesRegex(RuntimeError, "Ampere-hours"):
            b.measured([dict(r, bat1_amps=-18.) for r in trace])

    def test_restoration_requires_isolated_backup_and_positive_charge(self):
        cart = dict(ground_power=1, external_relay=1, source_mask=4, external_amps=44.,
                    bat1_amps=25., pfd_powered=1, mfd_powered=1, m1_volts=27.5, bat1_charge_pct=3.)
        samples = dict(backup=dict(source_mask=16, pfd_powered=1, mfd_powered=0, bat2_amps=-4.,
                                   ess_volts=24., m1_volts=0., m2_volts=0.),
                       isolated=dict(source_mask=0, ground_power=1, external_relay=0, external_amps=0.),
                       cart=cart, charging=dict(cart, bat1_charge_pct=3.5))
        b.restored(samples)
        for name, key, value in (("backup", "m2_volts", 26.), ("isolated", "external_relay", 1),
                                 ("cart", "external_amps", 8.), ("charging", "bat1_charge_pct", 2.)):
            with self.assertRaises(RuntimeError, msg=key):
                b.restored({**samples, name: {**samples[name], key: value}})
