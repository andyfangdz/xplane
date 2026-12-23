"""Reject ambiguous or unrelated GPS inputs before a parked key exercise."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import director_direct as d
from test_director_nav import fixture


def example(folder):
    a = fixture(folder)
    a["parked_sha256"] = a["script_sha256"]
    a["script_sha256"] = d.g.sha(d.__file__)
    a.update(route_refs=d.EXTRA, route_commands=[d.DIRECT, *(d.GCU+c for c in d.DEST), d.ENT, d.ENT])
    for r in [*a["trace"], *a["bracket"], a["initial"], a["after"]]:
        r.update(latitude=40.8783, longitude=-74.2784, gps_id="KMMU", gps_seq=0, overlay=0, gcu=0, menu=0)
    a["route_start"] = dict(a["initial"], gps_id="", gps_nm=0., gps_flag=0, hsi_flag=0)
    a["route_end"] = deepcopy(a["trace"][0])
    return a


class TestDirectorDirect(unittest.TestCase):
    def test_native_keys_only(self):
        keys = [d.DIRECT, *(d.GCU+c for c in "KMMU"), d.ENT]
        self.assertTrue(d.sequence(keys))
        self.assertTrue(d.sequence([d.FMS, d.DIRECT, d.FMS, *keys[1:], d.ENT, d.ENT]))
        for changed in (keys[:-1], keys[1:], [d.nav.NAV, *keys],
                        [*keys, d.ENT, d.ENT, d.ENT], [d.DIRECT, d.GCU+"L", *keys[2:]]):
            self.assertFalse(d.sequence(changed))

    def test_requires_the_test_leg_throughout(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            a = example(folder)
            self.assertEqual(d.review(a, folder)["destination"], "KMMU")
            for key, value in (("gps_id", "X"), ("gps_nm", 0.), ("gps_flag", 0),
                               ("source", 0), ("gps1_failed", 6)):
                b = deepcopy(a)
                b["trace"][3][key] = value
                with self.subTest(key=key), self.assertRaises(ValueError):
                    d.review(b, folder)

    def test_no_keys_with_a_route_or_uncertain_setup(self):
        with TemporaryDirectory() as tmp:
            log = example(Path(tmp))
            for key, value in (("gps_id", "X"), ("gps_nm", 1.), ("gps_seq", 1),
                               ("menu", 1), ("brake", 0.), ("overlay", 2), ("latitude", 0.)):
                api = Mock(commands=d.KEYS)
                probe = d.Direct(api, Mock(mode="ground"), log)
                probe.read = Mock(return_value=log["route_start"] | {key: value})
                with self.subTest(key=key), self.assertRaises(ValueError):
                    probe.route()
                api.command.assert_not_called()
