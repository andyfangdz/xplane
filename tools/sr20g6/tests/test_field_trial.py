"""The private simulator may run only the selected series and version."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lifecycle
import trial as t


def path(tag):
    return f"Aircraft/SR20 G6 Field Trials/{tag}/SR20_G6.acf"


class FieldTrial(unittest.TestCase):
    def test_minimum_version_and_series(self):
        for letter in "abcdefghijklmnopqrstuvwxyz":
            for first in "auwxyz":
                self.assertEqual(t.field_trial(path("r139"+letter), 139, first=first), letter >= first)
                self.assertTrue(t.field_trial(path("u139"+letter), 139, first=first))
            self.assertEqual(lifecycle.field_path(path("u139"+letter), 139), path("u139"+letter))
        self.assertEqual(lifecycle.field_path(t.PATH, 139), t.PATH)
        self.assertTrue(t.field_trial(path("r138v"), 138))

    def test_frozen_modified_instrumented_and_default_paths(self):
        for name in ("t139z", "t139a", "t139za", "u138z", "v139a", "s139a", "u139A", "r139Z",
                     "u139", "u0139a", "r138v", "u139a/..", "r139x/../u139a"):
            self.assertFalse(t.field_trial(path(name), 139))
            self.assertEqual(t.field_trial(path(name), 139, probe=True), name == "t139z")
            with self.assertRaises(ValueError):
                lifecycle.field_path(path(name), 139)
        self.assertFalse(t.field_trial(t.PATH, 139, probe=True))
        self.assertFalse(t.field_trial(path("u138z"), 138))
        self.assertFalse(t.field_trial(path("u139a")+"\n", 139))
        self.assertFalse(t.field_trial(path("u139a").replace("/", "\\"), 139))
        self.assertFalse(t.field_trial(path("u139a"), "139"))
        self.assertFalse(t.field_trial(path("u139a"), 139, first="."))


if __name__ == "__main__":
    unittest.main()
