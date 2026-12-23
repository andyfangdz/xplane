"""A long idle period can close the HTTP connection used by the camera."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import capture


class Capture(unittest.TestCase):
    def test_live_screenshot_refreshes_control_connection_and_never_repeats_a_post(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for fault in (False, True):
                calls = []
                api = Mock(datarefs={capture.PAUSED})
                api.get_batch.return_value = {capture.PAUSED: 0}
                api.get_scalar.side_effect = lambda key: calls.append(("read", key)) or 0

                def send(name, duration):
                    calls.append(("post", name))
                    if fault:
                        raise ConnectionError("No acknowledgement")
                    # Only the PNG markers are needed by the capture completion check.
                    (folder / "shot.png").write_bytes(bytes.fromhex("89504e470d0a1a0a0000000049454e44ae426082"))

                api.command.side_effect = send
                log = {"captures": {}}
                if fault:
                    with self.assertRaises(ConnectionError):
                        capture.screenshot(api, folder, folder, "retry", log, paused=False)
                    self.assertFalse(log["captures"])
                else:
                    capture.screenshot(api, folder, folder, "live", log, paused=False)
                    self.assertEqual(log["captures"]["live"]["source"], "shot.png")
                self.assertEqual(calls, [("read", capture.PAUSED), ("post", capture.SHOT)])
