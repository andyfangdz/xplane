"""Review of simulated GMA power and pilot selection. No radio calls."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audio_card as a  # noqa: E402


def trace():
    before = dict.fromkeys(a.REFS, 0)
    before.update(version=138, active=1, running=[0], battery=[1, 1], electrics_ready=1,
                  audio_powered=1, direct=0, blocked=0, avionics=1, mic=6, com_auto=1, com1=1, com2=1,
                  com1_power=1, com2_power=1, com1_frequency_hz=12230, com2_frequency_hz=12000)
    samples = {"before": before}
    for name, (avx, panel, com) in a.STEPS.items():
        s = dict(before, avionics=avx, cb_audio_open=panel, cb_com1_open=com, breakers_open=panel+com,
                 audio_powered=avx and not panel, marker=panel*6, fail_com1=com*6)
        s.update(a.SETUP)
        if not s["audio_powered"]:
            s.update(a.DIRECT)
            s["direct"] = 1
        else:
            s.update(lamp_com2=1, lamp_mic2=1, lamp_nav2=1)
        samples[name] = s
    samples["restored"] = before.copy()
    return dict(samples=samples, version=138)


class AudioPanel(unittest.TestCase):
    def test_cold_failsafe(self):
        self.assertEqual(a.review(trace()), [])
        self.assertFalse(set(a.SELECTIONS.values()) & (set(a.QUIET.values()) | set(a.RADIO.values())))

    def test_must_return_to_selected_radio_and_respect_com_breaker(self):
        j = trace()
        j["samples"]["both_out"]["fail_com1"] = 0
        j["samples"]["panel_back"].update(a.DIRECT)
        self.assertEqual(a.review(j), ["both_out radio failure", "panel_back pilot selection"])

    def test_mic_and_receiver_selection_are_independent_checks(self):
        for name in ("panel_out", "radio_back", "avionics_off"):
            for key in ("mic", "com1", "com2", "nav2"):
                j = trace()
                j["samples"][name][key] = a.SETUP[key]
                self.assertEqual(a.review(j), [f"{name} pilot selection"])

    def test_reject_wrong_aircraft_transmission_frequency_and_motion(self):
        for ref in [*a.QUIET, "version", "speed", "com1_frequency_hz", "com2_power",
                    "electrics_interruptions", "cb_com1_open", "paused"]:
            j = trace()
            j["samples"]["panel_out"][ref] += 1
            with self.assertRaises(ValueError):
                a.review(j)

    def test_no_stale_panel_lamps(self):
        j = trace()
        j["samples"]["avionics_off"]["lamp_mic1"] = 1
        j["samples"]["panel_back"]["lamp_mic2"] = 0
        self.assertEqual(a.review(j), ["panel_back powered panel lamps", "avionics_off dark panel lamps"])

    def test_stale_bypass_indication(self):
        j = trace()
        j["samples"]["panel_back"]["direct"] = 1
        self.assertEqual(a.review(j), ["panel_back pilot selection ownership"])


if __name__ == "__main__":
    unittest.main()
