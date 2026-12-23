"""Synthetic data only. Ground speed and engine speed do not identify lever position."""
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import idle_load
import reference_idle as ref


def stopped(rpms=None):
    rpms = rpms or [1600]*7+[1200, 875]+[735]*6+[718]*10
    return [dict(rpm=rpm, t=i, new_run=i == 0, gs_kt=.2, kias=0, pa_ft=180,
                 oat_c=22, oil_f=178, oil_psi=60, gph=4 if rpm > 1000 else 2,
                 map_inhg=15 if rpm > 1000 else 13.5 if i < 15 else 13.8)
            for i, rpm in enumerate(rpms)]


class GroundTests(unittest.TestCase):
    def test_last_high_first_low_and_delayed_sample(self):
        rows = stopped()
        rows[0]["map_inhg"] = 24
        m, = ref.reductions(rows)
        self.assertEqual(m["elapsed_s"], 3)
        self.assertEqual(m["change_map_inhg"], 1.5)
        self.assertAlmostEqual(m["later_change_map_inhg"], 1.2)
        self.assertEqual(m["change_gph"], 2)
        self.assertEqual(m["later_low_rpm"], 718)
        self.assertTrue(ref.matched(m))
        self.assertEqual([label for label, _ in ref.windows(rows, {})], ["stopped", "matched"])

    def test_bridge_has_to_be_continuous(self):
        for key, value in (("new_run", True), ("t", 50), ("kias", 22), ("gs_kt", 4),
                           ("oil_f", 150), ("rpm", 1800), ("map_inhg", math.nan)):
            with self.subTest(key=key):
                rows = stopped()
                rows[8][key] = value
                self.assertFalse(list(ref.reductions(rows)))
        rows = stopped([1600]*6+[980]*ref.MAX_GAP+[740]*6)
        self.assertFalse(list(ref.reductions(rows)))

    def test_missing_or_unstable_window_excluded(self):
        for rpms in ([1600]*5+[750]*6, [1600]*6+[750]*5, [1600, 1650]*3+[700]*6,
                     [1600]*6+[690, 750]*3):
            self.assertEqual(list(ref.reductions(stopped(rpms))), [])

    def test_second_window_and_fuel_are_optional(self):
        rows = stopped()
        rows[19]["new_run"] = True
        rows[10]["gph"] = math.nan
        m, = ref.reductions(rows)
        self.assertNotIn("later_low_map_inhg", m)
        self.assertNotIn("change_gph", m)
        self.assertEqual(m["change_map_inhg"], 1.5)
        rows[4]["oat_c"] = math.nan
        self.assertEqual([label for label, _ in ref.windows(rows, {})], ["stopped"])

    def test_each_hold_used_only_once_and_selection_independent_of_pressure(self):
        rows = stopped()
        for r in rows:
            if r["rpm"] < 800:
                r["map_inhg"] = 16
        m, = ref.reductions(rows)
        self.assertEqual(m["change_map_inhg"], -1)
        self.assertTrue(ref.matched(m))
        rows += stopped()
        self.assertEqual(len(list(ref.reductions(rows))), 2)

    def test_replay_hot_trace_and_reject_bad_input(self):
        acf = "Aircraft/SR20 G6 Field Trials/r138k/SR20_G6.acf"
        trace = []
        for i in range(241):
            high = i < 120
            trace.append(dict(time=i/4, rpm=1600 if high else 710, gph=5 if high else 2,
                              map_inhg=13.5 if high else 9.5, eis_oil_psi=60, mixture=1,
                              key=3, pump=0, running=1, coupled=1, active=1, paused=0,
                              groundspeed=0, gear=[1, 1, 1], applied=1, oil_f=175,
                              phase="warmup" if high else "idle", oat_c=20))
        card = dict(status="diagnostic_only", thermal="hot", version=138, acf=acf, comparison=None,
                    request=idle_load.sc.ground.request(acf, oat=20), trace=trace, summary=[])
        with patch.object(idle_load, "review", return_value=[]):
            report = ref.simulator(card)
            self.assertEqual(report["alignments"], 25)
            self.assertEqual(report["data"]["change_map_inhg"]["median"], 4)
            for key, value in (("time", 3), ("gear", [1, 0, 1]), ("active", 0),
                               ("mixture", .85), ("groundspeed", 2)):
                with self.subTest(key=key), patch.dict(trace[110], {key: value}):
                    with self.assertRaises(ValueError):
                        ref.simulator(card)


if __name__ == "__main__":
    unittest.main()
