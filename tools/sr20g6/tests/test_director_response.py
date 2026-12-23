"""Distinguish recorded FD motion from deliberate parked input experiments."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import director_response as d
from test_toga_card import example


def settled():
    data = example("ground")
    row = next(r for r in data["trace"] if r["phase"] == "selected")
    data.update(experiment="observe", entry=dict(row, time=2.7), actions=[], script_sha256=d.g.sha(d.__file__),
                ramp=[dict(row, time=2.8+i/10) for i in range(71)])
    return data


class TestResponse(unittest.TestCase):
    def test_fresh_airborne_connection_is_bound_before_reading(self):
        log = {}
        api = Mock()
        args = SimpleNamespace(mode="manual", acf=d.PARKED)
        probe = d.g.Probe(api, args, log)
        api.get_raw.side_effect = RuntimeError("wrong aircraft")
        with self.assertRaisesRegex(RuntimeError, "wrong aircraft"):
            probe.run()
        self.assertEqual([c[0] for c in api.mock_calls], ["refresh_catalogs", "require_datarefs", "get_raw"])
        api.command.assert_not_called()
        self.assertNotIn("acf", log)

    def test_experiments_only_on_parked_k(self):
        for mode in d.g.CASES:
            for acf in (d.PARKED, d.PARKED.replace("138k", "138v")):
                self.assertTrue(d.eligible(mode, acf, "observe"))
                for exp in ("arm", "pitch", "both"):
                    self.assertEqual(d.eligible(mode, acf, exp), mode == "ground" and acf == d.PARKED)

    def test_no_actions_or_gaps_in_observation(self):
        data = settled()
        self.assertTrue(all(d.review(data, None)["checks"].values()))
        data["actions"] = [[d.ARM]]
        with self.assertRaises(ValueError):
            d.review(data, None)
        data["actions"] = []
        del data["ramp"][2:6]
        with self.assertRaises(ValueError):
            d.review(data, None)

    def test_ground_change_requires_unarmed_and_handover(self):
        data = settled()
        data.update(acf=d.PARKED, request=d.g.e.scene(d.PARKED, True), experiment="both",
                    actions=[["pitch", 7.], [d.ARM], ["restore", 13.]], restored=13.,
                    status="parked_experiment")
        data["entry"].update(alt_status=0, altitude_hold_armed=0, target=13.)
        self.assertEqual(d.review(data, None)["experiment"], "both")
        for key, value in (("altitude_hold_armed", 1), ("target", 9.), ("servos", 1),
                           ("gs", .4), ("override_autopilot", 1), ("flight_director_mode", 0)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                d.require_parked(dict(data["entry"], **{key: value}))
        data["restored"] = 7.
        with self.assertRaises(ValueError):
            d.review(data, None)
