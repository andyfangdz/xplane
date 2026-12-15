"""Offline tests of the crew alerting card. No simulator connection."""
from pathlib import Path
import re
import sys
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import cas_card as card

TABLE = HERE.parents[1] / "crates" / "sr20g6-core" / "src" / "cas.rs"


class CasCardTests(unittest.TestCase):
    def test_names_follow_the_rust_table(self):
        source = TABLE.read_text(encoding="utf-8")
        rows = re.findall(r'row!\(\s*\w+,\s*"([^"]+)"', source)
        self.assertEqual(rows, card.NAMES)

    def test_line_codes_decode(self):
        self.assertIsNone(card.decode(0))
        self.assertEqual(card.decode(card.number("OIL PRESS") + 300), ("OIL PRESS", 3, False))
        self.assertEqual(card.decode(1000 + 200 + card.number("PARK BRAKE")), ("PARK BRAKE", 2, True))
        with self.assertRaises(ValueError):
            card.decode(150)
        s = {f"line_{i}": 0 for i in range(card.LINES)}
        s["line_0"] = card.number("ALT 2") + 200
        self.assertEqual(card.lines(s), [("ALT 2", 2, False)])

    def test_order_rule(self):
        good = [("CO LVL HIGH", 3, False), ("ALT 1", 2, False), ("PFD FAN FAIL", 1, False),
                ("FUEL IMBALANCE", 3, True), ("PARK BRAKE", 2, True)]
        self.assertEqual(card.order_errors(good), [])
        self.assertEqual(len(card.order_errors(good[::-1])), 3)
        self.assertEqual(card.order_errors([("ALT 1", 2, True), ("CHT", 3, False)]),
                         ["acknowledged message above a new one"])

    def test_requires_an_aircraft_path_and_output(self):
        self.assertIn("--acf", Path(card.__file__).read_text(encoding="utf-8"))
        self.assertEqual(card.find([("CHT", 2, False)], "CHT"), (2, False))
        self.assertIsNone(card.find([], "CHT"))


if __name__ == "__main__":
    unittest.main()
