"""Prompt turn evidence has no added power and no delayed neutral hold."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import turn_recovery as turn
from test_stall_gate import envelope_flight


def simulation(power=0.):
    record = envelope_flight((3150, "aft", power, 0, -30, 0))
    record["trace"] = [r for r in record["trace"] if r["phase"] != "hold"]
    for row in record["trace"]:
        row.update(beta=.1, pitch=5.)
        if row["phase"] == "approach" and row is not record["break"]:
            row.update(stalled=0., g=1.15)
        if row["phase"] == "recovery":
            row.update(throttle=power, time=round(row["time"]-1.5, 2), elevator=.1, fpm=-850.)
            record.setdefault("released", row)
    return record


class Prompt(unittest.TestCase):
    def test_compare_roll_authority_with_same_break(self):
        entry = [dict(time=0., bank=30., P=0.)]
        first = dict(time=.1, bank=23., pitch=0., P=0., Q=0., R=0., beta=0., aileron=0., stalled=.12)
        last = dict(first, time=.2, aileron=1.)
        args = dict(bank=30., full_aileron=True)
        s = turn.audit_aileron(entry, [first, last], args)
        self.assertAlmostEqual(s["saturated_s"], .1)
        self.assertAlmostEqual(s["separated_s"], .1)
        self.assertEqual(s["first_limit_s"], 0.)
        self.assertAlmostEqual(s["first_excess_s"], .1)
        self.assertEqual(s["track_to_separation"], 7.)
        args["full_aileron"] = False
        with self.assertRaises(ValueError):
            turn.audit_aileron(entry, [first, last], args)
        last["aileron"] = .8
        self.assertEqual(turn.audit_aileron(entry, [first, last], args)["peak_aileron"], .8)

    def test_compare_full_aileron_only_after_pedal_freeze(self):
        entry = [dict(time=0., bank=30., P=0.)]
        make = dict(bank=23., pitch=0., P=0., Q=0., R=0., beta=0., aileron=0., stalled=.12)
        ramp = [dict(make, time=.1), dict(make, time=.2, aileron=.8)]
        rows = [dict(make, time=.3, aileron=.8), dict(make, time=.4, aileron=1.)]
        args = dict(bank=30., full_aileron=True, pedal=1)
        score = turn.audit_aileron(entry, rows, args, ramp)
        self.assertAlmostEqual(score["saturated_s"], .1)
        ramp[-1]["aileron"] = 1.
        with self.assertRaisesRegex(ValueError, "pedal acquisition"):
            turn.audit_aileron(entry, rows, args, ramp)

    def test_fixed_pedal_is_a_separate_pilot(self):
        self.assertEqual(len(set(turn.cases(True))), 24)
        for direction in (-1, 0, 1):
            card = simulation()
            card["args"]["pedal"] = direction
            entry = card["entries"][0]
            first = card["trace"][1]
            size = 7 if direction else 1
            entry.update(time=first["time"]-.1*(size+1), slip_deg=0., slip_ratio=0.)
            held = direction*(size-1)*.015
            ramp = [dict(first, phase="pedal", time=entry["time"]+.1*(i+1), rudder=.015*direction*i,
                         slip_deg=.5*i, slip_ratio=i/10) for i in range(size)]
            for row in card["trace"][1:]:
                row.update(slip_deg=3., slip_ratio=.6)
                if row["phase"] == "approach":
                    row["rudder"] = held
            card["trace"][1:1] = ramp
            self.assertAlmostEqual(turn.score(card)["rudder"], held)
            card["args"]["small_offset"] = True
            self.assertEqual(turn.score(card)["pedal_limit"], .15)
            with self.assertRaises(ValueError):
                turn.evaluate([("incorrect", card)])
            first["rudder"] = -.35
            with self.assertRaises(ValueError):
                turn.score(card)
            if direction:
                first["rudder"] = held
                ramp[2]["slip_deg"] = 3.
                with self.assertRaises(ValueError):
                    turn.score(card)

    def test_fixed_pedal_must_stop_at_first_threshold(self):
        state = dict(slip_deg=.75, rudder=-.15)
        self.assertTrue(turn.pedal_reached(state, -1, .15))
        self.assertFalse(turn.pedal_reached(state, -1, .5))
        self.assertFalse(turn.pedal_reached(state, 1, .15))
        self.assertTrue(turn.pedal_reached(dict(state, slip_deg=-3.), -1, .5))
        card = simulation()
        card["args"]["small_offset"] = True
        with self.assertRaisesRegex(ValueError, "fixed-pedal"):
            turn.score(card)

    def test_constant_power_recovery_even_in_descent(self):
        self.assertEqual(len(set(turn.cases())), 28)
        for power in (0., .75, 1.):
            record = simulation(power)
            score = turn.score(record)
            self.assertEqual(score["failures"], [])
            self.assertEqual(score["end_fpm"], -850.)
            self.assertEqual(score["unload_s"], .1)

    def test_turn_screen_retains_outliers(self):
        record = simulation()
        record["released"]["bank"] = -61.
        self.assertEqual(turn.score(record)["failures"], ["roll"])
        record["released"]["bank"] = 35.
        self.assertEqual(turn.score(record)["failures"], ["roll"])
        record["trace"][-3]["stalled"] = .5
        with self.assertRaises(ValueError):
            turn.score(record)

    def test_require_immediate_release_power_and_ownership(self):
        for change in (dict(throttle=1.), dict(elevator=.6), dict(time=.45),
                       dict(lock=0), dict(aileron=.2)):
            record = simulation()
            record["released"].update(change)
            with self.assertRaises(ValueError):
                turn.score(record)

    def test_review_retains_missing_and_rejects_renamed_evidence(self):
        record = simulation() | dict(pilot_sha256="m")
        result = turn.evaluate([("first", record)])
        self.assertEqual(len(result["missing"]), 27)
        self.assertFalse(result["passed"])
        with self.assertRaisesRegex(ValueError, "repeated turn"):
            turn.evaluate([("first", record), ("copy", record)])
