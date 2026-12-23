"""Check W&B projection and independent rendering errors on the fixed popup."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wb_pixels as glass


def edited():
    weights = dict(pilot_lb=202., zfw_lb=2386., ramp_lb=2554., takeoff_lb=2545.,
                   current_lb=2551., station_in=142.6792, zoom=0., estimated=0.)
    raw = {glass.FIELD+k: v for k, v in weights.items()}
    raw[glass.FUEL+"init_kg"] = 168*glass.KG
    raw[glass.FUEL+"sum_kg"] = 3*glass.KG
    return raw


class Probe:
    """Independent probe surface with the same edges and compact marks."""
    size, mode = (1296, 759), "RGB"

    def __init__(self, erase=None):
        self.erase = erase

    def getpixel(self, point):
        x, y = point
        if self.erase and abs(self.erase[0]-x) <= 5 and abs(self.erase[1]-y) <= 5:
            return (0, 0, 0)
        if 578 <= x <= 599 and 240 <= y <= 258 or 257 < y <= 275 and abs(x-(839-y)) <= 2:
            return (0, 235, 0)
        if 156 <= y <= 319 and (x == 753 or 443 <= x <= 753 and y in (156, 318)
                               or y < 226 and abs(x-(676-.86*y)) <= 1
                               or y >= 225 and abs(x-(577-.42*y)) <= 1):
            return (180, 181, 182)
        return (39, 39, 39)


class TestGraph(unittest.TestCase):
    def test_scale_changes(self):
        self.assertEqual(glass.project("wb", 150., 2000.), (810., 333.5))
        self.assertEqual(glass.project("overload", 152., 2000.), (810., 333.5))
        self.assertEqual(glass.project("zoom", 150., 2000.), (810., 518.5))
        self.assertEqual(glass.project("zoom", 136., 3200.), (388.5, 148.5))

    def test_measures_edges_and_marks(self):
        result = glass.measure("edit", edited(), Probe())
        self.assertEqual(result["probes"], 64)
        self.assertAlmostEqual(result["points"]["current"][1], 2551.)
        for center in ((753, 237), (589, 249), (598, 250), (564, 274)):
            with self.subTest(center=center), self.assertRaisesRegex(ValueError, "expected"):
                glass.measure("edit", edited(), Probe(center))

    def test_rejects_wrong_load_and_missing_forecast(self):
        for key in ("current_lb", "station_in", "takeoff_lb", "pilot_lb", "estimated"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                glass.calculate("edit", dict(edited(), **{glass.FIELD+key: 1.}))

    def test_dual_row_overload_with_independent_taxi_and_reserve_entries(self):
        raw = edited()
        raw.update({"sr20g6/field/version":139,
                    "sim/flightmodel/weight/m_stations":[210*glass.KG,210*glass.KG,62*glass.KG]})
        station = (2184.*141.68+185*143.5+210*180.+350*208.+165*154.9)/3094.
        values = dict(pilot_lb=185., taxi_lb=12., reserve_lb=63., current_lb=3094.,
                      zfw_lb=2929., takeoff_lb=3085., ramp_lb=3097.,
                      station_in=station, mac_pct=(station-133.1)/.477)
        raw.update({glass.FIELD+k:v for k,v in values.items()})
        points, _ = glass.calculate("overload", raw)
        self.assertGreater(points["current"][0], 151.5)
        self.assertEqual(glass.project("overload", 154., 2000., wide=True), (810.,333.5))
        for key in ("taxi_lb","reserve_lb","mac_pct"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                glass.calculate("overload", dict(raw, **{glass.FIELD+key:0.}))

    def test_rejects_substituted_image(self):
        with tempfile.TemporaryDirectory() as path:
            folder = Path(path)
            source = dict(status="pass", captures={"edit": {"sha256": "0"*64}})
            (folder/"evidence.json").write_text(json.dumps(source))
            (folder/"edit.png").write_bytes(b"other")
            with self.assertRaisesRegex(ValueError, "hash"):
                list(glass.review(folder, ("edit",)))


if __name__ == "__main__":
    unittest.main()
