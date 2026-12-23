"""Match an entire ramp family at one cadence, with no extrapolation."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_reversal as r
from test_warm_reversal import synthetic


def readings():
    return [dict(rpm=2110. if n < 6 else 2660., kias=81., bank=0., fpm=-500. if n < 8 else 500.,
                 pitch=-3. if n < 6 else 4., pa_ft=550.+abs(n-8)*8., oat_c=21.,
                 map_inhg=12. if n < 5 else 19. if n == 5 else 29.) for n in range(19)]


class RecorderChanges(unittest.TestCase):
    def test_limits_and_clock(self):
        rows = readings()
        [(label, d)] = r.changes(rows)
        self.assertEqual(label, "low")
        self.assertEqual((d["rise_s"], d["rpm_minus_high_s"], d["climb_s"], d["loss"]), (1, 0, 2, 40.))
        self.assertEqual(list(r.changes(rows[:-1])), [])
        rows[0]["map_inhg"] = float("nan")
        [(label, d)] = r.changes(rows)
        self.assertNotIn("rise_s", d)
        rows[11]["rpm"] = 2300.
        self.assertEqual(list(r.changes(rows)), [])

    def test_require_all_ramps_and_match_without_rpm(self):
        [(_, d)] = r.changes(readings())
        series = {n: dict(d, later_rpm=2710.) for n in r.wr.RAMPS}
        self.assertEqual(r.compare(d, series)["r3_later_rpm"], 50.)
        series[1]["earlier_kias"] += 3.01
        self.assertIsNone(r.compare(d, series))
        del series[1]
        self.assertIsNone(r.compare(d, series))
        series[1] = dict(d, earlier_oat_c=float("nan"))
        self.assertIsNone(r.compare(d, series))

    def test_cadence_counts_a_single_flight(self):
        card = synthetic()
        result = r.sample(card)
        self.assertEqual(result["eligible"], 25)
        self.assertEqual(result["data"]["rpm_peak"]["median"], 2700.)
        self.assertEqual(result["cadence"]["peaks_1hz"], [2700.]*25)
        card["restore_errors"] = ["failed"]
        with self.assertRaises(ValueError):
            r.sample(card)

    def test_brief_peak_hidden_from_some_one_hz_offsets(self):
        entry = dict(time=10., rpm=2110.)
        climb = [dict(time=10.+i/8, rpm=2750. if i == 10 else 2730.) for i in range(1, 241)]
        result = r.cadence(entry, climb)
        self.assertEqual(result["peak_rpm"], 2750.)
        self.assertEqual(result["seen_over_2730"], 3)
        self.assertEqual([i for i, v in enumerate(result["peaks_1hz"]) if v > 2730.], [4, 5, 6])
        self.assertLess(result["max_delay_s"], .125)
        for row in climb[-10:]:
            row["rpm"] = 2730.1
        self.assertEqual(r.cadence(entry, climb)["seen_over_2730"], 25)

    def test_cadence_requires_a_complete_trace(self):
        entry = dict(time=1., rpm=2110.)
        climb = [dict(time=1.+i/8, rpm=2700.) for i in range(1, 241)]
        for rows in ([], climb[:-1], climb[1:], climb[:15]+climb[16:],
                     [dict(climb[0], rpm=float("nan"))]+climb[1:]):
            with self.assertRaises(ValueError):
                r.cadence(entry, rows)


if __name__ == "__main__":
    unittest.main()
