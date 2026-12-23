"""Guard against a green AP substituted for FD, missing alerts and stale state."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import afcs_pixels as check


def sample(case="roll", *, active=True, ack=False, failed=True):
    baseline = dict(afcs_faults=0, afcs_releases=0, afcs_release_blocked=0, ap_disc_events=2,
                    ap_disc_ack=2, ap_disc_cause=0, servos=1, ap_lamp=1, flight_director_mode=2,
                    heading_mode=1, vertical_mode=6, autopilot_has_power=1)
    log = dict(initial=baseline, case=case, repair_first=not failed and not ack)
    state = baseline.copy()
    p = dict(red=0, white=0, green=170, amber=0, ap=True, fd=False)
    if active:
        state["afcs_faults"] = check.FAULT[case]*int(failed)
        if case in check.STOPS:
            ctrl = case == "keypads"
            state.update(servos=0, ap_lamp=0, flight_director_mode=int(not ctrl),
                         autopilot_has_power=int(not (ctrl and failed)), ap_disc_events=3,
                         ap_disc_ack=2+int(ack), ap_disc_cause=0 if ack else 4,
                         ap_disc_age_s=0 if ack else 8, autopilot_disconnect=0)
            p.update(ap=False, green=0, fd=False)
            if not ack:
                p.update(red=290, white=93)
            elif not ctrl:
                p.update(fd=True, green=179)
    label = check.WORDS.get(state["afcs_faults"])
    mask = dict(red=658, ink=check.GLYPHS[label]) if label else dict(red=0, ink=[0]*4)
    return log, dict(before=state.copy(), after=state.copy(), ap_pixels=p, status_pixels=mask)


class TestAFCSDisplay(unittest.TestCase):
    def test_each_hard_failure_has_one_caption_and_independent_ack(self):
        for case in check.STOPS:
            for key, ack, failed in [("sustained", False, True), ("ack", True, True),
                                     ("restored", True, False), ("restored", False, False),
                                     ("ack_restored", True, False)]:
                with self.subTest(case=case, key=key, ack=ack):
                    log, item = sample(case, ack=ack, failed=failed)
                    check.verify_item(log, key, item)
                    item["before"]["afcs_faults"] ^= 1
                    with self.assertRaisesRegex(RuntimeError, "equipment mask"):
                        check.verify_item(log, key, item)

    def test_demand_must_drop_even_while_actual_servos_are_off(self):
        for key, bad in [("servos", 1), ("ap_lamp", 1), ("flight_director_mode", 2),
                         ("afcs_release_blocked", 1), ("ap_disc_ack", 3),
                         ("heading_mode", 0), ("vertical_mode", 3), ("autopilot_disconnect", 1)]:
            log, item = sample("ap_servos")
            item["after"][key] = bad
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                check.verify_item(log, "sustained", item)

    def test_acknowledgement_removes_only_the_ap_warning(self):
        log, item = sample("pitch", ack=True)
        check.verify_item(log, "ack", item)
        item["ap_pixels"].update(ap=True, fd=False)
        with self.assertRaisesRegex(RuntimeError, "missing FD"):
            check.verify_item(log, "ack", item)
        log, item = sample("pitch", ack=True)
        item["status_pixels"].update(red=0)
        with self.assertRaisesRegex(RuntimeError, "PTCH"):
            check.verify_item(log, "ack", item)

    def test_reject_wrong_component_even_when_four_letters_and_background_are_present(self):
        for label, ink in check.GLYPHS.items():
            for expected in check.GLYPHS:
                mark = dict(red=680, ink=list(ink))
                if label == expected:
                    check.require_status(mark, expected, "steady")
                else:
                    with self.assertRaises(RuntimeError):
                        check.require_status(mark, expected, "wrong fault")

    def test_no_unlabelled_red_box_or_stale_equipment_flag(self):
        check.require_status(dict(red=0, ink=[0]*4), None, "healthy")
        for ink, red in [([0]*4, 800), ([10, 10, 10, 0], 774), ([18]*4, 111)]:
            with self.assertRaises(RuntimeError):
                check.require_status(dict(red=red, ink=ink), "AFCS", "failed")
        with self.assertRaises(RuntimeError):
            check.require_status(dict(red=736, ink=[21]*4), None, "restored")


if __name__ == "__main__":
    unittest.main()
