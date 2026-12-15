"""Physical configuration of the Perspective+ IO-390 SR20. See airframe.md."""

from math import cos, radians, sin
from pathlib import Path


ORIGIN_FS = 139.5  # inches aft of the POH datum at the model origin
EMPTY_LB = 2184
EMPTY_FS = 141.68
FUEL_LB = 56 * 6
RATED_HP = 215


def arm_ft(fs_in: float) -> float:
    return (fs_in - ORIGIN_FS) / 12


# AMM 6-00 p. 3 dimensions are axle-to-axle. The ACF specifies the tops
# of the struts. Positive longitudinal extension angles project forward.
WHEELBASE_FT = 7.26
TRACK_FT = 9.10
NOSE_MOUNT_Z_FT = -3.346456528 + 0.040 / 0.3048
NOSE_AXLE_Z_FT = NOSE_MOUNT_Z_FT - 3.280839920 * sin(radians(45))
MAIN_AXLE_Z_FT = NOSE_AXLE_Z_FT + WHEELBASE_FT
MAIN_MOUNT_X_FT = TRACK_FT / 2 - 3.200000048 * sin(radians(37))


# POH 5-31..32 ISA at 2,000 ft/90% as the best-power BSFC proxy.
BEST_POWER_SFC = 15.8 * 6 / (0.90 * RATED_HP)
# At published mass flow, measured shaft power was 60.24/63.08% and
# 63.46/66.06%. Correct the lean BSFC map, retaining full-rich delivery.
LEAN_BSFC = 0.954


def control_geometry():
    """Match AMM 6-00 areas using the active trapezoids on the stock wing."""
    angle = radians(5.5)
    geometry = {f"_wing/{i}/_dihed_design": 5.5 for i in range(2, 8)}
    for i, distance in ((4, 10.7), (6, 10.7 + 5.6)):
        for wing, side in ((i, -1), (i + 1, 1)):
            geometry[f"_wing/{wing}/_part_x"] = side * distance * cos(angle)
            geometry[f"_wing/{wing}/_part_y"] = -1.29 + distance * sin(angle)

    # Five of six stations per panel gives spans 8.92 and 4.67 ft.
    # The extra flap segment on the outboard panel would add 0.93 ft.
    geometry["_wing/4/_flap1/0"] = geometry["_wing/5/_flap1/0"] = 0
    flap_panel = 10.7 * 5 / 6 * ((5 - 1.4 / 6) + 3.6) / 2
    aileron_panel = 5.6 * 5 / 6 * ((3.7 - 0.8 / 6) + 2.9) / 2
    for end in ("R", "T"):
        geometry["acf/_flap1_crat" + end] = 10.80 / flap_panel
        geometry["acf/_ailn1_crat" + end] = 4.37 / aileron_panel
        geometry["acf/_elev1_crat" + end] = 7.73 / (12.8 * (2.6 + 1.7) / 2)
    # Preserve rudder taper. Integrate chord times ratio, both linear in span.
    rudder_area = 6.2 / 6 * (4.4 * (2 * .28 + .34) + 1.9 * (.28 + 2 * .34))
    geometry["acf/_rudd1_cratR"] = .28 * 5.26 / rudder_area
    geometry["acf/_rudd1_cratT"] = .34 * 5.26 / rudder_area
    return geometry


SETTINGS = {
    # Measured 6,000 ft/2,600 lb drag sweep. See validation.md.
    "_body/0/_part_cd": 0.103,
    "acf/_m_empty": EMPTY_LB,
    "acf/_m_max": 3150,
    "acf/_m_fuel_max_tot": FUEL_LB,
    "acf/_cgZ": arm_ft(EMPTY_FS),
    "acf/_cgZ_fwd": arm_ft(137.8),
    "acf/_cgZ_aft": arm_ft(148.1),
    "acf/_fixed_ref/0,2": arm_ft(143.5),
    "acf/_fixed_ref/1,2": arm_ft(180),
    "acf/_fixed_ref/2,2": arm_ft(208),
    "acf/_fixed_max/2": 130,
    **{
        f"acf/_tank_xyz{suffix}/{side},2": arm_ft(154.9)
        for suffix in ("", "_full")
        for side in (0, 1)
    },
    # FAA TCDS A00009CH §I. Positive magnitudes on both sides of center.
    "acf/_ailn1_dn": 12.5,
    "acf/_ailn1_up": 12.5,
    "acf/_elev1_up": 25,
    "acf/_elev1_dn": 15,
    "acf/_rudd1_lf": 20,
    "acf/_rudd1_rt": 20,
    "acf/_flap1_dn/1": 16,
    "acf/_flap1_dn/2": 32,
    # Flap lift and the stalling angle are set apart (airframe.md, "Flap lift").
    # The lift gives the planform's increment at 16 and 32 degrees. X-Plane
    # lowers the stalling angle of a flapped wing by about 4 degrees at full
    # flap. The handbook stall speeds need most of it back, and the only native
    # control for it is a slat. The SR20 has none: this one has no drag, no
    # moving part and only the flapped stations. More than 2.8 degrees lowered
    # the break further but dropped a wing in three of eight stalls (stalls.md).
    "acf/_flap1_cl": 0.70,
    "acf/_slat_EQ": 1,
    "acf/_slat1_inc": 2.8,
    "acf/_slat1_dn_max_deg": 10,
    "acf/_slat1_dn/1": 3.5,
    "acf/_slat1_dn/2": 10,
    **{f"_wing/{wing}/_slat1/{station}": 1 for wing in (2, 3) for station in range(1, 6)},
    # With handbook engine power the donor's 0.048 left the 3,150 lb climbs at
    # 2,000 ft 17 fpm (50%) and 55 fpm (100%) above the tables. See matrix.md.
    "acf/_flap1_cd": 0.0585,
    **control_geometry(),
    "acf/_ptch_acft_up_trim_rat": 17 / 25,
    "acf/_ptch_acft_dn_trim_rat": 10.5 / 15,
    "acf/_roll_acft_lf_trim_rat": 6 / 12.5,
    "acf/_roll_acft_rt_trim_rat": 6 / 12.5,
    "acf/_hdng_acft_lf_trim_rat": 0,
    "acf/_hdng_acft_rt_trim_rat": 0,
    "acf/_num_cylinders": 4,
    "acf/_power_max_limit": RATED_HP,
    "_engn/0/_power_max_limit": RATED_HP,
    # Use the measured 4,000 ft WOT pressure ratio (25.2 / 26.078).
    # Preserve the separate placarded MP gauge limits.
    "acf/_max_MP_limit": 28.92,
    # Preserve the donor's working governor range for the native fallback.
    "acf/_RSC_idlespeed_ENGN": 725,
    "acf/_idle_rat/0": 1.326,
    "acf/_idle_rat/1": 1.326,
    "acf/_SFC_alt_lo_PRP": 2000,
    "acf/_SFC_alt_hi_PRP": 12000,
    "acf/_SFC_half_lo_PRP": LEAN_BSFC * 9 * 6 / (0.50 * RATED_HP),
    "acf/_SFC_half_hi_PRP": LEAN_BSFC * (7.9 + 0.6 * (8.5 - 7.9)) * 6 / (0.50 * RATED_HP),
    "acf/_SFC_full_lo_PRP": LEAN_BSFC * BEST_POWER_SFC,
    "acf/_SFC_full_hi_PRP": LEAN_BSFC * BEST_POWER_SFC,
    # Relative to the best-power curve. Separate the injector's excess
    # consumption from the native rich-mixture power penalty (sr20g6-core power.rs).
    "acf/_SFC_recip_rich_ratio": 20 * 6 / (RATED_HP * BEST_POWER_SFC),
    "_blad/0/_semilen_SEG": 37 / 12,
    # Effective X-Plane blade datum. Retain the 16.6 degree Hartzell stroke.
    "_prop/0/_min_pitch": 6.5,
    "_prop/0/_max_pitch": 23.1,
    # Preserve the design advance ratio and therefore the host blade twist.
    "_prop/0/_des_kts_acf": 165 * 74 / 78,
    # Align the native disc and the uncompressed wheel centers to the exterior.
    "_engn/0/_part_y": 0.4265,
    "_engn/0/_part_z": -6.65,
    "_blad/0/_part_y": 0.4265,
    "_blad/0/_part_z": -6.65,
    "_gear/0/_gear_z": NOSE_MOUNT_Z_FT,
    "_gear/1/_gear_x": -MAIN_MOUNT_X_FT,
    "_gear/2/_gear_x": MAIN_MOUNT_X_FT,
    "_gear/1/_gear_z": MAIN_AXLE_Z_FT,
    "_gear/2/_gear_z": MAIN_AXLE_Z_FT,
    "_gear/0/_tire_psi": 32.5,
    "_gear/1/_tire_psi": 62.5,
    "_gear/2/_tire_psi": 62.5,
    # Paved, dry rolling coefficient (textbook 0.02 to 0.05 for hard
    # surfaces; 0.03 is also the stock trainer's value). The earlier 0.074
    # stood in for excess static thrust, now removed by the plugin's
    # propeller installation loss (sr20g6_core::installation).
    "acf/_roll_co": 0.03,
    # Static brake coefficient: holds the full-power run-up on a cold day.
    # The plugin lowers it while rolling (sr20g6_core::braking::Authority).
    "acf/_brake_co": 0.55,
    # Electric pitch trim, stop to stop: AMM 22-10 GFC 700 troubleshooting
    # gives 20 +/- 3 s each way (donor SR22: 10 s).
    "acf/_elev_trim_time": 20.0,
    "acf/_max_CHT": 465,
    "acf/_max_oilT": 235,
    "acf/_nom_oilP": 75,
    "acf/_elec_fuelP": 23,
    "acf/_tks_cap_liter": 0,
}


def convert(package: Path) -> None:
    """Change only the named physical fields on an isolated SR20_G6.acf."""
    path = package / "SR20_G6.acf"
    if path.is_symlink() or path.stat().st_nlink > 1:
        raise ValueError("The aircraft file must be an independent copy")
    lines = path.read_bytes().splitlines(keepends=True)
    remaining = {key.encode("ascii"): value for key, value in SETTINGS.items()}
    seen = set()
    for i, line in enumerate(lines):
        if not line.startswith(b"P "):
            continue
        key, _, old = line[2:].partition(b" ")
        if key in seen:
            raise ValueError(f"Duplicate airframe field {key!r}")
        if key in remaining:
            value = remaining.pop(key)
            seen.add(key)
            old = old.strip()
            float(old)  # Reject truncated records before rewriting the package.
            integer = (key in (b"acf/_num_cylinders", b"acf/_slat_EQ")
                       or key.endswith(b"/_flap1/0") or b"/_slat1/" in key)
            formatted = str(value) if integer else f"{value:.9f}"
            start = line.index(old, len(key) + 3)
            lines[i] = line[:start] + formatted.encode("ascii") + line[start + len(old):]
    if remaining:
        raise ValueError(f"Missing airframe fields: {sorted(remaining)}")
    path.write_bytes(b"".join(lines))
