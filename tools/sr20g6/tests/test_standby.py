"""Offline checks for the standby step and the stale-catalog guard."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import standby  # noqa: E402
import trial  # noqa: E402


class Standby(unittest.TestCase):
    def queued(self, value):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = folder / "01.running"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def test_command_fills_the_session_tokens(self):
        argv = standby.command(self.queued(["matrix.py", "run", "--out", "{run}/a", "--deadline", "{deadline}"]),
                               "D:/run", 1234)
        self.assertEqual(argv[0], sys.executable)
        self.assertEqual(Path(argv[1]), HERE.parent / "matrix.py")
        self.assertEqual(argv[2:], ["run", "--out", "D:/run/a", "--deadline", "1234"])

    def test_only_scripts_of_this_folder_run(self):
        for bad in (["../flight-test-harness/Run-XPlaneTest.ps1"], ["tests/contract.py"], ["poh/cruise.csv"],
                    ["missing.py"], [str(HERE / "test_trial.py")], "matrix.py", [], ["matrix.py", 3]):
            with self.assertRaises(ValueError, msg=bad):
                standby.command(self.queued(bad), "run", 0)

    def test_answering_follows_the_listener(self):
        import socket
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            port = server.getsockname()[1]
            self.assertTrue(standby.answering(port, tries=1))
        self.assertFalse(standby.answering(port, tries=2, wait=0.))

    def test_name_does_not_shadow_the_standard_library(self):
        # A script named after a standard module breaks every tool beside it.
        import sys as system
        names = {p.stem for p in HERE.parent.glob("*.py")}
        self.assertFalse(names & set(system.stdlib_module_names), names & set(system.stdlib_module_names))


class Catalog(unittest.TestCase):
    def test_live_skips_ids_of_an_unloaded_plugin(self):
        class Api:
            datarefs = {"a": 1, "stale": 2, "b": 3}

            def get_raw(self, name):
                if name == "stale":
                    raise trial.XPlaneApiError('HTTP 404 GET /datarefs/2/value: {"error_code":"invalid_dataref_id"}')
                return 1.0

        self.assertEqual(trial.live(Api(), ["a", "stale", "absent", "b"]), ["a", "b"])

    def test_live_keeps_other_failures(self):
        class Api:
            datarefs = {"a": 1}

            def get_raw(self, name):
                raise trial.XPlaneApiError("HTTP 500")

        with self.assertRaises(trial.XPlaneApiError):
            trial.live(Api(), ["a"])


if __name__ == "__main__":
    unittest.main()
