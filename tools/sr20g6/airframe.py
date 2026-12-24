"""Physical configuration of the Perspective+ IO-390 SR20. See airframe.md."""

from math import cos, radians, sin, sqrt
from pathlib import Path


ORIGIN_FS = 139.5  # inches aft of the POH datum at the model origin
EMPTY_LB = 2184
MAX_LB = 3150
EMPTY_FS = 141.68
FUEL_LB = 56 * 6
RATED_HP = 215


def arm_ft(fs_in: float) -> float:
    return (fs_in - ORIGIN_FS) / 12


# AMM 6-00 p. 3 dimensions are axle-to-axle. The main axle station is a fit
# to the AMM station diagram, good to about 1.5 in (airframe.md, "Landing gear").
# The ACF specifies the tops of the struts. Positive longitudinal extension
# angles project forward.
WHEELBASE_FT = 7.26
TRACK_FT = 9.10
MAIN_AXLE_Z_FT = arm_ft(156.0)
NOSE_AXLE_Z_FT = MAIN_AXLE_Z_FT - WHEELBASE_FT
NOSE_MOUNT_Z_FT = NOSE_AXLE_Z_FT + 3.280839920 * sin(radians(45))
# Center of the drawn propeller blades (SR22_exterior.obj, hub Y 1.33 m,
# blade sockets Z -2.57204 m) in ACF coordinates.
PROP_Y_FT = 0.4265
PROP_Z_FT = -7.2902
MAIN_MOUNT_X_FT = TRACK_FT / 2 - 3.200000048 * sin(radians(37))


# Retain the load split of the 3,600 lb donor
# at equal fractions of maximum gross weight. Use fixed reference values
# so a second conversion never scales the forces a second time.
STRUT_LOAD_RATIO = MAX_LB / 3600.
# A through D move the breakpoint along the same loaded line. E through G
# approximate each composite leaf leg with one rate to the same reference
# load and deflection. Only the effective damping changes across E/F/G.
MAIN_TRAVEL_FT = .26
MAIN_MAX_LBF = 1274.582885742 * STRUT_LOAD_RATIO
MAIN_KNEE_FT = .18
MAIN_KNEE_LBF = 644.264343262 * STRUT_LOAD_RATIO
MAIN_DAMPING = 290.
TRIAL_H_DAMPING = 275.
MAIN_LOADED_RATE = (MAIN_MAX_LBF - MAIN_KNEE_LBF) / (MAIN_TRAVEL_FT - MAIN_KNEE_FT)
MAIN_INITIAL_RATE = MAIN_KNEE_LBF / MAIN_KNEE_FT
LINEAR_RATE = MAIN_MAX_LBF / MAIN_TRAVEL_FT
LINEAR_CRITICAL = 2. * sqrt(LINEAR_RATE * MAIN_MAX_LBF / 32.174)


def matched_knee(damping, reference_damping):
    """Keep the reference extension threshold c/k and the loaded spring line."""
    initial_rate = MAIN_INITIAL_RATE * (damping / reference_damping)
    # Calculate the force in main_struts from the serialized knee.
    return round((MAIN_LOADED_RATE * MAIN_TRAVEL_FT - MAIN_MAX_LBF)
                 / (MAIN_LOADED_RATE - initial_rate), 9)


def initial_damping(knee, ratio):
    """Size one main damper at the initial slope and reference mass in slugs."""
    force = MAIN_MAX_LBF - MAIN_LOADED_RATE * (MAIN_TRAVEL_FT - knee)
    return round(ratio * 2. * sqrt((force / knee) * MAIN_MAX_LBF / 32.174))


J_DAMPING = initial_damping(MAIN_KNEE_FT, 1. / sqrt(2.))
K_DAMPING = round(LINEAR_CRITICAL)
DEFAULT_GEAR_TRIAL = "K"
GEAR_TRIALS = {
    "A": (MAIN_KNEE_FT, MAIN_DAMPING),
    "B": (.13, MAIN_DAMPING), "C": (.13, initial_damping(.13, 1. / sqrt(2.))),
    "D": (.14, MAIN_DAMPING),
    "E": (.13, MAIN_DAMPING), "F": (.13, round(LINEAR_CRITICAL / sqrt(2.))),
    "G": (.13, round(LINEAR_CRITICAL * .25)),
    # H keeps the A spring at every load. A smaller viscous term leaves
    # support during droop instead of clipping the reaction early.
    "H": (MAIN_KNEE_FT, TRIAL_H_DAMPING),
    "I": (matched_knee(MAIN_DAMPING, TRIAL_H_DAMPING), MAIN_DAMPING),
    # J: use the same damping ratio as C with the reference spring.
    "J": (MAIN_KNEE_FT, J_DAMPING),
    # K uses the rate from zero to full reference travel to size the
    # damper, retaining both original spring segments.
    "K": (MAIN_KNEE_FT, K_DAMPING),
    # Reduce both contributions to the initial compression load. Keeping
    # c/k unchanged preserves the zero crossing on the same extension.
    "L": (matched_knee(J_DAMPING, K_DAMPING), J_DAMPING),
    # Midway between B and D with critical damping on the first segment.
    "M": (.135, initial_damping(.135, 1.)),
}


def main_struts(trial):
    knee, damping = GEAR_TRIALS[trial]
    rate = LINEAR_RATE if trial in ("E", "F", "G") else MAIN_LOADED_RATE
    force = MAIN_MAX_LBF - rate * (MAIN_TRAVEL_FT - knee)
    values = dict(damp=damping, strut_preload_def=knee, strut_preload_frc=force,
                  strut_max_wgt_def=MAIN_TRAVEL_FT, strut_max_wgt_frc=MAIN_MAX_LBF)
    return {f"_gear/{leg}/_{field}": value for leg in (1, 2) for field, value in values.items()}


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

    # Replace the flat inboard incidence plateau with a symmetric taper.
    # Six inner strips and the first middle strip had the same incidence.
    # Keep their area-weighted mean at 2 degrees. See stalls.md.
    areas = [10.7/6 * (5. - 1.4*(i+.5)/6) for i in range(6)]
    areas.append(5.6/6 * (3.7 - .8/12))
    center = sum(i*a for i, a in enumerate(areas)) / sum(areas)
    for i in range(7):
        angle_deg = 2. + .2*(center - i)
        for wing in ((2, 3) if i < 6 else (4, 5)):
            geometry[f"_wing/{wing}/_incidence/{i % 6}"] = angle_deg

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
    "acf/_m_max": MAX_LB,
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
    # The native lever sweeps 2500 to 2700 linearly. Select full
    # throttle at the Field linkage's 7/8 travel even with both
    # overrides released. Identical idle and open values jammed
    # the native throttle in an earlier trial.
    "acf/_auto_omega_idle": 2500,
    "acf/_auto_omega_open": 2675,
    "acf/_RSC_idlespeed_ENGN": 725,
    # Same mechanical stop for both schedules. Recheck the lightest
    # checklist load as well as the hot, lights-on idle (airframe.md).
    "acf/_idle_rat/0": 1.316,
    "acf/_idle_rat/1": 1.316,
    # Engine shaft load and the electrical network use the same 28 V
    # estimates for each switched pair. Breaker ratings are not currents.
    "acf/_esys_amperage/rel_lites_land": 4.0,
    "acf/_esys_amperage/rel_lites_nav": 1.0,
    "acf/_esys_amperage/rel_lites_strobe": 2.0,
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
    "_engn/0/_part_y": PROP_Y_FT,
    "_engn/0/_part_z": PROP_Z_FT,
    "_blad/0/_part_y": PROP_Y_FT,
    "_blad/0/_part_z": PROP_Z_FT,
    "_gear/0/_gear_z": NOSE_MOUNT_Z_FT,
    "_gear/1/_gear_x": -MAIN_MOUNT_X_FT,
    "_gear/2/_gear_x": MAIN_MOUNT_X_FT,
    "_gear/1/_gear_z": MAIN_AXLE_Z_FT,
    "_gear/2/_gear_z": MAIN_AXLE_Z_FT,
    "_gear/0/_strut_preload_frc": 511.471282959 * STRUT_LOAD_RATIO,
    "_gear/0/_strut_max_wgt_frc": 1050.834228516 * STRUT_LOAD_RATIO,
    **main_struts(DEFAULT_GEAR_TRIAL),
    "_gear/0/_tire_psi": 32.5,
    "_gear/1/_tire_psi": 62.5,
    "_gear/2/_tire_psi": 62.5,
    # Paved dry roll, fitted with the 1.33 flap drag coefficients. The
    # propeller installation loss and the strut geometry stay independent.
    "acf/_roll_co": 0.052,
    # Static brake coefficient: holds the full-power run-up on a cold day.
    # The plugin lowers it while rolling (sr20g6_core::braking::Authority).
    "acf/_brake_co": 0.55,
    # AMM 22-10 specifies 20 +/- 3 s between pitch trim stops. The
    # simulator takes this many seconds per unit, from 0 to 1. The
    # rocker moves through two units from -1 to +1 (rigging_card.py).
    "acf/_elev_trim_time": 10.0,
    "acf/_max_CHT": 465,
    "acf/_max_oilT": 235,
    "acf/_nom_oilP": 75,
    "acf/_elec_fuelP": 23,
    "acf/_tks_cap_liter": 0,
}


def convert(package: Path, gear_trial=DEFAULT_GEAR_TRIAL) -> None:
    """Change only the named physical fields on an isolated SR20_G6.acf."""
    path = package / "SR20_G6.acf"
    if path.is_symlink() or path.stat().st_nlink > 1:
        raise ValueError("The aircraft file must be an independent copy")
    lines = path.read_bytes().splitlines(keepends=True)
    settings = SETTINGS | main_struts(gear_trial)
    remaining = {key.encode("ascii"): value for key, value in settings.items()}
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
