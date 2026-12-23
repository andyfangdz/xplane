"""Synthetic cruise windows for the common-case simulator comparison."""
from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_cruise_pair as pair


def sample(**adjust):
    return dict(new_run=False, kias=129., ktas=140., bank=0., fpm=0., map_inhg=22., rpm=2500.,
                pa_ft=4000., oat_c=7., gph=11., power_fraction=.65) | adjust


def case(name, offsets=(0., 0., 0.), **adjust):
    base = {k: sample()[k] for k in pair.p.LIMITS}
    return name, [dict(base, gph=11.+x, power_pct=66., ktas=142.) | adjust for x in offsets]


class SameCruise(unittest.TestCase):
    def test_rank_by_worst_build(self):
        cases = [case("worse", (0., 0., .2), power_pct=65.), case("better", (.15,)*3)]
        result = dict(pair.windows([sample()]*15, Counter(), cases))
        self.assertEqual(set(result), {"common", "tight"})
        self.assertEqual(result["common"]["last_pp"], 1.)
        self.assertEqual(result["common"]["last_ktas"], 2.)
        self.assertEqual(result["common"]["last_minus_first_pp"], 0.)
        self.assertEqual(result["common"]["max_change_ktas"], 0.)

    def test_one_case_one_interval(self):
        a, b = sample(gph=11.), sample(gph=12.)
        frames = [a]*15+[b]*15
        for cases in ([case("a", (0., .6, .6))],
                      [case("a", (0., 0., .51)), case("b", (.51, 0., 0.))]):
            self.assertFalse(list(pair.windows(frames, Counter(), cases)))
        result = dict(pair.windows(frames, Counter(), [case("a", (.5, 0., 0.))]))
        self.assertEqual(set(result), {"common"})

    def test_strictly_after_selection(self):
        first, later = sample(power_fraction=0.), sample(gph=11.2)
        counts = Counter()
        self.assertFalse(list(pair.windows([first]*15+[later]*15, counts, [case("a")])))
        self.assertEqual(counts["common_unusable"], 1)
        result = dict(pair.windows([sample(ktas=0.)]*15, Counter(), [case("a")]))
        self.assertNotIn("last_ktas", result["common"])
        self.assertIn("last_pp", result["common"])

    def test_sustained_and_clock(self):
        rows = [sample() for _ in range(60)]
        rows[-1]["power_fraction"] = .66
        self.assertEqual([s for _, s in pair.blocks(rows)], [False, False, False, True])
        for key, val in (("new_run", True), ("fpm", -105), ("gph", 11.51)):
            bad = rows.copy()
            bad[22] = sample(**{key: val})
            self.assertFalse(any(s for _, s in pair.blocks(bad)))
        rows[45:] = [sample(power_fraction=.70)]*15
        result = dict(pair.windows(rows, Counter(), [case("a")]))
        self.assertEqual(result["sustained"]["last_pp"], -4.)
        self.assertEqual(result["common"]["last_pp"], 1.)

    def test_identical_reference_exposes_real_change(self):
        name, sims = case("a")
        sims[-1].update(ktas=137., power_pct=64.)
        data = dict(pair.windows([sample()]*15, Counter(), [(name, sims)]))["common"]
        self.assertEqual(data["last_minus_first_ktas"], -5.)
        self.assertEqual(data["abs_error_change_ktas"], 1.)
        self.assertEqual(data["last_minus_second_pp"], -2.)
        self.assertEqual(data["abs_error_change_pp"], 0.)


if __name__ == "__main__":
    unittest.main()
