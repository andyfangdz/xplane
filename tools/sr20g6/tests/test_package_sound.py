"""The aircraft's sound file hands the engine to the plugin and keeps the rest."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import package

ATTACHMENT = """BEGIN_SOUND_ATTACHMENT
\tEVENT_NAME {name}
\tPARAM_DREF_IDX 0
\tEVENT_START_COND {start}
{end}END_SOUND_ATTACHMENT
"""


def attachment(name, start="a > 1", end="\tEVENT_END_COND a < 1\n"):
    return ATTACHMENT.format(name=name, start=start, end=end)


class EngineSound(unittest.TestCase):
    def setUp(self):
        self.events = {name: attachment(f"/sr22/engines/{name}") for name in package.ENGINE_EVENTS}
        self.others = [attachment("/sr22/engines/engine_fire"), attachment("/sr22/alerts/stall_warn"),
                       attachment("/sr22/equipment/starter"), attachment("/sr22/environment/airflow")]

    def test_engine_events_wait_for_the_plugin(self):
        out = package.hand_over_engine("".join([*self.events.values(), *self.others]))
        self.assertTrue(out.endswith("".join(self.others)))
        blocks = out.split("BEGIN_SOUND_ATTACHMENT\n")[1:8]
        for name, block in zip(package.ENGINE_EVENTS, blocks):
            self.assertEqual(block.count(f"\tEVENT_START_COND {package.SOUND_ACTIVE} == 0\n"), 1, name)
            self.assertIn("\tEVENT_START_COND a > 1\n", block)
            sustained = name in ("engine", "engine_int")
            self.assertEqual("EVENT_AUTO_END_FROM_START_COND" in block, sustained)
            self.assertEqual("EVENT_END_COND" in block, not sustained)

    def test_two_start_conditions_gain_one(self):
        two = self.events | {"starter": attachment("/sr22/engines/starter", "a == 1\n\tEVENT_START_COND b == 1", "")}
        self.assertEqual(package.hand_over_engine("".join(two.values())).count("sound_active == 0"), 7)

    def test_an_unknown_donor_is_refused(self):
        self.events.pop("load")
        with self.assertRaises(ValueError):
            package.hand_over_engine("".join(self.events.values()))


if __name__ == "__main__":
    unittest.main()
