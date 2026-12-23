"""An extended main-wheel return on departure can also fire the impact recorder."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import touchdown_frames as loads


INIT = "I/FLT: Init dat_p0 type:'runway_start' apt:KSLC rwy:16L final_distance:0"
AIR = "I/FLT: Init dat_p0 type:'lle_air_start'"
IMPACT = ("[SR20 impact] t=80.02 vy=-0.6 peak_g=1.2 offset=0.1 "
          "peak_gear_N=3000 frames=11 max_gap=0.1")
FRAMES = "[SR20 touchdown] 0 " + " ".join(
    f"{i/10:.1f},{1.2 if i == 1 else 1.1},3000,-0.1,1" for i in range(11))
RETURN = [IMPACT+" detail=1", FRAMES]


class TakeoffImpact(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root/"Log.txt"
        self.departure = self.root/"0001-run"/"takeoff.json"
        self.departure.parent.mkdir()
        self.arrival = self.root/"0002-land"/"landing.json"
        self.arrival.parent.mkdir()
        self.arrival.write_text("{}")
        self.rows = [dict(time=t, wheels=down, gear_left=down, gear_right=0,
                          gear_y_n=3000*down, wheels_off=count, brake_phase=0)
                     for t, down, count in ((79.90, 1, 9), (79.96, 0, 10), (80., 1, 10),
                                            (80.07, 1, 10), (81.04, 1, 10), (81.11, 0, 11))]
        self.card = dict(field="KSLC", request=dict(data=dict(runway_start=dict(
            airport_id="KSLC", runway="16L"))), trace=self.rows,
            status="rejected", rejections=["wheel recontact"],
            frame_review=dict(departures=2, failures=["frame wheel recontact"]))
        self.departure.write_text(json.dumps(self.card))
        self.lines = [INIT, INIT, *RETURN, AIR, IMPACT.replace("80.02", "35.02")]
        self.log.write_text("\n".join(self.lines))

    def test_mixed_session_keeps_return_separate_from_landing(self):
        with self.assertRaises(ValueError):
            loads.records(self.root)
        extra = {}
        result = loads.records(self.root, True, takeoff_impacts=extra)
        self.assertEqual(list(result), ["0002-land"])
        self.assertEqual(result["0002-land"]["t"], 35.02)
        event, = extra["0001-run"]
        self.assertEqual(event["preceding_departures"], 1)
        self.assertEqual(len(event["trace"]), 11)
        self.assertEqual(event["t"], 80.02)

    def test_unconfirmed_or_displaced_impact_still_fails(self):
        for change in (dict(status="passed"), dict(rejections=[]),
                       dict(frame_review=dict(departures=3, failures=["frame wheel recontact"])),
                       dict(frame_review=dict(departures=2, failures=[])), dict(field="KEWR"),
                       dict(trace=self.rows[:-1])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.departure.write_text(json.dumps(self.card | change))
                loads.records(self.root, True, takeoff_impacts={})
        for i, change in ((2, dict(gear_y_n=0)), (2, dict(gear_left=0)),
                          (1, dict(wheels=1)), (3, dict(time=80.3)), (-1, dict(wheels=1))):
            with self.subTest(i=i, change=change), self.assertRaises(ValueError):
                card = deepcopy(self.card)
                card["trace"][i].update(change)
                self.departure.write_text(json.dumps(card))
                loads.records(self.root, True, takeoff_impacts={})

    def test_order_duplicates_clock_and_detail(self):
        for lines in (self.lines[1:], [INIT]+self.lines, [INIT, *RETURN, *self.lines[1:]],
                      [INIT, INIT, *RETURN, *self.lines[2:]],
                      [INIT, INIT, IMPACT, *self.lines[4:]],
                      [INIT, INIT.replace("16L", "16R"), *self.lines[2:]],
                      [INIT, INIT, RETURN[0].replace("80.02", "80.20"), *self.lines[3:]]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                self.log.write_text("\n".join(lines))
                loads.records(self.root, True, takeoff_impacts={})
