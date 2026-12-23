"""Synthetic records only. Never add unredacted aircraft recordings here."""
import io
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reference_garmin as g


def export(rows, device="SYNTHETIC_ID", mode="NORMAL"):
    # Deliberately unlike the original layout. Bind by unique field and unit.
    keys = sorted(g.COLUMNS)
    extra = [f"unused{i}" for i in range(80-len(keys))]
    units = [g.COLUMNS[k][1] for k in keys] + [""]*len(extra)
    lines = [f'#airframe_info, Product="GIFD", airframe_name="Cirrus SR20", mode={mode}, '
             f'log_version="1.03", log_content_version="1.02", system_id="{device}", ',
             ",".join(units), ",".join(keys+extra)]
    for i, sample in enumerate(rows):
        r = dict(date="2025-05-20", clock=f"10:11:{i:02}", offset="-04:00", fix="3D",
                 kias=0, gs_kt=0, rpm=740, baro=29.92126, ind_ft=230, oil_f=172, gph=2,
                 map_inhg=12)
        r.update(sample)
        lines.append(",".join([str(r.get(g.COLUMNS[k][0], "")) for k in keys]+[""]*len(extra)))
    return ("\r\n".join(lines)+"\r\n").encode()


def packed(files):
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


class Garmin(unittest.TestCase):
    def test_screen_and_group(self):
        raw = export([{}]*10)
        nested = packed({"copy.csv": raw, "empty.csv": b"", "other.csv": export([{}]*10, "SECOND")})
        with TemporaryDirectory() as tmp:
            p = Path(tmp).resolve()
            (p/"private_name.csv").write_bytes(raw)
            (p/"recordings.zip").write_bytes(packed({
                "sub/sub.zip": nested, "__MACOSX/._raw.csv": b"junk",
                "config.csv": export([{}]*10, mode="CONFIG"),
                "extra.csv": export([{}]*11),
            }))
            j = g.analyze([p])
            self.assertEqual(sorted(f.name for f in p.iterdir()), ["private_name.csv", "recordings.zip"])
        self.assertEqual(j["counts"], dict(csv=6, empty=1, non_normal=1, duplicate_files=1))
        self.assertEqual(j["records_by_folder_and_device"][1], {1: 4, 2: 1})
        self.assertEqual(j["devices"][1]["counts"]["seconds"], 11)
        self.assertEqual(j["devices"][1]["counts"]["overlap"], 10)
        self.assertEqual(j["devices"][2]["counts"]["seconds"], 10)
        self.assertEqual(j["devices"][1]["phases"]["warm_idle"]["rpm"], dict(n=1, median=740.))
        for secret in ("SYNTHETIC_ID", "SECOND", "2025", "private_name", "10:11", str(p)):
            self.assertNotIn(secret, json.dumps(j, allow_nan=False))

    def test_reject_schema(self):
        text = export([{}])
        for wrong in (text.replace(b"SR20", b"SR22"), text.replace(b"deg F", b"deg C"),
                      text.replace(b"E1 MAP", b"E1 RPM"), text.replace(b"1.03", b"9.99")):
            with self.assertRaises(ValueError):
                g.header(wrong)

    def test_continuity(self):
        data = export([{}, {"fix": "NoSoln"}, {}, {"clock": "10:11:02"},
                       {"offset": "bad"}, {"gph": "inf"}, {}, {}, {"clock": "10:11:12"}])
        _, _, index, body = g.header(data+b"unfinished")
        counts = g.Counter()
        x = list(g.decode(body, index, g.Seconds(), counts))
        self.assertEqual([len(s) for s in g.continuous(x)], [1, 1, 3, 1])
        self.assertEqual(list(g.holds(x)), [])
        for k in ["overlap", "incomplete", "no_time", "no_3d", "clock_breaks"]:
            self.assertEqual(counts[k], 1, k)
        self.assertAlmostEqual(x[0]["pa_ft"], 230)
        self.assertTrue(math.isnan(x[2]["gph"]))
        self.assertNotIn("gph", g.point(x))
        self.assertNotIn("t", g.point(x))
        self.assertEqual(g.midnight(b"2023-12-31", b"-05:00")+86400,
                         g.midnight(b"2024-01-01", b"+00:00")+18000)

    def test_roll(self):
        x = [dict(t=i, rpm=v, gs_kt=i*2, gph=i+2, map_inhg=mp)
             for i, (mp, v) in enumerate(zip([15, 20, 23, 24, 26, 28, 29, 29],
                                              [1200, 1860, 2200, 2550, 2430, 2450, 2670, 2680]))]
        s = g.advance(x)
        self.assertEqual([s[k] for k in ("dip", "rise_s", "to_high_s", "flow_2400")],
                         [120, 4, 3, 5])
        with self.assertRaises(ValueError):
            g.roll_change(x)
        with self.assertRaises(ValueError):
            g.advance(x[:3]+x[4:])
        self.assertNotIn("start_s", s)
        x[4]["map_inhg"] = 21
        with self.assertRaises(ValueError):
            g.advance(x)

    def test_contiguous_departure_with_missing_flow(self):
        changes = [{}, {"rpm": 1500}]*7
        for i, (mp, rpm) in enumerate(zip([20, 22, 24, 26, 28, 29], [1750, 2110, 2450, 2400, 2650, 2660])):
            changes.append(dict(rpm=rpm, map_inhg=mp, gs_kt=i*4, kias=i*4))
        changes += [dict(rpm=2660, map_inhg=29, gs_kt=v, kias=v, gph=0 if v == 58 else 19.)
                    for v in range(52, 90, 2)]
        data = export([dict(r, oat_c=22) for r in changes])
        _, _, index, body = g.header(data)
        c = g.Counter()
        rows = list(g.decode(body, index, g.Seconds(), c))
        events = dict(g.events(rows, c))
        self.assertEqual(events["advance_22"]["dip"], 50)
        self.assertEqual(events["departure_22"]["rpm"], 2660)
        self.assertNotIn("gph", events["departure_22"])
        self.assertEqual(c["nonpositive_flow_at_power"], 1)
        rows[17]["new_run"] = True
        self.assertFalse(any(x for run in g.continuous(rows) for x in g.events(run, c)))

    def test_dwell_uses_one_matched_pair(self):
        real = dict(gs_kt=6, rise_s=3, start_rpm=2200, to_high_s=5, dip=88)
        regular = dict(real, start_rpm=2400, to_high_s=3, dip=10)
        held = dict(regular, gs_kt=6.1, to_high_s=5, dip=120)
        far = dict(real, gs_kt=7)
        cases = [[far, far], [regular, held]]
        result = g.dwell_comparison(real, cases)
        self.assertEqual(result["absolute_error_change_dip"], 32-78)
        self.assertEqual(result["absolute_error_change_to_high_s"], -2)
        self.assertEqual(g.dwell_comparison(real, cases, rpm=True)["continuous_dip"], 88)
        self.assertEqual(g.dwell_comparison(dict(real, dip=10), cases)["held_dip"], 120)
        for bad in (dict(held, gs_kt=9.1), dict(held, rise_s=5)):
            self.assertIsNone(g.dwell_comparison(real, [[regular, bad]]))
        self.assertIsNone(g.dwell_comparison(real, []))

    def test_dwell_pair_integrity(self):
        zero = dict(version=138, acf="trial", script_sha256="a", takeoff_sha256="b",
                    weight_lb=2600, ramp_s=6, start_kt=0, detent_hold_s=0)
        two = dict(zero, detent_hold_s=2)

        def fake(card):
            return dict(offsets=25, data=dict(dip=dict(median=card["detent_hold_s"]*50)))

        with patch.object(g, "simulated", fake):
            self.assertEqual(g.dwell_pairs([two, zero]), [[{"dip": 0}, {"dip": 100}]])
            for bad in ([zero], [zero, zero], [two, zero, two], [zero, dict(two, acf="other")],
                        [zero, dict(two, weight_lb=3150)], [two, dict(zero, start_kt=9)],
                        [zero, dict(two, takeoff_sha256="c")]):
                with self.assertRaises(ValueError):
                    g.dwell_pairs(bad)
        with patch.object(g, "simulated", return_value={"offsets": 24}):
            with self.assertRaises(ValueError):
                g.dwell_pairs([zero, two])

    def test_peak_temperature_requires_four_channels(self):
        rows = [dict(cht1_f=340, cht2_f=350, cht3_f=355, cht4_f=320),
                dict(cht1_f=348, cht2_f=360, cht3_f=334, cht4_f=321)]
        self.assertEqual(g.point(rows)["cht_max_f"], 357.5)
        self.assertEqual(g.point(rows)["cht_spread_f"], 37.)
        rows[1]["cht4_f"] = math.nan
        self.assertNotIn("cht_max_f", g.point(rows))
        self.assertNotIn("cht_spread_f", g.point(rows))

    def test_longest_steady_hold_per_file(self):
        rows = [dict(new_run=i in (0, 19), rpm=2500, map_inhg=22.3, gs_kt=145, kias=130,
                     bank=3, pa_ft=6000, fpm=80, gph=11 if i < 19 else 12) for i in range(34)]
        holds = dict(g.holds(rows))
        self.assertEqual(holds["cruise_6000"]["gph"], 11)
        self.assertFalse(list(g.holds(rows[:14])))

    def test_reject_nested_archive_limit(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp).resolve()
            nested = packed({"again.zip": packed({"more.csv": export([{}])})})
            (p/"outer.zip").write_bytes(packed({"first.zip": nested}))
            with self.assertRaises(ValueError):
                g.analyze([p])
