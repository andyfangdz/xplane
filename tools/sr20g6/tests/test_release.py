"""The tools and the plugin agree on one version."""
from pathlib import Path
import re
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import package  # noqa: E402
import release  # noqa: E402


class Release(unittest.TestCase):
    def test_wrapped_source_labels_in_installed_guides(self):
        from unittest.mock import Mock
        doc = Mock()
        link = "[powered\nindications](avionics.md#power)"
        doc.read_text.return_value = "[case\ncard](test.py) and " + link
        self.assertEqual(package.installed_guide(doc),
                         "case\ncard (see `tools/sr20g6/test.py` in the repository) and "+link)

    def test_installed_guides_only_link_to_shipped_files(self):
        root = HERE.parent
        for doc in root.glob("*.md"):
            original = doc.read_text(encoding="utf8")
            output = package.installed_guide(doc)
            for target in re.findall(r"\]\(([^)]+)\)", original):
                if target.startswith(("#", "http:", "https:", "poh/")):
                    self.assertIn(target, output, doc.name)
            for target in re.findall(r"\]\(([^)]+)\)", output):
                path = target.partition("#")[0]
                if path and ":" not in path:
                    dest = (root / path).resolve()
                    self.assertTrue(dest.is_file(), (doc.name, target))
                    self.assertTrue(dest.is_relative_to(root / "poh") or
                                    (dest.parent == root and dest.suffix == ".md"), target)
            for source in re.findall(r"\(see `([^`]+)` in the repository\)", output):
                self.assertTrue((package.ROOT / source).exists(), (doc.name, source))

    def test_tools_expect_the_plugin_version(self):
        plugin = HERE.parents[2] / "plugins/sr20g6-field/src"
        source = (plugin / "flight.rs").read_text(encoding="utf8")
        self.assertEqual(release.VERSION, int(re.search(r"pub const VERSION: u32 = (\d+);", source).group(1)))
        # contract.py compares the formatted startup message from the compiled plugin.

    def test_no_tool_carries_its_own_copy(self):
        for path in HERE.parent.glob("*.py"):
            text = path.read_text(encoding="utf8")
            self.assertIsNone(re.search(r"--version[^\n]*default\s*=\s*\d", text), path.name)


if __name__ == "__main__":
    unittest.main()
