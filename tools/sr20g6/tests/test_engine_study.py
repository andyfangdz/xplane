import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import engine_study as card  # noqa: E402

ENGINE = (HERE.parents[2] / "plugins/sr20g6-field/src/engine/mod.rs").read_text(encoding="utf-8")
PUBLISHED = set(re.findall(r'(?:shown|written)\(\s*"([^"]+)"', ENGINE))
CATALOG = Path(r"D:\X-Plane 12\Resources\plugins\DataRefs.txt")


class EngineStudyCard(unittest.TestCase):
    def test_every_plugin_value_read_is_published(self):
        names = [n for n in [*card.REFS.values(), *card.FAULTS] if n.startswith(card.MOD)]
        missing = {n[len(card.MOD):] for n in names} - PUBLISHED
        self.assertEqual(missing, set())

    def test_fault_writes_are_cleared_to_zero(self):
        self.assertTrue(all(v == 0 for v in card.FAULTS.values()))
        self.assertTrue(all(n.startswith(card.MOD + "fault/") for n in card.FAULTS))

    @unittest.skipUnless(CATALOG.exists(), "X-Plane dataref catalog not installed")
    def test_simulator_datarefs_exist(self):
        known = {line.split("\t")[0] for line in CATALOG.read_text(encoding="utf-8", errors="replace").splitlines()}
        sim = [n for n in [*card.REFS.values(), card.OIL_PUMP, card.FAILURE, card.SELECTOR, card.SPEED]
               if n.startswith("sim/")]
        self.assertEqual([n for n in sim if n not in known], [])


if __name__ == "__main__":
    unittest.main()
