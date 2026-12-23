"""Offline checks of local section lift changes, without copying vendor data into tests."""
import hashlib
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import polars


def fixture():
    rows = [b"I", b"1110 Version", *[b"0"]*17, b"1"]
    rows.append(b" ".join([b"1 .1 .2 -15 15 10 1.6 1.5 .1 1.4 .7", *[b"0"]*14]))
    rows.append(b"alpha cl cd cm:")
    angles = [*range(-180, -20), *(i/10 for i in range(-200, 201)), *range(21, 181)]
    for a in angles:
        lift = .2+.1*a if -10 <= a <= 10 else 1.5 if a == 15 else .7
        rows.append(b"%6.1f %8.5f  0.01000 -0.04000" % (a, lift))
    return b"\r\n".join(rows)+b"\r\n"


class PolarTest(unittest.TestCase):
    def check_tables(self, original, changed, reduction, advance):
        before, after = (b.splitlines(keepends=True) for b in (original, changed))
        self.assertEqual(before[:20], after[:20])
        self.assertEqual(len(before), len(after))
        for idx in range(20, len(before), 723):
            initial, final = (list(map(float, r[idx].split())) for r in (before, after))
            for n in set(range(25)) - {4, 5, 6, 7, 8, 10}:
                self.assertEqual(initial[n], final[n])
            self.assertEqual(before[idx+1], after[idx+1])
            self.assertAlmostEqual(final[4], initial[4]-advance)
            self.assertAlmostEqual(final[7], initial[7]*(1-reduction), delta=5.1e-6)
            values = {}
            for j in range(idx+2, idx+723):
                old, new = before[j].split(), after[j].split()
                alpha, cl = map(float, new[:2])
                values[alpha] = cl
                self.assertEqual(new[:1]+new[2:], old[:1]+old[2:])
                if not 7 < alpha < 30:
                    self.assertEqual(before[j], after[j])
            self.assertEqual(len(values), 721)
            self.assertEqual(max(values, key=values.get), final[4])
            self.assertEqual(values[final[4]], final[7])
            self.assertAlmostEqual(values[20], final[7]-final[8]-final[10], places=5)
            for start, end, sign in ((7, final[4], 1), (final[4], 20, -1)):
                data = [sign*v for a,v in values.items() if start <= a <= end]
                self.assertEqual(data, sorted(data))

    def test_no_lift_cliff_at_first_post_peak_sample(self):
        lines = polars._patch(fixture(), .075, .8).splitlines()
        fields = list(map(float, lines[20].split()))
        lift = {float(row.split()[0]): float(row.split()[1]) for row in lines[22:]}
        peak = fields[4]
        self.assertLess(lift[peak] - lift[round(peak+.1, 1)], .005)
        self.assertEqual(fields[8], 0.)
        self.assertAlmostEqual(lift[20.], .7*.925, places=5)
        self.assertAlmostEqual(lift[17.1], fields[7]-fields[10]*.5**fields[9], places=5)

    def test_aileron_inherits_standard_peak_and_cuff_stall_delay(self):
        src = fixture()
        base = polars._patch(src, .075, .8).splitlines()
        outer = polars._patch(src, .075, .8, aileron=True).splitlines()
        b, a = (list(map(float, lines[20].split())) for lines in (base, outer))
        self.assertAlmostEqual(a[4] - b[4], 4.)
        self.assertEqual(a[7], b[7])
        self.assertEqual(a[8], 0.)
        self.assertAlmostEqual(a[10], a[7]*.05, places=5)
        for x, y in zip(base[22:], outer[22:], strict=True):
            alpha = float(x.split()[0])
            if alpha <= 8 or alpha >= 30:
                self.assertEqual(x, y)
            self.assertEqual(x.split()[2:], y.split()[2:])
        values = {float(r.split()[0]): float(r.split()[1]) for r in outer[22:]}
        self.assertEqual(max(values, key=values.get), a[4])
        self.assertAlmostEqual(values[20.], a[7]-a[10], places=5)
        post = [v for k, v in values.items() if a[4] <= k <= 30]
        self.assertEqual(sorted(post, reverse=True), post)

    def test_grid_and_bounds(self):
        source = fixture()
        changed = polars._patch(source, .095, .9)
        self.check_tables(source, changed, .095, .9)
        self.assertEqual(source.count(b"\r\n"), changed.count(b"\r\n"))
        for cut, advance in ((-.1, 1.), (.5, 1.), (.1, .32), (.1, 3.), (.1, float("nan"))):
            with self.assertRaises(ValueError):
                polars._patch(source, cut, advance)
        with self.assertRaises(ValueError):
            polars._patch(source.replace(b"1110", b"1200"), .1, 1.)
        with self.assertRaises(ValueError):
            polars._references(b"P _wing/2/_afl_file_1 invalid.afl\n")

    def test_unknown_source_rejected(self):
        with TemporaryDirectory() as temp:
            xp = Path(temp)
            (xp / "Airfoils").mkdir()
            (xp / "Airfoils" / polars.STANDARD).write_bytes(fixture())
            with self.assertRaisesRegex(ValueError, "Unrecognized"):
                polars.derive(xp)

    @unittest.skipUnless(os.getenv("SR20_STOCK_ACF"), "Set SR20_STOCK_ACF for real AFL checks")
    def test_donor_stage_and_library(self):
        acf = Path(os.environ["SR20_STOCK_ACF"])
        xp = acf.parents[3]
        donor = acf.read_bytes()
        for cut, advance in ((.03, 1.2), (.065, .7), (.10, 1.), (.11, 0.)):
            data = polars.derive(xp, reduction=cut, advance_deg=advance)
            for src, local in polars.LOCAL.items():
                new = data["Airfoils/" + local]
                old = (xp / "Airfoils" / src).read_bytes()
                self.check_tables(old, new, cut, advance)
                for oldline, newline in zip(old.splitlines(), new.splitlines(), strict=True):
                    if len(oldline.split()) == 4 and oldline != newline:
                        self.assertLessEqual(float(newline.split()[1]), float(oldline.split()[1]))
        with TemporaryDirectory() as temp:
            stage = Path(temp)
            local_acf = stage / "SR20_G6.acf"
            local_acf.write_bytes(donor)
            hashes = polars.convert(xp, stage, reduction=cut, advance_deg=advance)
            patched = local_acf.read_bytes()
            for wing in (4, 5):
                prefix = f"P _wing/{wing}/_afl_file_2 ".encode()
                local = prefix + polars.AILERON.encode()
                self.assertEqual(patched.count(local), 1)
                patched = patched.replace(local, prefix + polars.LOCAL[polars.STANDARD].encode())
            self.assertEqual((stage/"Airfoils"/polars.AILERON).read_bytes(), data["Airfoils/"+polars.AILERON])
            for src, local in polars.LOCAL.items():
                self.assertEqual(patched.count(local.encode()), 10 if src == polars.STANDARD else 8)
                patched = patched.replace(local.encode(), src.encode())
                self.assertEqual((stage / "Airfoils" / local).read_bytes(), data["Airfoils/" + local])
            self.assertEqual(donor, patched)
            self.assertEqual(acf.read_bytes(), donor)
            self.assertEqual(hashes, {p: hashlib.sha256((xp/p).read_bytes()).hexdigest()
                                      for p in polars.SOURCES})


if __name__ == "__main__":
    unittest.main()
