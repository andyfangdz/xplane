"""Separate native altitude recapture from the loss of air-data modes."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_adc as adc
import air_sensors as air


class Boundaries(unittest.TestCase):
    @staticmethod
    def crossing():
        good = dict(adc1=0, adc2=0, adc_source=1, servos=1, heading_mode=1, flight_director_mode=2,
                    vertical_mode=6, altitude_hold_armed=0, alt_status=2, pitch_status=0,
                    altitude_dial_ft=6000, altitude_hold_ft=6000, altitude_ft_pilot=6003,
                    time=10, fpm=-23, phase="initial")
        loss = dict(good, adc1=6, vertical_mode=3, pitch_status=2, altitude_hold_armed=1, alt_status=1,
                    altitude_ft_pilot=6002.5, phase="loss", time=12)
        alternate = dict(loss, adc_source=2, phase="reselected", altitude_ft_pilot=6001, time=15)
        repair = dict(alternate, adc1=0, phase="repair", time=17)
        capture = dict(good, adc_source=2, phase="repair", altitude_ft_pilot=6000.3, fpm=-17, time=18)
        final = dict(capture, adc_source=1, phase="paused", fpm=1, time=20)
        return dict(case="adc1", initial=good, trace=[good, loss, alternate, repair, capture, final],
                    commands=[air.b.d.PFD, air.b.key(air.b.PILOT, 4)],
                    captures=dict(loss={"before": loss}, healthy_again={"before": final}))

    def test_only_the_armed_crossing_after_repair_qualifies(self):
        sample = self.crossing()
        self.assertEqual(air.check_recapture(sample)["captured"], 6000.3)
        for i, bad in (
            (0, dict(altitude_dial_ft=6100)), (1, dict(fpm=1)), (1, dict(altitude_ft_pilot=6000)),
            (1, dict(altitude_hold_armed=0)), (2, dict(adc_source=1)), (2, dict(vertical_mode=6)),
            (2, dict(alt_status=2)), (3, dict(adc1=6)), (3, dict(heading_mode=0)), (3, dict(adc2=6)),
            (4, dict(servos=0)), (4, dict(altitude_ft_pilot=6020)), (4, dict(altitude_dial_ft=6300)),
            (4, dict(altitude_hold_ft=6010)), (5, dict(vertical_mode=3)), (5, dict(adc1=6)),
        ):
            trial = deepcopy(sample)
            trial["trace"][i].update(bad)
            with self.subTest(index=i, bad=bad), self.assertRaises(RuntimeError):
                air.check_recapture(trial)
        sample["commands"].append(adc.KEYS["alt"])
        with self.assertRaises(RuntimeError):
            air.check_recapture(sample)

    def test_target_restores_only_the_known_selection_after_an_exception(self):
        s = dict.fromkeys((*air.CLEAN, "replay"), 0)
        s.update({k: 1 for k in air.SELECTED})
        s.update(altitude_hold_ft=6000., altitude_dial_ft=6000., pa_ft=6000.,
                 servos=1, heading_status=2, alt_status=2, vertical_mode=6, heading_mode=1)
        for external in (False, True):
            saved = {"dial": 6000., air.t.PAUSED: 1, "replay": 0}
            c = Mock(refs=dict(altitude_dial_ft="dial", replay="replay"), log={})
            c.args.case = "adc1"
            c.read.return_value = s
            c.api.get_scalar.side_effect = saved.__getitem__
            c.api.set_dataref.side_effect = saved.__setitem__
            with patch.object(air, "verify_aircraft"), self.assertRaises(RuntimeError):
                with air.separated_target(c):
                    self.assertEqual(saved["dial"], 7000)
                    if external:
                        saved["dial"] = 7100
                    raise RuntimeError("capture failed")
            self.assertEqual(saved["dial"], 7100 if external else 6000)
            self.assertEqual(c.api.set_dataref.call_count, 1 if external else 2)

    def test_mode_observations_require_correct_sensor_ownership(self):
        s = self.crossing()["trace"][1]
        s.update(phase="response", **{f"line_{k}": 0 for k in range(adc.cas.LINES)})
        healthy = dict(s, time=15)
        trial = dict(source="primary", captures={"loss": {"after": s}, "result": {"before": healthy}},
                     trace=[dict(s, time=x) for x in range(12, 15)])
        s["ap_disc_cause"] = 0
        for row in trial["trace"]+[healthy]:
            row["ap_disc_cause"] = 0
        self.assertEqual(adc.summarize(trial)["vert"], [3])
        for field, value in (("ap_disc_cause", 2), ("adc_source", 2), ("adc1", 0),
                             ("adc2", 6), ("servos", 0), ("heading_mode", 2), ("flight_director_mode", 1)):
            bad = deepcopy(trial)
            bad["trace"][1][field] = value
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                adc.summarize(bad)


if __name__ == "__main__":
    unittest.main()
