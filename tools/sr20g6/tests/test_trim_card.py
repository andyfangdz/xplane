"""Synthetic trim response and cleanup with no running simulator."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_controls import Fixture
import trim_card as trim


class TrimAircraft(Fixture):
    fault = None

    def get_batch(self, refs):
        result = super().get_batch(refs)
        r = trim.c.REFS
        value = self.values[trim.TRIM]
        if r["elevator"] in result:
            angle = -value * (17 if value >= 0 else 10.5)
            result[r["elevator"]][8:10] = [angle, angle]
            result[r["Q"]] = 20*(value-trim.BASE)
            result[r["kias"]] = 130-(value-trim.BASE)
            if self.fault and abs(value-trim.BASE) > .05:
                result[r[self.fault]] = 12.
        return result


class TrimTest(unittest.TestCase):
    def exercise(self, delta, fault=None):
        api = TrimAircraft()
        api.fault = fault
        card = dict(version=100, trace=[], step=delta)
        with patch.object(trim.t,"load"), patch.object(trim.time,"sleep"), redirect_stdout(StringIO()):
            if fault:
                with self.assertRaises(RuntimeError):
                    trim.run(api, SimpleNamespace(), card)
            else:
                trim.run(api, SimpleNamespace(), card)
        self.assertEqual(card["after"], {**card["before"], trim.t.PAUSED: 1})
        self.assertEqual(card["restore_errors"], [])
        return card

    def test_pair(self):
        for delta, angle in ((.10,-1.5895),(-.10,1.05)):
            card = self.exercise(delta)
            obs = card["observation"]
            self.assertAlmostEqual(obs["trim_delta"], delta)
            self.assertAlmostEqual(obs["delta_q"], 20*delta)
            self.assertAlmostEqual(obs["drift_kias"], -delta)
            self.assertAlmostEqual(card["released"]["trim"], trim.BASE)
            for key in ("elevator_l","elevator_r"):
                self.assertAlmostEqual(obs["elevator_delta_deg"][key], angle)

    def test_abort(self):
        for fault in ("input_pitch","Q","bank","kias","trim"):
            with self.subTest(fault=fault):
                self.assertNotIn("observation", self.exercise(.10, fault))


if __name__ == "__main__":
    unittest.main()
