"""The electrical card's limit tables, judged against synthetic samples."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import electrical_card as card


def passing(table):
    """One sample per label sitting in the middle of every limit."""
    samples = {}
    for label, rows in table.items():
        s = samples[label] = {}
        later = []
        for key, low, high in rows:
            middle = (low + high) / 2
            if "-" in key:
                later.append((key, middle))
            elif key.endswith("]"):
                name, index = key[:-1].split("[")
                s.setdefault(name, [0, 0, 0, 0])[int(index)] = middle
            else:
                s[key] = middle
        for key, middle in later:
            first, second = key.split("-")
            if first not in s and second not in s:
                s[first] = 25.
            if first in s:
                s.setdefault(second, s[first] - middle)
            else:
                s[first] = s[second] + middle
    return samples


def cold():
    s = passing(card.COLD)
    s["nav_on"]["bat1_minutes"] = s["nav_closed"]["bat1_minutes"] = 70
    s["nav_open"]["bat1_minutes"] = 78
    s["ground"]["bat1_charge_pct"], s["ground_later"]["bat1_charge_pct"] = 99.6, 99.7
    s["meter_test"]["bat1_amps"], s["bat1_only"]["bat1_amps"] = -8.7, -7.
    s["bat2_only"].update(time=74., bat2_charge_pct=98.717, bat2_minutes=29.903, eis_pfd_draws=400)
    s["bat2_loaded"].update(time=82., bat2_charge_pct=98.288, bat2_minutes=29.763, eis_pfd_draws=900)
    return s


def engine():
    s = passing(card.ENGINE)
    s["both_on"]["alt1_amps"], s["alt1_only"]["alt1_amps"] = 2.4, 20.5
    s["both_off"]["bat1_amps"] = -9.
    return s


class ElectricalCardTests(unittest.TestCase):
    def test_tables_accept_values_inside_every_limit(self):
        for table, samples, running in ((card.COLD, cold(), False), (card.ENGINE, engine(), True)):
            self.assertEqual(card.judge(table, samples), [])
            self.assertEqual(card.trends(samples, running), [])

    def test_every_limit_is_enforced(self):
        for table, make in ((card.COLD, cold), (card.ENGINE, engine)):
            for label, rows in table.items():
                for key, low, high in rows:
                    for wrong in (low - 1, high + 1):
                        with self.subTest(label=label, key=key, wrong=wrong):
                            samples = make()
                            s = samples[label]
                            if "-" in key:
                                first, second = key.split("-")
                                s[first] = s[second] + wrong
                            elif key.endswith("]"):
                                name, index = key[:-1].split("[")
                                s[name][int(index)] = wrong
                            else:
                                s[key] = wrong
                            errors = card.judge(table, samples)
                            self.assertTrue(any(e.startswith(f"{label}: {key} ") for e in errors), errors)

    def test_sensor_paths_and_full_shutdown(self):
        limits = card.sensor_limits()
        rows = passing(limits)
        self.assertEqual(len(rows), 12)
        self.assertFalse(card.judge(limits, rows))
        rows["bat2"].update(adc2=0, ahrs2=0)
        rows["ess_power_open"].update(adc1=0, ahrs1=0)
        rows["bat2_only"]["sensor_amps2"] = .35
        rows["restored"]["adc2"] = 6
        self.assertEqual(len(card.judge(limits, rows)), 6)

    def test_remaining_reserve_and_discharge_rate(self):
        for name, wrong in (("time", 74.), ("time", 88.), ("bat2_charge_pct", 0.),
                            ("bat2_minutes", 29.903), ("bat2_minutes", 29.), ("bat2_minutes", 30.)):
            samples = cold()
            samples["bat2_loaded"][name] = wrong
            self.assertTrue(card.trends(samples, False), (name, wrong))
        for wrong in (29.99, 32.01):
            samples = cold()
            samples["bat2"]["bat2_minutes"] = wrong
            self.assertTrue(card.judge(card.COLD, samples))

    def test_missing_sample_and_trends(self):
        samples = cold()
        del samples["ground"]
        self.assertIn("ground: not sampled", card.judge(card.COLD, samples))
        samples = cold()
        samples["nav_open"]["bat1_minutes"] = 60
        samples["bat2_loaded"]["bat2_charge_pct"] = 99
        samples["bat2_loaded"]["eis_pfd_draws"] = 400
        samples["ground_later"]["bat1_charge_pct"] = 99.6
        self.assertEqual(len(card.trends(samples, False)), 4)
        samples = engine()
        samples["alt1_only"]["alt1_amps"] = 3
        samples["both_off"]["bat1_amps"] = 0
        self.assertEqual(len(card.trends(samples, True)), 2)

    def test_handbook_figures(self):
        rows = {label: {key: (low, high) for key, low, high in table[label]}
                for table in (card.COLD, card.ENGINE) for label in table}
        self.assertEqual(rows["bat2"]["ess_volts"], (23, 25))               # POH 4-9
        self.assertEqual(rows["both_on"]["m1_volts"], (27.0, 28.3))         # AMM 24-30 (n)
        self.assertEqual(rows["both_on"]["m2_volts"], (28.1, 29.1))
        self.assertEqual(rows["alt2_only"]["m1_volts"], (22, 26))           # AMM 24-30 (m)
        self.assertEqual(rows["alt1_only"]["alt1_amps"], (2, 72))           # AMM 24-30 (l)
        self.assertEqual(rows["alt2_only"]["alt2_amps"], (2, 50))
        self.assertEqual(rows["overvoltage"]["m2_volts"][1], 32)            # AMM 24-30


if __name__ == "__main__":
    unittest.main()
