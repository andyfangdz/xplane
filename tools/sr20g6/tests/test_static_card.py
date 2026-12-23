"""Ownership on pause is versioned. Blockage still returns IAS to X-Plane."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import static_card as card


class StaticSource(unittest.TestCase):
    def test_initial_and_final_ownership(self):
        for version, held in ((123, 0), (124, 1), (138, 1)):
            entry = dict(paused=1, enabled=1, alternate=0, blockage=0, active=held,
                         ias_override=held, ias_active=held)
            self.assertTrue(card.paused_primary(entry, version))
            for key in entry:
                with self.subTest(version=version, changed=key):
                    self.assertFalse(card.paused_primary({**entry, key: 1-entry[key]}, version))

    def test_blockage_requires_both_flags_off(self):
        blocked = dict(alternate=0, blockage=6, ias_override=0, ias_active=0)
        self.assertTrue(card.check(blocked, 0, True))
        for flag in ("ias_override", "ias_active"):
            self.assertFalse(card.check(dict(blocked, **{flag: 1}), 0, True))
        self.assertFalse(card.check(blocked, 0, False))
