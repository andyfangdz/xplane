"""Exercise the approach power diagnostic and its rejection paths without hardware."""
from argparse import Namespace
from copy import deepcopy
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import approach_power as p
from test_attitude_card import fake


def runout(case=(2600, "fwd"), stop=6.5, reverse=False, lower=False, low_map=False):
    card = fake(*case, warm=True)
    card["args"].update(stop=stop, set=p.setting(stop), reverse=reverse)
    if lower:
        card["args"]["lower"] = True
    card.update(status="diagnostic_only", segment_sha256="seg",
                request=p.t.request(Namespace(**card["args"]), dict(ktas=94.)),
                settings_before={p.NATIVE: [6.5, 0.]}, settings={p.NATIVE: stop}, restored_stop=[6.5, 0.])
    origin = card["trace"][-1]
    rows = [row for row in card["trace"] if row["phase"] in ("clean", "half", "full")]
    tas = 80*p.t.MPS
    for name, pressure in [("final", 13.), *((p.label(v), v) for v in p.targets(reverse, low_map))]:
        for i in range(2260 if lower and name == "final" else 240):
            time = rows[0]["time"]+len(rows)*.05
            descent = tas*math.sin(math.radians(3.)) if lower else 2.
            y = 610.-(time-rows[0]["time"])*descent
            rows.append(dict(origin, phase=name, time=time, running_s=time+1, wall_s=time+10,
                             pa_ft=y/.3048, elevation_m=y, kias=78., kcas=78., tas_mps=tas, pitch=-4.,
                             fpm=-descent/.00508, local_x=time*40., local_y=y, local_vx=40., local_vy=-descent,
                             map_inhg=pressure, actual_blade=stop, native_deg=stop, blade_deg=stop,
                             fine_deg=stop, shaft_w=32000., thrust_n=560., governor_rpm=2500., rpm=2150.,
                             kg=case[0]*p.t.KG, cg_offset_m=p.offset_m(*case)))
    card["trace"] = rows
    return card


class ApproachPower(unittest.TestCase):
    @staticmethod
    def metered(case, fraction, low_map):
        card = runout(case=case, lower=not low_map, low_map=low_map)
        card["args"].update(low_map=low_map, mix_test=fraction)
        card["sample_refs"] = p.REFS | p.FUEL
        for r in card["trace"]:
            if r["phase"].startswith("map-"):
                r.update(mixture=fraction, fuel_kg_s=.003, gauge_kg_s=.003, tank_kg=42.-r["time"]*.003,
                         bsfc_ratio=2.45, power_trim=1., power_loss=0., mixture_strength=1.2)
        return card

    def test_low_pressure_balance_and_isolation(self):
        cards = [self.metered(case, fraction, True) for case in p.CASES for fraction in p.MIXTURES]
        data = p.review(cards, mixture=True, low_map=True)
        self.assertEqual(data["missing"], [])
        self.assertEqual(len(data["runs"]), 8)
        for run in data["runs"]:
            self.assertEqual([s["target"] for s in run["points"]], list(p.LOW_MAP))
            self.assertAlmostEqual(run["fuel_balance"]["tank_error_pct"], 0.)
            self.assertAlmostEqual(run["fuel_balance"]["gauge_error_pct"], 0.)
            self.assertTrue(all(s["indicated_gph"] == s["gph"] for s in run["points"]))
        with self.assertRaisesRegex(ValueError, "separate"):
            p.review(cards, mixture=True)
        with self.assertRaisesRegex(ValueError, "separate"):
            p.review([self.metered(p.CASES[1], .9, False)], mixture=True, low_map=True)
        with self.assertRaisesRegex(ValueError, "mixture"):
            p.review(cards, low_map=True)

    def test_low_pressure_rejects_unmetered_or_wrong_profile(self):
        card = self.metered(p.CASES[0], .8, True)
        for change in ({"lower": True}, {"mix_test": None}, {"low_map": 1}, {"low_map": False}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                p.score(card | {"args": card["args"] | change})
        with self.assertRaisesRegex(ValueError, "source"):
            p.score(card | {"sample_refs": p.REFS})
        for key, v in (("gauge_kg_s", math.nan), ("tank_kg", 53.), ("tank_kg", 0.),
                       ("bsfc_ratio", 3.01), ("power_loss", .02), ("fuel_kg_s", 0.)):
            row = card["trace"][-8]
            old, row[key] = row[key], v
            with self.subTest(key=key), self.assertRaises(ValueError):
                p.score(card)
            row[key] = old

    @staticmethod
    def mixed(case, fraction):
        card = runout(case=case, lower=True)
        card["args"]["mix_test"] = fraction
        for row in card["trace"]:
            if row["phase"].startswith("map-"):
                row["mixture"] = fraction
        return card

    def test_mixture_starts_after_descent_and_is_scored_separately(self):
        cards = [self.mixed(case, fraction) for case in p.CASES for fraction in p.MIXTURES]
        result = p.review(cards, mixture=True)
        self.assertEqual(result["missing"], [])
        self.assertEqual(len(result["runs"]), 8)
        for d in result["runs"]:
            self.assertTrue(all(r["mixture"] == d["mix_test"] for r in d["points"]))
        with self.assertRaisesRegex(ValueError, "separate"):
            p.review(cards)
        with self.assertRaisesRegex(ValueError, "separate"):
            p.review([runout(lower=True)], mixture=True)
        with self.assertRaisesRegex(ValueError, "Repeated"):
            p.review([cards[0], cards[0]], mixture=True)

    def test_mixture_control_and_profile(self):
        card = self.mixed(p.CASES[0], .8)
        for key, changed in (("reverse", True), ("lower", False), ("stop", 7.), ("mix_test", .6)):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "Mixture"):
                p.score(dict(card, args=dict(card["args"], **{key: changed})))
        for phase in ("final", "map-15", "map-10.5"):
            r = [s for s in card["trace"] if s["phase"] == phase][-1]
            old = r["mixture"]
            r["mixture"] = .9
            with self.subTest(phase=phase), self.assertRaises(ValueError):
                p.score(card)
            r["mixture"] = old

    def test_lower_sweep_requires_long_stable_entry_and_separate_comparison(self):
        card = runout(lower=True)
        self.assertTrue(p.score(card)["lower"])
        with self.assertRaisesRegex(ValueError, "mixed"):
            p.review([card, runout(stop=7.)])
        with self.assertRaisesRegex(ValueError, "low entry"):
            p.score({**card, "args": {**card["args"], "lower": False}})
        card["trace"][-1600]["bank"] = 4.
        with self.assertRaisesRegex(ValueError, "continuous"):
            p.score(card)

    def test_departure_diagnostic_only_and_original_failures(self):
        start = dict(min_pitch_deg=7.5, blade_deg=7.5, rpm=2600.)
        original = {p.NATIVE: [6.5, 0.]}
        frames = dict(departures=1, failures=[])
        card = dict(perturbations={"min_pitch_deg": 7.5}, settings_before=original,
                    settings_after=original, settings_readback={p.NATIVE: 7.5},
                    acf="Aircraft/SR20 G6 Field Trials/q138h/SR20_G6.acf", version=138,
                    script_sha256="sample", weight_lb=3150, field="KCDW", requested_oat_c=22.,
                    set=[], pilot_variant=False, pilot_profile="later", interpolate_cue=False,
                    light_rotation="whole", status="rejected", restore_errors=[], before={},
                    after={p.t.PAUSED: 1, p.takeoff.REFS["pump"]: 0}, initial_pump=0,
                    frame_review=frames, rejections=["engine"], measured={}, error_pct={},
                    release=start, trace=[dict(start, kias=60., blade_deg=8.8, rpm=2700.)])
        with patch.object(p.takeoff, "score"), patch.object(p.takeoff, "check_recorder", return_value=frames):
            one = p.runway([card])
            self.assertEqual(one["runs"][0]["rejected"], ["engine"])
            self.assertEqual(one["runs"][0]["early_rpm"], 2700.)
            self.assertEqual(len(one["missing"]), 11)
            for change in (dict(settings_after={p.NATIVE: [7.5, 0.]}), dict(pilot_variant=True),
                           dict(perturbations={}), dict(initial_pump=1), dict(trace=[]),
                           dict(acf="Aircraft/SR20 G6 Field Edition/SR20_G6.acf"),
                           dict(frame_review=dict(departures=2, failures=[]))):
                with self.subTest(change=change.keys()), self.assertRaises(ValueError):
                    p.runway([{**card, **change}])

    def test_stops_and_repetition(self):
        cards = [runout(case, stop) for case in p.CASES for stop in p.STOPS]
        checked = p.review(cards)
        self.assertFalse(checked["missing"])
        self.assertEqual(len(checked["runs"]), 8)
        points = checked["runs"][0]["points"]
        self.assertEqual([d["target"] for d in points], list(p.LEVELS))
        self.assertEqual([d["map_inhg"] for d in points], list(p.LEVELS))
        self.assertAlmostEqual(points[0]["ktas"], 80.)
        reverse = p.score(runout(reverse=True))
        self.assertEqual([d["map_inhg"] for d in reverse["points"]], list(reversed(p.LEVELS)))
        with self.assertRaisesRegex(ValueError, "Repeated"):
            p.review([cards[0], cards[0]])
        with self.assertRaisesRegex(ValueError, "mixed"):
            p.review([cards[0], {**cards[1], "pilot_sha256": "changed"}])

    def test_reject_uncontrolled_conditions(self):
        card = runout()
        for k, value in (("fine_deg", 6.4), ("native_deg", 7.), ("rpm", math.nan), ("sim_rate", 2.),
                         ("stalled", .2), ("mixture", .92), ("kias", 80.), ("bank", 4.),
                         ("blade_deg", 6.4), ("map_inhg", 15.), ("conflict", 1), ("phase", "final")):
            with self.subTest(field=k), self.assertRaises(ValueError):
                test = deepcopy(card)
                test["trace"][-5][k] = value
                p.score(test)

    def test_restore_all_slots_and_reject_other_overrides(self):
        card = runout(stop=7.)
        for change in (dict(status="observation_pending_log_review"), dict(restored_stop=[6.5, 1.]),
                       dict(settings_before={p.NATIVE: [6.4, 0.]}), dict(settings={p.NATIVE: 6.5}),
                       dict(args={**card["args"], "set": p.setting(7.)+["unused=0"]}),
                       dict(restore_errors=["simulated"])):
            with self.subTest(change=change.keys()), self.assertRaises(ValueError):
                p.score({**card, **change})
        self.assertEqual(p.t.setting(p.setting(7.5)[0], [6.5, 12.]), (p.NATIVE, [7.5, 12.]))
        with self.assertRaises(ValueError):
            p.setting(9.)


if __name__ == "__main__":
    unittest.main()
