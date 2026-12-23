"""Checks of the electrical failure and elapsed-time acceptance rules."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import power_loss_card as p


class Supplies(unittest.TestCase):
    def test_command_order(self):
        for first in (1, 2):
            commands = []
            p.generator_comparison(lambda name, t, sent=(): commands.extend(sent), first)
            self.assertEqual(commands, [p.GEN+str(i)+edge for i in (first, 3-first)
                                        for edge in ("_off", "_on")])

    def trace(self):
        rows = []

        def hold(label, seconds, sent=()):
            off = label[-1] if label.startswith("off") else ""
            v1, v2 = (25.4 if off == "1" else 27.7), (27. if off == "2" else 28.7)
            for i in range(int(seconds*5)+1):
                rows.append(dict(phase=label, time=len(rows)*.2, m1_volts=v1, m2_volts=v2,
                                 ess_volts=max(v1, v2)-.7, kias=115., rpm=2500.,
                                 rate=1, ground_rate=1, electrics_ready=1, electrics_interruptions=0,
                                 pfd_powered=1, mfd_powered=1, breakers_open=0, fuses_open=0,
                                 alt1_online=int(off != "1"), alt2_online=int(off != "2"),
                                 alt1_alert=2*int(off == "1" and i >= 100),
                                 alt2_alert=2*int(off == "2" and i >= 100),
                                 alt1_amps=0. if off == "1" else 5., alt2_amps=0. if off == "2" else 16.,
                                 bat1_amps=-3. if off == "1" else .5))
        p.generator_comparison(hold, 2)
        return rows

    def test_alternator_voltage_direction_and_timing(self):
        rows = self.trace()
        result = p.supply_report(rows)
        self.assertAlmostEqual(result["off1"]["caution_s"], 20.)
        self.assertAlmostEqual(result["off2"]["m2_volts"], 27.)
        for label, key, value in (("off1", "bat1_amps", 1.), ("off2", "m2_volts", 28.),
                                  ("normal", "electrics_interruptions", 1), ("off1", "alt2_online", 0),
                                  ("back2", "pfd_powered", 0), ("normal", "rate", 2),
                                  ("off2", "alt2_alert", 2)):
            changed = self.trace()
            row = [s for s in changed if s["phase"] == label][30]
            row[key] = value
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                p.supply_report(changed)
        with self.assertRaises(RuntimeError):
            p.supply_report(rows[:90]+rows[98:])


def reserve_trace():
    rows = []
    for i in range(1837):
        on = i < 1828
        rows.append(dict(time=20.+i, clock=200.+i, rate=1, ground_rate=1, running=[0], paused=0, speed=0.,
                         electrics_interruptions=0, source_mask=16 if on else 0, pfd_powered=int(on),
                         mfd_powered=0, bat2_amps=-3.1 if on else 0., fail_bus3=0 if on else 6, fail_pfd=0,
                         bus_v=[0., 0., 24. if on else 0.], ess_volts=23.6 if on else 0.,
                         bat2_volts=23.6 if on else 22.8,
                         bat2_relay=int(on), backup=2 if on else 3, eis_pfd_draws=min(i, 1828)*20,
                         bat2_minutes=(1828-i)/60. if on else -1., bat2_charge_pct=max(0., 100.-i/18.28)))
    return rows


class AlternatorCaution(unittest.TestCase):
    @staticmethod
    def trace():
        return [dict(time=i/5, cart=i < 111, external_relay=int(i < 111),
                     running=[1], rpm=730, speed=0., generator=[0, 1], paused=0, rate=1, ground_rate=1,
                     electrics_interruptions=0, active=1, electrics_ready=1, alt1_online=0, alt1_amps=0.,
                     m1_volts=27. if i < 111 else 26.99, alt1_alert=2 if i >= 211 else 0)
                for i in range(222)]

    def test_hold_and_delay(self):
        rows = self.trace()
        result = p.voltage_window(rows)
        self.assertEqual(result["errors"], [])
        self.assertAlmostEqual(result["earliest_s"], 19.8)
        self.assertAlmostEqual(result["latest_s"], 20.2)
        for onset in (0, 50, 111, 209, 213, 222):
            for i, s in enumerate(rows):
                s["alt1_alert"] = 2 if i >= onset else 0
            self.assertTrue(p.voltage_window(rows)["errors"], onset)

    def test_invalid_setup_is_distinct_from_a_late_caution(self):
        for k, v in (("running", [0]), ("rpm", 250), ("alt1_amps", .5), ("generator", [1, 1]),
                     ("rate", 2), ("time", 10), ("external_relay", 0), ("m1_volts", 26.99)):
            rows = self.trace()
            rows[32][k] = v
            with self.subTest(key=k), self.assertRaises(ValueError):
                p.voltage_window(rows)
        with self.assertRaises(ValueError):
            p.voltage_window(self.trace()[:-10])


class Reserve(unittest.TestCase):
    def test_clock_and_power(self):
        rows = reserve_trace()
        self.assertEqual(p.judge_reserve(rows), [])
        self.assertTrue(p.judge_reserve(rows[:1800]))
        self.assertTrue(p.judge_reserve(rows[:-6]))
        self.assertTrue(p.judge_reserve(rows[:700]+rows[706:]))
        for key, value in (("source_mask", 24), ("backup", 1), ("fail_pfd", 6), ("mfd_powered", 1),
                           ("bat2_relay", 0), ("bat2_amps", 0.), ("bus_v", [0, 0, 0]), ("rate", 2),
                           ("ground_rate", 2), ("speed", 1.), ("paused", 1), ("running", [1]),
                           ("electrics_interruptions", 1), ("eis_pfd_draws", 0), ("pfd_powered", 0),
                           ("bat2_charge_pct", 99.9), ("time", 0.), ("clock", 1.), ("ess_volts", 11.1),
                           ("ess_volts", float("nan"))):
            original = rows[396][key]
            rows[396][key] = value
            self.assertTrue(p.judge_reserve(rows), key)
            rows[396][key] = original
        rows[-1]["pfd_powered"] = 1
        self.assertTrue(p.judge_reserve(rows))

    def test_wrong_duration_or_estimate(self):
        rows = reserve_trace()
        for r in rows:
            r["clock"] *= .99
        self.assertTrue(p.judge_reserve(rows))
        rows = reserve_trace()
        rows[-1]["bat2_volts"] = 10.
        self.assertTrue(p.judge_reserve(rows))
        for scale in (.85, 1.2):
            rows = reserve_trace()
            for r in rows:
                r["time"] *= scale
            self.assertTrue(p.judge_reserve(rows))
        rows = reserve_trace()
        rows[0]["bat2_minutes"] = 78.
        self.assertTrue(p.judge_reserve(rows))

    def test_popup_restored_on_failure(self):
        calls = []
        c = SimpleNamespace(args=SimpleNamespace(shots=Path("captures")), send=calls.append)
        with patch.object(p, "discharge", side_effect=RuntimeError("deliberate failure")):
            with self.assertRaises(RuntimeError):
                p.reserve(c)
        self.assertEqual(calls, ["sim/GPS/g1000n1_popup"]*2)

    def test_airborne_repair_and_backfeed(self):
        normal = dict(alt1_online=1, alt2_online=1, breakers_open=0, pfd_powered=1, mfd_powered=1, fuses_open=0)
        isolated = dict(backup=2, source_mask=16, m2_volts=0., pfd_powered=1, mfd_powered=0, ess_volts=24.,
                        bat2_amps=-3., eis_pfd_draws=11)
        s = dict(normal=normal, overvoltage=dict(cb_alt1_open=2, alt1_online=0, m2_volts=28.5),
                 early=dict(alt1_alert=0, m1_volts=24.), caution=dict(alt1_alert=2, cb_alt1_open=2, alt2_online=1),
                 repaired=dict(normal, alt1_alert=0), both_off=dict(backup=1, bat1_amps=-10.), isolated=isolated,
                 essential=dict(isolated, eis_pfd_draws=20), isolated_again=isolated,
                 diode=dict(m2_volts=23., m1_volts=0., fault_diode=1, bat2_amps=-8.),
                 power_back=dict(backup=1, m1_volts=24.), restored=dict(normal, avionics=1, backup=0))
        self.assertEqual(p.air_checks(s), [])
        s["essential"].update(eis_pfd_draws=11)
        s["diode"].update(bat2_amps=-3.)
        s["restored"].update(alt2_online=0)
        self.assertEqual(len(p.air_checks(s)), 3)
        del s["isolated"]
        self.assertIn("Incomplete airborne sequence", p.air_checks(s))


if __name__ == "__main__":
    unittest.main()
