"""The breaker card's expectations name real breakers and readings."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import breaker_card  # noqa: E402
import breaker_panel  # noqa: E402

ROOT = HERE.parents[2]


class Expectations(unittest.TestCase):
    def test_keys(self):
        keys = {k for k, *_ in breaker_panel.layout()}
        for breaker, want in breaker_card.EXPECT.items():
            self.assertIn(breaker, keys)
            for ref in want:
                self.assertIn(ref, breaker_card.REFS)

    def test_flags_match_the_plugin(self):
        source = (ROOT / "plugins/sr20g6-field/src/electrics/mod.rs").read_text(encoding="utf-8")
        source += (ROOT / "plugins/sr20g6-field/src/standby/mod.rs").read_text(encoding="utf-8")
        for flag in breaker_card.FLAGS:
            self.assertIn(f"rel_{flag}", source)


if __name__ == "__main__":
    unittest.main()
