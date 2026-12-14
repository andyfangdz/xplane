"""The checked-in Rust handbook tables are exactly what the generator writes."""
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import generate  # noqa: E402

CHECKED_IN = HERE.parents[2] / "crates" / "sr20g6-core" / "src" / "book_data.rs"


class Generate(unittest.TestCase):
    def test_rust_tables_match_the_generator(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "book_data.rs"
            generate.write(output)
            self.assertEqual(output.read_bytes(), CHECKED_IN.read_bytes())


if __name__ == "__main__":
    unittest.main()
