"""Sensor ownership, failure propagation and offline visual checks."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import adahrs_card as card
import adahrs_pixels
import gps_pixels
import sensor_labels


class Panel:
    def __init__(self):
        self.api = self
        self.state = [0, 0]
        self.log = []

    def get_scalar(self, ref):
        return self.state[[card.EXTRA[k] for k in card.OPEN].index(ref)]

    def command(self, name, _delay):
        i = card.BREAKER.index(name.rsplit("/", 1)[1])
        self.log.append(i)
        self.state[i] = 1-self.state[i]


class Sensors(unittest.TestCase):
    def test_pull_cleans_up_in_reverse_order(self):
        panel = Panel()
        with self.assertRaisesRegex(RuntimeError, "lost popup"):
            with card.pull(panel, 1), card.pull(panel, 0):
                self.assertEqual(panel.state, [1, 1])
                raise RuntimeError("lost popup")
        self.assertEqual(panel.log, [1, 0, 0, 1])
        self.assertEqual(panel.state, [0, 0])

    def test_preexisting_breaker_never_touched(self):
        panel = Panel()
        panel.state[0] = 1
        with self.assertRaisesRegex(RuntimeError, "Pre-existing"):
            with card.pull(panel, 0):
                self.fail("Should not have opened breaker")
        self.assertEqual(panel.log, [])
        self.assertEqual(panel.state, [1, 0])

    def test_power_and_comparator_have_different_dependencies(self):
        s = dict(cb_adahrs1_open=1, cb_adahrs2_open=0, breakers_open=1, standby_showing=1,
                 standby_failed=0, ss_asi=0, ss_alt=0, ss_ahz=0, eis_failed_inputs=6,
                 eis_power_pct=-1, eis_map_inhg=12, mode=0, overlay=0, pilot_overlay=0,
                 eis_fuel_stage=0, backup=[0, 0], cb_adahrs1_amps=0., cb_adahrs2_amps=.38,
                 adc1=6, ahrs1=6, adc2=0, ahrs2=0, sensor_compare=31, adc_source=1, ahrs_source=2)
        self.assertFalse(card.check(s, (1, 0)))
        s.update(adc_source=2, eis_failed_inputs=0, eis_power_pct=3)
        self.assertFalse(card.check(s, (1, 0)))
        s["sensor_compare"] = 0
        with self.assertRaisesRegex(RuntimeError, "comparator"):
            card.check(s, (1, 0))

    def test_failed_adc_with_other_unit_off(self):
        s = dict(cb_adahrs1_open=0, cb_adahrs2_open=1, breakers_open=1, standby_showing=1,
                 standby_failed=0, ss_asi=0, ss_alt=0, ss_ahz=0, eis_failed_inputs=6,
                 eis_power_pct=-1, eis_map_inhg=12, mode=0, overlay=0, pilot_overlay=0,
                 eis_fuel_stage=0, backup=[0, 0], cb_adahrs1_amps=.38, cb_adahrs2_amps=0.,
                 adc1=6, ahrs1=0, adc2=6, ahrs2=6)
        self.assertEqual(card.check(s, (0, 1), ("adc1",)), {})
        s.update(adc2=0, ahrs2=0)
        self.assertEqual(set(card.check(s, (0, 1), ("adc1",))), {"adc2", "ahrs2"})
        s.update(eis_failed_inputs=0, eis_power_pct=3)
        with self.assertRaisesRegex(RuntimeError, "Air data"):
            card.check(s, (0, 1), ("adc1",))
        s.update(adc1=0, ahrs1=6, adc2=6, ahrs2=6)
        self.assertFalse(card.check(s, (0, 1), ("ahrs1",)))
        s["ss_asi"] = 6
        with self.assertRaisesRegex(RuntimeError, "Standby"):
            card.check(s, (0, 1), ("ahrs1",))


class Region:
    """Supply controlled histograms without any simulator images."""
    size = (1296, 759)

    def __init__(self):
        self.regions = {}

    def crop(self, box):
        self.box = box
        self.width = box[2]-box[0]
        self.height = box[3]-box[1]
        return self

    def getcolors(self, _limit):
        return self.regions.get(self.box, [(self.width*self.height, (0, 0, 0))])


class Pixels(unittest.TestCase):
    def test_blank_display_is_not_a_valid_recovery(self):
        blank = Region()
        self.assertEqual(len(adahrs_pixels.measure("returned", blank)), 4)
        with self.assertRaisesRegex(ValueError, "Dark"):
            gps_pixels.classify("mfd", blank)

    def test_failure_needs_amber_wording_and_red_background(self):
        panel = Region()
        for area in adahrs_pixels.FIELDS.values():
            n = (area[2]-area[0])*(area[3]-area[1])
            panel.regions[area] = [(n*9//10, (50, 0, 0)), (n//10, (255, 255, 0))]
        for x in (324, 558):
            panel.regions[(x, 664, x+9, 679)] = [(135, (255, 255, 255))]
        self.assertFalse(adahrs_pixels.measure("both_out", panel))
        self.assertEqual(len(adahrs_pixels.measure("lost_both_on_two", panel)), 4)
        panel.regions[adahrs_pixels.FIELDS["airspeed"]] = [(16000, (50, 0, 1))]
        self.assertEqual(len(adahrs_pixels.measure("both_out", panel)), 1)

    def test_dr_requires_both_letters_and_data_bar(self):
        for side, areas in gps_pixels.AREAS.items():
            screen = Region()
            x = 220 if side == "pfd" else 192
            screen.regions[x, 69, x+125, 111] = [(380, (255, 255, 255))]
            self.assertFalse(gps_pixels.classify(side, screen)[0])
            for key, box in areas.items():
                screen.regions[box] = [(500 if key == "leg" else 40, (245, 220, 10))]
                if key != "leg":
                    with self.assertRaisesRegex(ValueError, "Ambiguous"):
                        gps_pixels.classify(side, screen)
            self.assertTrue(gps_pixels.classify(side, screen)[0])

    def test_sensor_row_requires_one_native_highlight_per_pair(self):
        screen = Region()
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            sensor_labels.highlights(screen)
        for x in (324, 636):
            screen.regions[x, 664, x+9, 679] = [(130, (255, 255, 255))]
        self.assertEqual(sensor_labels.highlights(screen), (1, 2))
        screen.regions[402, 664, 411, 679] = [(130, (255, 255, 255))]
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            sensor_labels.highlights(screen)

    def test_temperature_requires_both_captions_and_valid_boxes(self):
        screen = Region()
        self.assertEqual(len(sensor_labels.temperature(screen, False)), 2)
        for x in (165, 246):
            screen.regions[x, 644, x+73, 658] = [(159, (255, 255, 255))]
        self.assertFalse(sensor_labels.temperature(screen, False))
        self.assertEqual(len(sensor_labels.temperature(screen, True)), 2)
        for n, x in enumerate((165, 246)):
            screen.regions[x, 644, x+73, 658] = [(810, (51, 0, 0)), (90, (220, 210, 0))]
            self.assertEqual(len(sensor_labels.temperature(screen, True)), 1-n)
        self.assertEqual(len(sensor_labels.temperature(screen, False)), 2)

    def test_comparators_are_not_empty_rectangles(self):
        screen = Region()
        self.assertFalse(sensor_labels.check(screen, (1, 1), False, False))
        self.assertEqual(len(sensor_labels.check(screen, (1, 1), True, True)), 5)
        for x, y in sensor_labels.POSITIONS.values():
            sensor_labels.counts(screen, x, y, 38)
            screen.regions[screen.box] = [(365, (240, 240, 240))]
        self.assertEqual(len(sensor_labels.check(screen, (1, 1), True, True)), 5)
        for histogram in screen.regions.values():
            histogram.append((58, (88, 93, 88)))
        self.assertFalse(sensor_labels.check(screen, (1, 1), True, True))
        self.assertEqual(len(sensor_labels.check(screen, (1, 1), False, False)), 5)
        for k, v in sensor_labels.POSITIONS.items():
            if k in ("IAS", "HDG"):
                sensor_labels.counts(screen, *v, 38)
                screen.regions[screen.box][0] = (365, (243, 234, 0))
        self.assertEqual(len(sensor_labels.check(screen, (1, 1), True, True)), 2)

    def test_integrity_requires_text_and_the_correct_background(self):
        screen = Region()
        self.assertTrue(gps_pixels.integrity(screen, "none"))
        self.assertFalse(gps_pixels.integrity(screen, "lost"))
        screen.regions[screen.box] = [(760, (240, 228, 0)), (135, (40, 35, 18))]
        self.assertTrue(gps_pixels.integrity(screen, "lost"))
        self.assertFalse(gps_pixels.integrity(screen, "recovered"))
        screen.regions[screen.box] = [(1000, (20, 20, 20)), (165, (245, 235, 230))]
        self.assertTrue(gps_pixels.integrity(screen, "recovered"))

    def test_position_loss_and_preexisting_servos(self):
        normal = dict(heading_mode=2, nav_status=2, gpss_status=0, roll_status=0, roll_reference=-7,
                      servos=1, vertical_mode=6, alt_status=2, gps_reversions=3, gps_revert_blocked=1)
        roll = dict(normal, heading_mode=0, nav_status=0, roll_status=2, roll_reference=0, gps_reversions=4)
        meta = dict(before=normal, after=normal)
        self.assertFalse(gps_pixels.reversion(meta, normal, "gps1_failure", True))
        self.assertTrue(gps_pixels.reversion(meta, normal, "gps1_failure", False))
        meta.update(before=roll, after=roll)
        self.assertFalse(gps_pixels.reversion(meta, normal, "dual_gps_failure", True))
        self.assertFalse(gps_pixels.reversion(meta, normal, "after_repair", False))
        for name in ("servos", "alt_status", "roll_status", "gps_reversions", "gps_revert_blocked"):
            meta["after"] = dict(roll, **{name: 0})
            self.assertTrue(gps_pixels.reversion(meta, normal, "dual_gps_failure", True), name)

    def test_estimates_independent_of_route_readbacks(self):
        s = dict(gps1_failed=6, gps2_failed=6, gps_sources=0, gps_id="KLAX",
                 gps_has_dme=1, fuel_range_nm=-1, fuel_economy=-1, fuel_endurance_hr=2.)
        self.assertFalse(gps_pixels.check_edge("loss", s, 0))
        s["fuel_endurance_hr"] = -1
        self.assertEqual(len(gps_pixels.check_edge("loss", s, 0)), 1)
        s.update(gps2_failed=0, gps_sources=2, fuel_endurance_hr=2.)
        self.assertEqual(len(gps_pixels.check_edge("one", s, 2)), 2)
        s.update(gps_solution=0, fault_gps1=0, fault_gps2=0, cas_message_active=1, source=2)
        self.assertFalse(gps_pixels.check_edge("native", s, 2))
        self.assertTrue(gps_pixels.check_edge("native", dict(s, gps_reversions=1), 2))
        self.assertFalse(gps_pixels.check_edge("native", dict(s, gps_reversions=1, cas_message_active=9), 2))
        self.assertTrue(gps_pixels.check_edge("practice", s, 2, field=True))
        s.update(gps_solution=2, gps1_failed=0, fault_gps1=1, fuel_economy=12, fuel_range_nm=234)
        self.assertFalse(gps_pixels.check_edge("practice", s, 2, field=True))
        self.assertTrue(gps_pixels.check_edge("native", s, 2))
