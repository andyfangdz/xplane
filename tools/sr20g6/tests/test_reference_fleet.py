import io
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_fleet as ref


def synthetic():
    d = {k: [0.] * 210 for k in ref.HEADER}
    for i in range(210):
        d["AltMSL"][i] = 850. + 8 * max(0, i-90)
        d["E1 RPM"][i] = (1100 if i < 70 else 2660) + i / 10
        d["E1 FFlow"][i] = 2.5 if i < 70 else 18.9
        speed = max(0, min(90, (i-70)*5))
        d["Longitude"][i] = d["Longitude"][i-1] + speed/216150.
    return d


class Fleet(unittest.TestCase):
    def test_warm_power_bins_exclude_short_and_frozen_spans(self):
        d = synthetic()
        d["E1 OilT"] = [175.]*210
        gs = ref.ground(d["Latitude"], d["Longitude"])
        self.assertFalse(ref.static_windows(d, gs))
        d["E1 FFlow"] = [2.5+i/200 for i in range(210)]
        for cyl in range(1, 5):
            d[f"E1 CHT{cyl}"] = [277.+10*cyl]*210
        bins = ref.static_windows(d, gs)
        self.assertEqual(list(bins), [1100])
        self.assertEqual(bins[1100][0]["cht_f"], 302)
        summary = ref.summarize([ref.observe(d)])["static"]
        self.assertEqual(summary[1100]["files"], 1)
        self.assertEqual(summary[1000]["windows"], 0)
        d["E1 OilT"][5:] = [130.]*205
        self.assertFalse(ref.static_windows(d, gs))

    def test_archive_and_channels(self):
        self.assertEqual(len(set(ref.MEMBERS)), 30)
        self.assertTrue(all(p.startswith("CAFUC2/normal_data/SR20G6/") for p in ref.MEMBERS))
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CAFUC2.zip"
            p.write_bytes(b"wrong")
            with self.assertRaises(ValueError):
                list(ref.flights(p))
        with self.assertRaises(ValueError):
            ref.read(io.StringIO(",".join([*ref.HEADER, "label"])+"\n"))
        with self.assertRaises(ValueError):
            ref.read(io.StringIO(",".join(ref.HEADER)+"\n"+",".join(["NaN"]*22)+"\n"))

    def test_ground_crossing_and_power(self):
        self.assertEqual(list(ref.spans([True, True, False, True, True, True], 3)), [(3, 6)])
        d = synthetic()
        s = ref.observe(d)
        self.assertTrue(s["quality"]["taxi_check"])
        self.assertEqual(len(s["departure"]), 1)
        self.assertAlmostEqual(s["departure"][0]["rpm"], 2668.25)
        self.assertEqual(s["departure"][0]["gph"], 18.9)
        d["AltMSL"] = [850.] * 210
        self.assertFalse(ref.observe(d)["departure"])
        self.assertFalse(ref.summarize([s])["parked"]["windows"])

    def test_reject_filled_values_and_short_stops(self):
        d = synthetic()
        d["E1 RPM"][70:] = [2660.] * 140
        self.assertFalse(ref.observe(d)["departure"])
        for i in range(5):
            d["E1 RPM"][i] = 1550 + i
            d["E1 FFlow"][i] = 4.3 + .01*i
        self.assertFalse(ref.observe(d)["parked"])
        d["E1 RPM"][5] = 1560.
        d["E1 FFlow"][5] = 4.4
        self.assertEqual(len(ref.observe(d)["parked"]), 1)

    def test_equal_weight_per_file_and_rejections(self):
        case = ref.observe(synthetic())
        others = [dict(case, departure=[dict(rpm=2600.)]*8),
                  dict(case, departure=[dict(rpm=500.)],
                       quality=dict(case["quality"], frozen=.55)),
                  dict(case, departure=[dict(rpm=200.)],
                       quality=dict(case["quality"], taxi_check=False))]
        # Keep one channel to isolate the weighting calculation.
        case["departure"] = [dict(rpm=2700.)]
        s = ref.summarize([case, *others])
        self.assertEqual(s["usable"], 2)
        self.assertEqual(s["departure"]["windows"], 9)
        self.assertEqual(s["departure"]["rpm"]["median"], 2650)
        self.assertNotIn("Latitude", str(s))

    def test_turn_check_wraps_and_reports_disagreement(self):
        s = ref.bank_check([352, 356, 0, 4, 8], [2.]*5, [100.]*5)
        self.assertTrue(19. < s["expected"] < 21.)
        self.assertEqual(s["observed"], 2.)
        self.assertIsNone(ref.bank_check([180]*8, [0]*8, [85]*8))
