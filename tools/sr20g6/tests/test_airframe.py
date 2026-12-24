"""Synthetic and optional installed-donor tests of the physical ACF conversion."""
import os
from math import atan2, degrees, radians, sin
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import airframe


class PhysicalModel(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.package = Path(folder.name)
        self.acf = self.package / "SR20_G6.acf"
        self.fixture = b"I\r\n1200 Version\r\nACF\r\n" + b"".join(
            f"P {key} 0\r\n".encode() for key in airframe.SETTINGS
        ) + b"P arbitrary/field arbitrary text\r\nP acf/_oilT_is_C 0\r\n"

    def converted(self, source, trial=airframe.DEFAULT_GEAR_TRIAL):
        self.acf.write_bytes(source)
        airframe.convert(self.package, trial)
        result = self.acf.read_bytes()
        airframe.convert(self.package, trial)
        self.assertEqual(result, self.acf.read_bytes())
        original = source.splitlines(keepends=True)
        updated = result.splitlines(keepends=True)
        self.assertEqual(len(original), len(updated))
        values = {}
        for before, after in zip(original, updated):
            parts = before.split(maxsplit=2)
            field = parts[1].decode() if parts and parts[0] == b"P" else ""
            if field in airframe.SETTINGS:
                self.assertEqual(after.split()[:2], parts[:2])
                self.assertEqual(before[len(before.rstrip()):], after[len(after.rstrip()):])
                values[field] = float(after.split()[2])
            else:
                self.assertEqual(before, after)
        self.assertEqual(values.keys(), airframe.SETTINGS.keys())
        return values

    def test_electric_pitch_trim_runs_two_units_between_stops(self):
        fields = self.converted(self.fixture)
        self.assertEqual(2. * fields["acf/_elev_trim_time"], 20.)

    def test_exterior_loads_for_alternator_torque(self):
        fields = self.converted(self.fixture)
        for key, amps in (("nav", 1.), ("land", 4.), ("strobe", 2.)):
            self.assertEqual(fields["acf/_esys_amperage/rel_lites_"+key], amps)

    def test_rolling_and_brake_fit_keep_the_braked_wheels(self):
        wheels = (b"P _gear/0/_gear_brakes 0\r\n"
                  b"P _gear/1/_gear_brakes 1\r\nP _gear/2/_gear_brakes 1\r\n")
        self.converted(self.fixture + wheels)
        self.assertTrue(self.acf.read_bytes().endswith(wheels))
        self.assertEqual(self.acf.read_bytes().count(b"P acf/_brake_co 0.550000000\r\n"), 1)
        self.assertEqual(self.acf.read_bytes().count(b"P acf/_roll_co 0.052000000\r\n"), 1)

    def test_strut_loads_scale_with_gross_weight(self):
        fields = self.converted(self.fixture)
        ratio = fields["acf/_m_max"] / 3600.
        for leg in (0, 1, 2):
            preload = fields[f"_gear/{leg}/_strut_preload_frc"]
            maximum = fields[f"_gear/{leg}/_strut_max_wgt_frc"]
            if leg:
                first = fields[f"_gear/{leg}/_strut_preload_def"]
                end = fields[f"_gear/{leg}/_strut_max_wgt_def"]
                rate = (maximum - preload) / (end - first)
                self.assertAlmostEqual(preload + rate * (.18 - first), 644.264343262 * ratio)
                self.assertAlmostEqual(preload, 644.264343262 * ratio)
            else:
                self.assertAlmostEqual(preload, 511.471282959 * ratio)
            self.assertAlmostEqual(maximum, (1274.582885742 if leg else 1050.834228516) * ratio)
            self.assertTrue(0 < preload < maximum)

    def test_main_damping_preserves_nose_damping_and_travel(self):
        retained = (b"P _gear/0/_damp 281.130035400\r\n"
                    b"P _gear/0/_strut_preload_def 0.119999997\r\n"
                    b"P _gear/0/_strut_max_wgt_def 0.239999995\r\n")
        fields = self.converted(self.fixture + retained, "C")
        for gear in (1, 2):
            prefix = f"_gear/{gear}/_"
            self.assertAlmostEqual(fields[prefix+"damp"], 342.)
            first = fields[prefix+"strut_preload_def"]
            end = fields[prefix+"strut_max_wgt_def"]
            self.assertEqual((first, end), (.13, .26))
            low = fields[prefix+"strut_preload_frc"]
            high = fields[prefix+"strut_max_wgt_frc"]
            self.assertLess(low / first, (high-low) / (end-first))
            critical = 2. * ((low / first) * (high / 32.174)) ** .5
            self.assertAlmostEqual(fields[prefix+"damp"] / critical, 2. ** -.5, delta=.001)
        self.assertTrue(self.acf.read_bytes().endswith(retained))

    def test_curve_trials_change_only_main_breakpoints_and_damping(self):
        base = self.converted(self.fixture, "A")
        for trial, knee, damping in [("A", .18, 290), ("B", .13, 290), ("C", .13, 342), ("D", .14, 290),
                                     ("E", .13, 290), ("F", .13, 545), ("G", .13, 193),
                                     ("H", .18, 275), ("I", .188561739, 290), ("J", .18, 466),
                                     ("K", .18, 771), ("L", .135409337, 466), ("M", .135, 510)]:
            values = self.converted(self.fixture, trial)
            changed = {key for key in values if values[key] != base[key]}
            self.assertLessEqual(changed, {f"_gear/{leg}/_{field}" for leg in (1, 2)
                                           for field in ("strut_preload_def", "strut_preload_frc", "damp")})
            for leg in (1, 2):
                prefix = f"_gear/{leg}/_"
                self.assertEqual(values[prefix+"damp"], damping)
                self.assertEqual(values[prefix+"strut_preload_def"], knee)
                low = values[prefix+"strut_preload_frc"]
                high = values[prefix+"strut_max_wgt_frc"]
                slope = (high-low)/(.26-knee)
                if trial in ("E", "F", "G"):
                    self.assertAlmostEqual(slope, low/knee, places=6)
                    self.assertAlmostEqual(high, 1274.582885742 * 3150/3600)
                else:
                    self.assertAlmostEqual(slope, airframe.MAIN_LOADED_RATE, places=6)

    def test_default_reproduces_caldwell_trial(self):
        self.acf.write_bytes(self.fixture)
        airframe.convert(self.package)
        default = self.acf.read_bytes()
        self.converted(self.fixture, "K")
        self.assertEqual(default, self.acf.read_bytes())
        for key, value in airframe.main_struts("K").items():
            self.assertEqual(airframe.SETTINGS[key], value)

    def test_damping_trials_keep_the_complete_static_curve(self):
        a = self.converted(self.fixture, "A")
        for trial, damping in [("H", 275.), ("J", 466.), ("K", 771.)]:
            with self.subTest(trial=trial):
                fields = self.converted(self.fixture, trial)
                self.assertEqual(fields, a | {"_gear/1/_damp": damping, "_gear/2/_damp": damping})

    def test_i_preserves_loaded_line_and_h_unload_threshold(self):
        h = self.converted(self.fixture, "H")
        trial = self.converted(self.fixture, "I")
        for leg in (1, 2):
            p = f"_gear/{leg}/_"
            def threshold(fields):
                return fields[p+"damp"] * fields[p+"strut_preload_def"] / fields[p+"strut_preload_frc"]
            self.assertAlmostEqual(threshold(trial), threshold(h), places=8)
            self.assertEqual(trial[p+"damp"], 290.)
            self.assertEqual(trial[p+"strut_max_wgt_frc"], h[p+"strut_max_wgt_frc"])

    def test_touchdown_trials_reduce_initial_load_and_retain_loaded_line(self):
        def coefficients(trial):
            fields = self.converted(self.fixture, trial)
            return tuple(fields["_gear/1/_" + key] for key in
                         ("strut_preload_def", "strut_preload_frc", "damp"))

        knee, force, damping = coefficients("K")
        rate = force / knee
        for letter in ("L", "M"):
            with self.subTest(trial=letter):
                x, f, c = coefficients(letter)
                self.assertLess(f / x, rate)
                self.assertLess(c, damping)
                self.assertAlmostEqual(f + (knee - x) * airframe.MAIN_LOADED_RATE, force)
                if letter == "L":
                    self.assertAlmostEqual(c * x / f, damping / rate, places=8)
                else:
                    self.assertGreater(c * x / f, damping / rate)
                    self.assertAlmostEqual(c, 2 * (f / x * airframe.MAIN_MAX_LBF / 32.174)**.5, delta=.5)

    def test_station_moments(self):
        fields = self.converted(self.fixture)
        self.assertEqual(fields["acf/_m_empty"], 2184)
        self.assertEqual(fields["acf/_m_max"], 3150)
        self.assertEqual(fields["acf/_m_fuel_max_tot"], 336)
        self.assertEqual(fields["acf/_fixed_max/2"], 130)
        for key, arm in (
            ("cgZ", 141.68), ("cgZ_fwd", 137.8), ("cgZ_aft", 148.1),
            ("fixed_ref/0,2", 143.5), ("fixed_ref/1,2", 180), ("fixed_ref/2,2", 208),
            ("tank_xyz/0,2", 154.9), ("tank_xyz/1,2", 154.9),
            ("tank_xyz_full/0,2", 154.9), ("tank_xyz_full/1,2", 154.9),
        ):
            self.assertAlmostEqual(139.5 + 12 * fields["acf/_" + key], arm)
        # An independent check on arm sign and the inch-to-foot conversion.
        moment = (2184 * fields["acf/_cgZ"] + 400 * fields["acf/_fixed_ref/0,2"]
                  + 230 * fields["acf/_fixed_ref/1,2"] + 336 * fields["acf/_tank_xyz/0,2"])
        self.assertAlmostEqual(139.5 + 12 * moment / 3150, 146.11921, places=5)

    def test_wheelbase_track_and_static_loads(self):
        # Uncompressed strut lengths in feet, forward and outboard angles in degrees.
        fields = self.converted(self.fixture)
        self.assertAlmostEqual(fields["acf/_roll_co"], .052)
        for i in (0, 1):
            self.assertAlmostEqual(fields[f"acf/_idle_rat/{i}"], 1.316)
        nose = fields["_gear/0/_gear_z"] - 3.280839920 * sin(radians(45))
        main = fields["_gear/1/_gear_z"]
        self.assertEqual(main, fields["_gear/2/_gear_z"])
        self.assertAlmostEqual(main - nose, 7.26)
        for wheel, side in ((1, -1), (2, 1)):
            x = fields[f"_gear/{wheel}/_gear_x"] + 3.200000048 * sin(radians(37 * side))
            self.assertAlmostEqual(x, side * 9.10 / 2)
        # Gross-weight CG limits and the representative 3,150 lb test load.
        for station, pounds in ((141.1, 538.74), (146.11921, 357.26), (148.1, 285.64)):
            cg = (station - 139.5) / 12
            self.assertAlmostEqual(3150 * (main - cg) / (main - nose), pounds, places=2)

    def test_controls(self):
        fields = self.converted(self.fixture)
        for control, direction, trim, sign, travel, authority in (
            ("elev", "up", "ptch", "up", 25, 17),
            ("elev", "dn", "ptch", "dn", 15, 10.5),
            ("ailn", "up", "roll", "lf", 12.5, 6),
            ("ailn", "dn", "roll", "rt", 12.5, 6),
            ("rudd", "lf", "hdng", "lf", 20, 0),
            ("rudd", "rt", "hdng", "rt", 20, 0),
        ):
            self.assertEqual(fields[f"acf/_{control}1_{direction}"], travel)
            self.assertAlmostEqual(fields[f"acf/_{trim}_acft_{sign}_trim_rat"] * travel, authority)
        self.assertEqual([fields[f"acf/_flap1_dn/{i}"] for i in (1, 2)], [16, 32])

    def test_stalling_angle_correction_sits_on_the_flapped_stations(self):
        fields = self.converted(self.fixture)
        self.assertEqual({key for key in fields if "/_slat1/" in key},
                         {f"_wing/{wing}/_slat1/{i}" for wing in (2, 3) for i in range(1, 6)})
        raw = self.acf.read_bytes()
        self.assertIn(b"P acf/_slat_EQ 1\r\n", raw)
        self.assertIn(b"P _wing/2/_slat1/1 1\r\n", raw)
        # Degrees of stalling angle given back at 50% and 100% flaps.
        back = [fields["acf/_slat1_inc"] * fields[f"acf/_slat1_dn/{i}"] / fields["acf/_slat1_dn_max_deg"]
                for i in (1, 2)]
        self.assertAlmostEqual(back[0], .98)
        self.assertAlmostEqual(back[1], 2.8)

    def test_inner_twist_preserves_mean_and_mirrors_the_other_side(self):
        fields = self.converted(self.fixture)
        # Approximate strip areas measured in X-Plane, one side in m².
        areas = [.80905, .77039, .73174, .69308, .65442, .61576, .31504]
        def angles(side):
            return [fields[f"_wing/{2+side}/_incidence/{i}"] for i in range(6)] + [
                fields[f"_wing/{4+side}/_incidence/0"]]
        left = angles(0)
        self.assertEqual(left, angles(1))
        self.assertAlmostEqual(sum(a*x for a, x in zip(areas, left))/sum(areas), 2., places=4)
        for root, tip in zip(left, left[1:]):
            self.assertAlmostEqual(root-tip, .2)
        self.assertGreater(left[-1], 1.)
        self.assertNotIn("_wing/4/_incidence/1", airframe.SETTINGS)

    def test_dihedral_and_hinge_areas(self):
        fields = self.converted(self.fixture)
        for i in range(2, 8):
            self.assertEqual(fields[f"_wing/{i}/_dihed_design"], 5.5)
        for i in (4, 6):
            x = fields[f"_wing/{i}/_part_x"]
            y = fields[f"_wing/{i}/_part_y"]
            self.assertEqual(fields[f"_wing/{i+1}/_part_x"], -x)
            self.assertEqual(fields[f"_wing/{i+1}/_part_y"], y)
            self.assertAlmostEqual(degrees(atan2(y + 1.29, abs(x))), 5.5)
        for i in (4, 5):
            self.assertEqual(fields[f"_wing/{i}/_flap1/0"], 0)
        # Integrate the linearly varying chord and control fraction with
        # Simpson's rule, including only stations carrying a control surface.
        for surface, root, tip, span, start, area in (
            ("ailn1", 3.7, 2.9, 5.6, 1 / 6, 4.37),
            ("flap1", 5, 3.6, 10.7, 1 / 6, 10.8),
            ("elev1", 2.6, 1.7, 12.8, 0, 7.73),
            ("rudd1", 4.4, 1.9, 6.2, 0, 5.26),
        ):
            r, t = (fields[f"acf/_{surface}_crat{end}"] for end in "RT")
            def chord(s):
                return (root + (tip - root) * s) * (r + (t - r) * s)
            total = span * (1 - start) * (chord(start) + 4 * chord((start + 1) / 2) + chord(1)) / 6
            self.assertAlmostEqual(total, area)

    def test_powerplant(self):
        fields = self.converted(self.fixture)
        self.assertEqual(fields["acf/_num_cylinders"], 4)
        self.assertEqual(fields["_engn/0/_power_max_limit"], 215)
        self.assertEqual(fields["acf/_power_max_limit"], 215)
        low, high = (fields["acf/_auto_omega_"+key] for key in ("idle", "open"))
        self.assertEqual((low, high), (2500, 2675))
        self.assertAlmostEqual((high-low)/(2700-low), .875)
        self.assertNotIn("acf/_auto_omega_fire", fields)
        self.assertAlmostEqual(fields["_blad/0/_semilen_SEG"] * 24, 74)
        self.assertAlmostEqual(fields["_prop/0/_min_pitch"], 6.5)
        self.assertAlmostEqual(fields["_prop/0/_max_pitch"], 23.1)
        self.assertAlmostEqual(fields["_prop/0/_max_pitch"] - fields["_prop/0/_min_pitch"], 16.6)
        for axis in ("y", "z"):
            self.assertEqual(fields["_blad/0/_part_" + axis], fields["_engn/0/_part_" + axis])
        self.assertEqual(fields["acf/_tks_cap_liter"], 0)
        self.assertEqual(fields["acf/_elec_fuelP"], 23)
        self.assertEqual(fields["acf/_max_CHT"], 465)
        self.assertEqual(fields["acf/_max_oilT"], 235)

    def test_specific_fuel_consumption_inputs(self):
        fields = self.converted(self.fixture)
        hp_per_gal = 215 / (6 * .954)
        self.assertEqual(fields["acf/_SFC_alt_lo_PRP"], 2000)
        self.assertAlmostEqual(fields["acf/_max_MP_limit"], 28.92)
        self.assertEqual(fields["acf/_SFC_alt_hi_PRP"], 12000)
        for row, expected in (("lo", 9), ("hi", 8.26)):
            self.assertAlmostEqual(fields[f"acf/_SFC_half_{row}_PRP"] * hp_per_gal * .5, expected)
        best = fields["acf/_SFC_full_lo_PRP"] * hp_per_gal
        self.assertAlmostEqual(best * .90, 15.8)
        self.assertAlmostEqual(fields["acf/_SFC_recip_rich_ratio"] * best, 20)
        self.assertAlmostEqual(fields["_body/0/_part_cd"], .103)

    def test_missing_duplicate_and_bad_records_are_rejected_before_write(self):
        for source in (
            self.fixture.replace(b"P acf/_m_max 0\r\n", b""),
            self.fixture + b"P acf/_m_max 0\n",
            self.fixture.replace(b"P acf/_m_max 0", b"P acf/_m_max invalid"),
        ):
            self.acf.write_bytes(source)
            with self.assertRaises(ValueError):
                airframe.convert(self.package)
            self.assertEqual(self.acf.read_bytes(), source)

    def test_hard_link_rejected(self):
        donor = self.package / "mock-source"
        donor.write_bytes(self.fixture)
        try:
            self.acf.hardlink_to(donor)
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaises(ValueError):
            airframe.convert(self.package)
        self.assertEqual(donor.read_bytes(), self.fixture)

    @unittest.skipUnless(os.environ.get("SR20_STOCK_ACF"), "Set SR20_STOCK_ACF to test a local donor")
    def test_installed_donor(self):
        source = Path(os.environ["SR20_STOCK_ACF"]).read_bytes()
        self.converted(source)
        donor = dict(line[2:].split(b" ", 1) for line in source.splitlines()
                     if line.startswith(b"P ") and line.count(b" ") >= 2)
        for field, value in {
            "acf/_oilT_is_C": 0, "acf/_auto_rpm_EQ": 1, "acf/_auto_omega_open": 2500,
            "acf/_auto_omega_idle": 2000, "acf/_RSC_mingov_ENGN": 2000,
            "acf/_auto_omega_fire": 2700, "_engn/0/_RSC_max_pwr_ENGN": 2700,
            "acf/_tank_rat/0": .5, "acf/_tank_rat/1": .5, "_gear/0/_gear_castors": 1,
            "_gear/0/_leg_len": 3.280839920, "_gear/0/_lonE": 45, "_gear/0/_latE": 0,
            "_gear/1/_leg_len": 3.200000048, "_gear/1/_lonE": 0, "_gear/1/_latE": -37,
            "_gear/2/_leg_len": 3.200000048, "_gear/2/_lonE": 0, "_gear/2/_latE": 37,
            "_prop/0/_num_blades": 3, "_prop/0/_prop_gear_rat": 1,
            "_blad/0/_incidence/7": 4.566350937, "_blad/0/_incidence/8": 2.049493790,
        }.items():
            self.assertAlmostEqual(float(donor[field.encode()]), value, msg=field)
        self.assertEqual(donor[b"_engn/0/_type"], b"RCP_INJ")


if __name__ == "__main__":
    unittest.main()
