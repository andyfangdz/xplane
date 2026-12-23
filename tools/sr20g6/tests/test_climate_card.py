import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import climate_card as card


def example():
    row = dict.fromkeys(card.PARKED, 0.)
    row.update(ground=1, running=1, version=138, brake=1., ready=1, active=1,
               fan=3, ac1=28, ac2=28, main1=28, request=1, cabin_controller=1,
               cabin_blower=3, cabin_outlet=2, cabin_defrost_open=1, cabin_floor_open=1,
               cabin_recirc_available=1, cabin_recirc=1, cabin_ac=1,
               cb_cabin_air_amps=.1, cb_cabin_fan_amps=9.6, cb_ac_cond_amps=11., cb_ac_compr_amps=3.,
               brightness=.75, vent_split_lamp=.75, vent_recirc_lamp=.75, vent_ac_lamp=.75)
    return row


class ClimateCard(unittest.TestCase):
    def test_dimmer_and_exclusive_routes(self):
        target = next(s for s in card.STEPS if s[0] == "maximum")
        row = example()
        card.check(row, target)
        for k, v in (("cabin_recirc", 0), ("vent_recirc_lamp", 1), ("cabin_floor_open", 0),
                     ("vent_defrost_lamp", .75), ("vent_split_lamp", 0), ("hot_air_ratio", .31),
                     ("version", 137), ("speed", 2), ("brightness", math.nan), ("active", 0),
                     ("request", 0), ("paused", 1), ("external", 1), ("ac1", 0)):
            with self.subTest(key=k), self.assertRaises(ValueError):
                card.check(dict(row, **{k: v}), target)

    def test_failed_compressor_drops_both_cooling_loads_only(self):
        target = next(s for s in card.STEPS if s[0] == "compressor")
        row = dict(example(), cb_ac_compr_open=1, breakers_open=1, hvac=6, cb_ac_compr_amps=0.,
                   cb_ac_cond_amps=0., cabin_recirc_available=0, cabin_recirc=0, cabin_ac=0,
                   vent_recirc_lamp=0, vent_ac_lamp=0, ac2=26., cb_cabin_fan_amps=9.6*26/28)
        card.check(row, target)
        for k, v in (("cb_ac_cond_amps", 10.), ("cabin_blower", 0), ("cb_cabin_fan_amps", 0.),
                     ("cb_cabin_air_open", 1), ("cabin_ac", 1), ("cabin_recirc", 1)):
            with self.subTest(key=k), self.assertRaises(ValueError):
                card.check(dict(row, **{k: v}), target)

    def test_reject_invalid_prior_selections(self):
        for k, v in (("fan", .5), ("fan", 0), ("mix", math.nan), ("cabin_controller", 0),
                     ("cabin_recirc", -1), ("cabin_outlet", 5)):
            with self.subTest(key=k), self.assertRaises(ValueError):
                card.panel_check(dict(example(), **{k: v}))


if __name__ == "__main__":
    unittest.main()
