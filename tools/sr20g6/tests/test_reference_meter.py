"""Replay metering comparisons with synthetic eight-second windows."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_meter as m


def point(pressure=10.5, gph=4.):
    return dict(map_inhg=pressure, gph=gph, kias=78., ktas=80., rpm=2100., fpm=-550.,
                pa_ft=640., oil_f=145., oat_c=20., bank=1.)


class Meter(unittest.TestCase):
    def test_clock_breaks_and_stability(self):
        rows = [dict(point(), new_run=False, t=123+n) for n in range(23)]
        self.assertEqual(list(m.windows(rows)), [point(), point()])
        rows[6]["new_run"] = True
        self.assertEqual(list(m.windows(rows[:16])), [point()])
        for field, value in (("rpm", 2210.), ("gph", float("nan")), ("kias", 84.),
                             ("map_inhg", 11.2), ("oil_f", 90.), ("bank", 25.), ("fpm", 0.)):
            trial = rows[6:14]
            trial[2] = dict(trial[2], **{field: value})
            with self.subTest(field=field):
                self.assertEqual(list(m.windows(trial)), [])

    @patch.object(m.subprocess, "run")
    def test_file_weighting_and_pressure_edges(self, run):
        files = {1: [[point(10.25, 3.)]*5, [point(10.45, 5.)]], 2: [[point(12.25, 2.)]]}
        run.return_value = SimpleNamespace(stdout="4 1\n3.8 1\n3.5 1\n"*7)
        out = m.compare(files, Path("metering"))
        self.assertEqual(out[1]["bands"]["10.25"]["values"]["gph"]["median"], 4.)
        self.assertEqual(out[1]["bands"]["10.25"]["values"]["error_100"]["median"], 0.)
        self.assertEqual(out[2]["bands"]["11.25"]["values"]["error_100"]["median"], 2.)
        self.assertEqual(len(run.call_args.kwargs["input"].splitlines()), 21)
        self.assertEqual(len(run.call_args.kwargs["input"].splitlines()[0].split()), 5)

    @patch.object(m.subprocess, "run")
    def test_missing_or_impossible_estimates(self, run):
        for response in ("", "4 1\n"*4, "4 1.1\n"*3, "nan 1\n"*3, "0 1\n"*3):
            run.return_value = SimpleNamespace(stdout=response)
            with self.assertRaises(ValueError):
                m.compare({1: [[point()]]}, Path("metering"))
        with self.assertRaises(ValueError):
            m.compare({}, Path("metering"))


if __name__ == "__main__":
    unittest.main()
