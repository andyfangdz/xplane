"""The comparison uses one preset at each loading regardless of field."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rotation_trial as trial


class Trial(unittest.TestCase):
    acf = "Aircraft/SR20 G6 Field Trials/q138u/SR20_G6.acf"

    def test_variant_wrapper_never_changes_the_standard_start(self):
        for case in trial.CASES:
            args = trial.inputs(*case)
            weight = case[2]
            cue = trial.takeoff.pilot_settings(weight, "later", "whole")["rotate_kias"]
            self.assertEqual(float(args[args.index("--rotate-kias")+1]), cue+1.)
            self.assertEqual(float(args[args.index("--climb-pitch")+1]), 6. if weight == 3150 else 7.6)
            if case[1] != "17":
                self.assertEqual(args[0], "takeoff.py")
                continue
            self.assertEqual(args[0], "rotation_trial.py")
            args.extend(["--port", "8097", "--out", "unused", "--acf", self.acf, "--version", "138"])

            def check():
                self.assertEqual(trial.takeoff.RUNWAYS["KSLC"][0], "17")
                return 2

            with patch.object(sys, "argv", args), patch.object(trial.takeoff, "main", side_effect=check):
                self.assertEqual(trial.main(), 2)
            self.assertEqual(trial.takeoff.RUNWAYS["KSLC"][0], "16L")

    def test_reject_missing_variant_and_moved_cue(self):
        pilot = trial.takeoff.pilot_settings(3150, "later", "whole")
        card = dict(request=trial.takeoff.request(self.acf, 30., trial.alternate.QNH, "KSLC"),
                    pilot=dict(pilot, rotate_kias=72.), field="KSLC", weight_lb=3150,
                    requested_oat_c=30., status="diagnostic_only", pilot_variant=True)
        before = deepcopy(card)
        trial.check_conditions(card, *trial.CASES[1], self.acf)
        self.assertEqual(before, card)
        for change in [dict(pilot_variant=False), dict(pilot=pilot), dict(weight_lb=2600),
                       dict(status="within_tolerance_pending_log_review")]:
            with self.assertRaises(ValueError):
                trial.check_conditions(card | change, *trial.CASES[1], self.acf)
