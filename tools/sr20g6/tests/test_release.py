"""The tools and the plugin agree on one version."""
from pathlib import Path
import re
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import release  # noqa: E402


class Release(unittest.TestCase):
    def test_tools_expect_the_plugin_version(self):
        plugin = HERE.parents[2] / "plugins/sr20g6-field/src"
        source = (plugin / "flight.rs").read_text(encoding="utf8")
        self.assertEqual(release.VERSION, int(re.search(r"pub const VERSION: u32 = (\d+);", source).group(1)))
        label = f"Field Edition {release.VERSION // 100}.{release.VERSION % 100:02d} loaded"
        self.assertIn(label, (plugin / "engine/mod.rs").read_text(encoding="utf8"))

    def test_no_tool_carries_its_own_copy(self):
        for path in HERE.parent.glob("*.py"):
            text = path.read_text(encoding="utf8")
            self.assertIsNone(re.search(r"--version[^\n]*default\s*=\s*\d", text), path.name)


if __name__ == "__main__":
    unittest.main()
