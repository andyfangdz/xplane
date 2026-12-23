"""Deterministic straight flight, power change and failure cases."""
from argparse import Namespace
from itertools import product
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import warm_reversal as wr
from test_attitude_card import fake


def synthetic(case=(2600, "fwd"), path=3, ramp=3):
    card = fake(*case, warm=True)
    card["args"].update(path=path, ramp=ramp)
    card.update(segment_sha256="segment",
                request=wr.t.request(Namespace(**card["args"]), dict(ktas=94.)))
    origin = card["trace"][-1]
    data = card["trace"] = [r for r in card["trace"] if r["phase"] in ("clean", "half", "full")]
    start, tas = data[-1]["time"]+.1, 81*wr.t.MPS
    z, vy = 590., -math.sin(math.radians(path))*tas
    for i in range(int(wr.ENTRY[path])*10+1):
        sec = start+i/10
        z += vy/10
        data.append(dict(origin, phase="final", throttle=.3, time=sec, running_s=sec+1, wall_s=sec+10,
                         alt_ft=z/.3048, pa_ft=z/.3048, elevation_m=z, kias=81., tas_mps=tas, flaps=1.,
                         fpm=vy/.00508, local_x=sec*41., local_y=z, local_vx=41., local_vy=vy,
                         map_inhg=12., governor_rpm=2500., rpm=2100.))
    entry = data[-1]
    pilot = wr.Transition(entry, ramp)
    for i in range(1, 301):
        dt = i/10
        sec = entry["time"]+dt
        vy = -1. if dt <= 2 else 3.
        z += vy/10
        row = dict(entry, phase="climb", time=sec, running_s=sec+1, wall_s=sec+10,
                   local_x=sec*41., local_y=z, local_vy=vy, fpm=vy/.00508, alt_ft=z/.3048,
                   pa_ft=z/.3048, elevation_m=z, governor_rpm=2700., rpm=2700., map_inhg=29.,
                   throttle=.3+.7*min(1., (i-1)/(10*ramp)), flaps=1. if dt <= ramp+.3 else .5 if dt < 10 else 0.)
        row["command"] = pilot.update(row)
        data.append(row)
    if path == wr.METER_PATH:
        card["sample_refs"] = wr.REFS | wr.FLOW
        for i, row in enumerate(data):
            low = row["phase"] == "final"
            row.update(map_inhg=10.5 if low else 29., meter_mp=10.5 if low else 29.,
                       power_trim=1., power_loss=0., bsfc_ratio=2.48 if low else 1.7,
                       tank_kg=60.-(i//10)*.003, fuel_kg_s=.003, gauge_kg_s=.003, mixture_strength=1.26)
    return card


class PowerChange(unittest.TestCase):
    def test_meter_exit_is_separate_and_keeps_a_late_exit(self):
        cards = [synthetic(c, wr.METER_PATH, r) for c, r in product(wr.CASES, wr.RAMPS)]
        data = wr.review(cards, metering=True)
        self.assertFalse(data["missing"])
        for row in data["runs"]:
            self.assertEqual(row["meter"]["over_limit"], 0)
            self.assertAlmostEqual(row["meter"]["crossing_s"], .1)
            self.assertAlmostEqual(row["meter"]["aligned"]["tank_error_pct"], 0.)
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            wr.review(cards)
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            wr.review([synthetic()], metering=True)
        _, climb = wr.segments(cards[0])
        climb[0]["bsfc_ratio"] = 2.2
        self.assertEqual(wr.score(cards[0])["meter"]["over_limit"], 1)
        climb[0]["meter_mp"] = 10.3
        with self.assertRaisesRegex(ValueError, "pressure"):
            wr.score(cards[0])

    def test_balanced_matrix_and_flight_timing(self):
        result = wr.review(synthetic(*q) for q in product(wr.CASES, wr.HOLDS, wr.RAMPS))
        self.assertEqual(result["missing"], [])
        self.assertEqual(len(result["runs"]), 12)
        for d in result["runs"]:
            self.assertAlmostEqual(d["half_s"], d["ramp"]+.1)
            self.assertGreater(d["clean_s"], d["half_s"])
            self.assertAlmostEqual(d["retracted_s"], 10.)
            self.assertTrue(d["clock"]["verified"])

    def test_inconsistent_pilot_or_uncommanded_changes(self):
        data = synthetic()
        final, climb = wr.segments(data)
        for row, key, change in ((climb[1]["command"], "lever", 1.), (climb[45], "throttle", .95),
                                 (climb[65]["command"], "flap_change", .5), (climb[-1], "flaps", .5),
                                 (climb[10], "flaps", .9), (final[-2], "kias", 83.),
                                 (final[-500], "prop_override", 0), (final[-3], "pa_ft", 190.),
                                 (climb[0], "conflict", 1), (climb[40], "bank", 15.),
                                 (climb[70], "rpm", math.nan), (climb[-50], "local_x", 0.)):
            original = row[key]
            row[key] = change
            with self.subTest(key=key), self.assertRaises(ValueError):
                wr.score(data)
            row[key] = original
        wr.score(data)

    def test_input_and_identity(self):
        a, b = synthetic(), synthetic(path=4)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            wr.review([a, a])
        b["pilot_sha256"] = "other"
        with self.assertRaisesRegex(ValueError, "mixed"):
            wr.review([a, b])
        a["args"]["ramp"] = 1
        with self.assertRaises(ValueError):
            wr.score(a)
        b["args"]["alt"] = 1500
        with self.assertRaises(ValueError):
            wr.score(b)

    def test_early_pitch_does_not_resume(self):
        card = synthetic()
        _, rows = wr.segments(card)
        self.assertTrue(rows[0]["command"]["arrest"])
        self.assertFalse(rows[20]["command"]["arrest"])
        rows[31]["fpm"] = -100.
        wr.score(card)
        rows[31]["command"]["arrest"] = True
        with self.assertRaises(ValueError):
            wr.score(card)


if __name__ == "__main__":
    unittest.main()
