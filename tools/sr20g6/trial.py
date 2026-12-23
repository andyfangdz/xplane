"""Single-card SR20 G6 Web API driver. Run only against a dedicated test session.

The session owner handles process identity, startup readiness, log review and
shutdown. A probe is diagnostic even if it passes every numerical check.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import http.client
import json
import math
from pathlib import Path
import re
import statistics
import sys
import time
from release import VERSION

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "flight-test-harness" / "vendor"))
from flight_test.api import XPlaneApi, XPlaneApiError, XPlaneConnectionError

PATH = "Aircraft/SR20 G6 Field Edition/SR20_G6.acf"
KG = 0.45359237
MPS = 1852 / 3600
AP = "sim/cockpit2/autopilot/"
ACT = "sim/cockpit2/engine/actuators/"
POS = "sim/flightmodel/position/"
WT = "sim/flightmodel/weight/m_"
WX = "sim/weather/aircraft/"
MOD = "sr20g6/field/"
PAUSED = "sim/time/paused"
THROTTLE = ACT + "throttle_ratio_all"
MIXTURE = ACT + "mixture_ratio_all"

REFS = {
    "time": "sim/time/total_flight_time_sec", "paused": PAUSED,
    "pa_ft": "sim/flightmodel2/position/pressure_altitude", "elevation_m": POS + "elevation",
    "oat_c": WX + "temperature_ambient_deg_c", "wind_mps": WX + "wind_now_speed_msc",
    "kias": "sim/cockpit2/gauges/indicators/airspeed_kts_pilot", "tas_mps": POS + "true_airspeed",
    "fpm": POS + "vh_ind_fpm", "bank": POS + "phi", "pitch": POS + "theta",
    "alpha": POS + "alpha", "beta": POS + "beta", "hdg": POS + "mag_psi",
    "trim": "sim/cockpit2/controls/elevator_trim",
    "flaps": "sim/cockpit2/controls/flap_system_deploy_ratio",
    "flap_cd": "sim/aircraft/controls/acf_flap_cd",
    "flap_cm": "sim/aircraft/controls/acf_flap_cm",
    "brake_co": "sim/aircraft/overflow/acf_brake_co",
    "kg": WT + "total", "fuel": WT + "fuel", "stations": WT + "stations",
    "cg_offset_m": "sim/flightmodel2/misc/cg_offset_z",
    "throttle": THROTTLE, "mixture": MIXTURE,
    "throttle_0": ACT + "throttle_ratio",
    "thro_in": "sim/flightmodel/engine/ENGN_thro",
    "thro_use": "sim/flightmodel/engine/ENGN_thro_use",
    "mixt": "sim/flightmodel/engine/ENGN_mixt",
    "tach_rad_s": "sim/flightmodel/engine/ENGN_tacrad",
    "gov_rad_s": "sim/flightmodel/engine/ENGN_prop",
    "rated_w": "sim/aircraft/engine/acf_pmax_per_engine",
    "throttle_override": "sim/operation/override/override_throttles",
    "mixture_override": "sim/operation/override/override_mixture",
    "prop_override": "sim/operation/override/override_prop_pitch",
    "running": "sim/flightmodel/engine/ENGN_running",
    "map_inhg": "sim/flightmodel/engine/ENGN_MPR",
    "rpm": "sim/cockpit2/engine/indicators/prop_speed_rpm",
    "fuel_kg_s": "sim/flightmodel/engine/ENGN_FF_",
    "shaft_w": "sim/cockpit2/engine/indicators/power_watts",
    "thrust_n": "sim/cockpit2/engine/indicators/thrust_n",
    "blade_deg": "sim/flightmodel2/engines/prop_pitch_deg",
    "servos": AP + "servos_on", "heading_status": AP + "heading_status",
    "vertical_mode": AP + "altitude_mode", "alt_status": AP + "altitude_hold_status",
    "speed_status": AP + "speed_status", "bug_kias": AP + "airspeed_dial_kts",
    "avionics": "sim/cockpit2/switches/avionics_power_on",
    "path_override": "sim/operation/override/override_planepath",
}

# Tuning diagnostics. Sampled when the simulator has them, never required.
OPTIONAL = {
    "egt_c": "sim/flightmodel2/engines/EGT_CYL_cel", "prop_eff": "sim/flightmodel/engine/POINT_prop_eff",
    "drag_n": "sim/flightmodel/forces/drag_path_axis", "lift_n": "sim/flightmodel/forces/lift_path_axis",
    # Engine deck, from 1.20: its envelope weight, targets and the two trims.
    "deck": MOD + "deck", "deck_pct": MOD + "deck_pct", "deck_gph": MOD + "deck_gph",
    "power_trim": MOD + "power_trim", "fuel_trim": MOD + "bsfc_ratio",
    "mixture_relative": MOD + "mixture_relative", "mixture_strength": MOD + "mixture_strength",
    "map_scale": MOD + "map_scale",
}

# Aircraft-file values that X-Plane exposes for writing. Every card records
# them, since a temporary value survives a reload of the same aircraft.
ACF = "sim/aircraft/"
TUNABLE = [ACF + n for n in (
    "bodies/acf_fuse_cd", "overflow/acf_roll_co", "overflow/acf_brake_co", "prop/acf_min_pitch",
    "prop/acf_max_pitch", "prop/acf_des_kts_acf", "prop/acf_des_rpm_prp", "controls/acf_flap_cl",
    "controls/acf_flap_cd", "controls/acf_flap_cm", "controls/acf_flap2_cl", "controls/acf_flap2_cd",
    "parts/acf_e", "parts/acf_AR", "parts/acf_Croot", "parts/acf_Ctip", "parts/acf_semilen_JND",
    "bodies/acf_fuse_cd_array", "engine/acf_mpmax")]
# Engine-deck calibration values the plugin exposes for trials (sr20g6-core power.rs Tune).
TUNABLE += [MOD + "tune/" + n for n in (
    "peak_lever", "peak_density_power", "economy", "lean_knee", "lean_fuel_slope", "lean_power_slope",
    "best_power", "full_rich", "rich_loss", "power_gain", "fuel_gain", "wing_e", "warm_map",
    "prop_loss", "prop_loss_fade_from", "prop_loss_fade_to", "brake_hold", "brake_rolling", "brake_fast",
    "flap_lift_half", "flap_lift_full", "flap_moment_half", "flap_moment_full", "wash_arm_m")]
PARTS = 56  # every wing-type part is recorded with a card
SETTING = re.compile(r"(?P<name>[^\[=*]+)(\[(?P<first>\d+)(:(?P<end>\d+))?\])?(?P<scale>\*)?=(?P<value>[-+.\deE]+)$")


def field_trial(path, version, *, first="a", probe=False):
    """Match an exact private Field trial, never the installed pilot copy.

    Series U continues version 139 after r139z. Only the three observers
    for the read-only frame probe opt into the instrumented Z copy.
    """
    if not isinstance(version, int) or not 100 <= version <= 999 or not re.fullmatch("[a-z]", first):
        return False
    match = re.fullmatch(r"Aircraft/SR20 G6 Field Trials/([a-z])(\d{3})([a-z])/SR20_G6\.acf", path)
    if not match or match[2] != str(version):
        return False
    if match[1] == "r":
        return match[3] >= first
    return version == 139 and (match[1] == "u" or (probe and match[1] == "t" and match[3] == "z"))


def rows(name):
    with (HERE / "poh" / (name + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
        return [{k: float(v) if v != "ISA" else v for k, v in row.items()}
                for row in csv.DictReader(stream)]


def interpolate(pairs, x):
    points = sorted(pairs)
    for (a, y), (b, z) in zip(points, points[1:]):
        if a <= x <= b:
            return y + (z - y) * (x - a) / (b - a)
    raise ValueError(f"{x} outside POH grid {points[0][0]}..{points[-1][0]}")


def max_flow(pa, oat=None):
    """Published maximum-power fuel flow. It is tabulated for a standard day.
    In warmer air the engine draws less air, so the full-rich flow falls with
    the square root of the temperature ratio and the schedule follows it."""
    flow = interpolate([(r["pa_ft"], r["gph"]) for r in rows("max_power")], pa)
    if oat is None:
        return flow
    return flow * min(1., ((288.15 - .0019812 * pa) / (oat + 273.15)) ** .5)


def climb_targets(weight, pa, oat=None, flaps=0):
    table = [r for r in rows("climb")
             if r["weight_lb"] == weight and r["flaps_pct"] == flaps]

    def at(key, temp):
        return interpolate([(r["pa_ft"], r[key]) for r in table if r["oat_c"] == temp], pa)

    rate = at("fpm", "ISA")
    standard = 15 - .00198 * pa
    if oat is not None:
        temperatures = {-20, 0, 20, 40, 50}
        pairs = [(temp, at("fpm", temp)) for temp in temperatures if temp != standard]
        rate = interpolate([*pairs, (standard, rate)], oat)
    return dict(kias=at("kias", "ISA"), fpm=rate, weight_lb=weight, pa_ft=pa, flaps_pct=flaps,
                oat_c=standard if oat is None else oat, gph=max_flow(pa), rpm=2700)


def cruise_at_sample(t, sample):
    """Follow equal MAP drops below WOT between neighboring altitude bands."""
    table = [r for r in rows("cruise") if r["rpm"] == t["rpm"]]
    levels = sorted(set(r["pa_ft"] for r in table))
    pa = sample["pa_ft"]
    # No extrapolation past the altitude or MAP edge. At the boundary we
    # retain the corresponding published row and report the measured offset.
    h = min(levels[-1], max(levels[0], pa))
    # Altitude hold sits within a few feet of the named row. Blending with the
    # next table altitude there would also impose its narrower MAP range.
    nearest = min(levels, key=lambda a: abs(a - h))
    if abs(nearest - h) <= 25:
        h = nearest
    bands = {max(a for a in levels if a <= h), min(a for a in levels if a >= h)}
    wot = {a: max(r["map_inhg"] for r in table if r["pa_ft"] == a) for a in bands}
    edges = []

    def blend(pairs, x):
        return pairs[0][1] if len(pairs) == 1 else interpolate(pairs, x)

    max_map = blend(list(wot.items()), h)
    max_drop = min(wot[a] - min(r["map_inhg"] for r in table if r["pa_ft"] == a) for a in bands)
    drop = min(max_drop, max(0., max_map - sample["map_inhg"]))
    delta = sample["isa_delta"]
    if h != pa:
        edges.append("altitude")
    if abs(drop - (max_map - sample["map_inhg"])) > 1e-6:
        edges.append("manifold pressure")

    def setting(a, temp, key):
        line = [(wot[a] - r["map_inhg"], r[key]) for r in table
                if r["pa_ft"] == a and r["isa_delta_c"] == temp]
        return blend(line, drop)

    def at_alt(a, key):
        return interpolate([(d, setting(a, d, key)) for d in (-30, 0, 30)], delta)

    result = {k: blend([(a, at_alt(a, k)) for a in bands], h) for k in ("ktas", "power_pct")}
    # Mixture technique changes at 75%. Always fly and validate fuel flow
    # against the named POH row, never an average of two mixture techniques.
    return dict(result, weight_lb=2600, pa_ft=h, map_inhg=max_map - drop, rpm=t["rpm"],
                gph=t["gph"], gph_basis=t.get("gph_basis", "published target row"),
                isa_delta_c=delta, boundary_checks=edges)


def targets(args):
    isa = getattr(args, "isa", 0)
    if args.climbing:
        oat = 15 - .00198 * args.alt + isa if isa else None
        return climb_targets(args.weight, args.alt, oat, getattr(args, "flaps", 0))
    options = [r for r in rows("cruise")
               if r["pa_ft"] == args.alt and r["isa_delta_c"] == isa and r["rpm"] == args.rpm]
    if not options:
        raise ValueError("Choose a published cruise altitude and RPM")
    if args.map is None:
        args.map = min(options, key=lambda r: abs(r["power_pct"] - 65))["map_inhg"]
    for row in options:
        if row["map_inhg"] == args.map:
            row = dict(row, weight_lb=2600)
            if isa:
                # The published hot and cold fuel flows follow air density
                # (12.7, 11.0 and 9.7 GPH at 6,000 ft and 22.3 in). The engine
                # model cannot lean that far at constant power, so off-ISA
                # cards keep the ISA row's fuel per horsepower. They check
                # speed and power against temperature, not fuel flow.
                standard = next(r for r in rows("cruise") if r["pa_ft"] == args.alt and r["isa_delta_c"] == 0
                                and r["rpm"] == args.rpm and r["map_inhg"] == args.map)
                row.update(gph=standard["gph"] * row["power_pct"] / standard["power_pct"],
                           gph_published=row["gph"], gph_basis="ISA row scaled by published power")
            return row
    raise ValueError(f"Choose a POH manifold pressure from {[r['map_inhg'] for r in options]}")


def geometric(args, pa):
    """Height at which an off-ISA atmosphere has this pressure altitude."""
    return pa * (1 + getattr(args, "isa", 0) / (288.15 - .00099 * pa))


def request(args, target):
    pa = geometric(args, args.alt - target.get("fpm", 0) * args.lead / 60)
    # Optional offshore start within the simulated SR20's range of KLAX.
    # Ordinary performance cards retain their original equatorial fixture.
    offshore = getattr(args, "wb_route", False)
    lat, lon = (32., -121.) if offshore else (0., -140.)
    # The equatorial start needs an elevation correction in the test build.
    # Applying it southwest of KLAX adds the whole 790 ft to pressure altitude.
    offset = args.offset if args.offset is not None else (0. if offshore else 790.)
    tas = (target["kias"] / (1 - 6.87535e-6 * pa) ** 2.128 if args.climbing
           else target["ktas"]) * MPS
    return {"data": {
        "aircraft": {"path": getattr(args, "acf", PATH)},
        "lle_air_start": {"latitude": lat, "longitude": lon, "heading_true": 60.0,
                          "elevation_in_meters": (pa + offset) * .3048,
                          "speed_in_meters_per_second": tas, "pitch_in_degrees": 4.0 if args.climbing else 1.0},
        "engine_status": {"all_engines": {"running": True}},
        "local_time": {"day_of_year": 200, "time_in_24_hours": 12.0},
        "weather": {
            "definition": {
                "latitude_in_degrees": lat, "longitude_in_degrees": lon, "elevation_in_meters": 0.0,
                "visibility_in_kilometers": 50.0,
                "temperature_in_degrees_celsius": 15.0 + getattr(args, "isa", 0),
                "altimeter_setting_in_hpa": 1013.25, "precipitation_ratio": 0.0,
                "wind": [{"altitude_in_feet_msl": h, "speed_in_knots": 0,
                          "direction_in_degrees_true": 0, "turbulence_ratio": 0} for h in (0, 18000)],
            },
            "vertical_speed_in_thermal_in_feet_per_minute": 0, "terrain_state": "dry",
            "wave_height_in_meters": 0, "wave_direction_in_degrees": 0,
            "variation_across_region_percentage": 0, "evolution_over_time_enum": "static",
        },
    }}


def pause(api, enabled, timeout=45):
    deadline = time.monotonic() + timeout
    error = None
    while time.monotonic() < deadline:
        try:
            api.command("sim/operation/pause_" + ("on" if enabled else "off"), .2)
            time.sleep(.15)
            if api.get_scalar(PAUSED) == int(enabled):
                return
        except XPlaneApiError as exc:
            error = exc
            try:
                api.refresh_catalogs()
            except XPlaneApiError:
                pass
        time.sleep(.25)
    raise TimeoutError(f"Failed to verify pause={enabled}: {error}")


def load(api, args, log):
    api.refresh_catalogs()
    try:
        api.load_flight(log["request"])
    except XPlaneConnectionError as exc:
        if not isinstance(exc.__cause__, (http.client.RemoteDisconnected, http.client.IncompleteRead)):
            raise
        log["reload_connection_ended"] = str(exc)
    pause(api, True, 120)
    # Runway screens can verify a new, stationary flight directly. Keep the
    # usual delay and optional instrument discovery for all regular flights.
    screen = bool(log.get("screen")) and "runway_start" in log["request"]["data"] and not args.baseline
    if not screen:
        time.sleep(3)
    refs = dict(REFS)
    if not args.baseline:
        refs.update(active=MOD + "active", version=MOD + "version",
                    governor_rpm=MOD + "governor_rpm", throttle_cmd=MOD + "throttle_cmd")
    deadline = time.monotonic() + 45
    while True:
        try:
            api.refresh_catalogs()
            api.require_datarefs([*refs.values(), "sim/aircraft/view/acf_relative_path"])
            raw = api.get_raw("sim/aircraft/view/acf_relative_path")
            path = base64.b64decode(raw) if isinstance(raw, str) else bytes(raw)
            log["acf"] = path.split(b"\0")[0].decode().replace("\\", "/")
            if not log["acf"].endswith(getattr(args, "acf", PATH)):
                raise XPlaneApiError(f"Wrong or loading aircraft {log['acf']!r}")
            if screen:
                names = [PAUSED, REFS["time"], POS+"groundspeed", MOD+"version"]
                state = api.get_batch(names)
                if not (state[PAUSED] == 1 and 0 <= state[REFS["time"]] < 2.
                        and abs(state[POS+"groundspeed"]) < 1. and state[MOD+"version"] == args.version):
                    raise XPlaneApiError(f"Runway start not ready: {state}")
                log["screen"]["ready"] = state
            break
        except XPlaneApiError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(.5)
    if api.get_scalar(PAUSED) != 1:
        raise RuntimeError("Pause lost during aircraft initialization")
    if args.baseline and MOD + "version" in api.datarefs:
        raise RuntimeError("Plugin present on ACF-only baseline")
    if not screen:
        refs.update({key: ref for key, ref in OPTIONAL.items() if ref in live(api, OPTIONAL.values())})
    log["refs"] = refs


def live(api, names):
    """Names that can be read now. After another build of the aircraft has
    been loaded, the catalog still lists datarefs only its plugin had."""
    found = []
    for name in names:
        if name in api.datarefs:
            try:
                api.get_raw(name)
            except XPlaneApiError as exc:
                if "invalid_dataref_id" not in str(exc):
                    raise
                continue
            found.append(name)
    return found


def snapshot(api, log, phase):
    raw = api.get_batch(log["refs"].values())
    s = {}
    for key, ref in log["refs"].items():
        value = raw[ref]
        if key in ("fuel", "stations"):
            for i, v in enumerate(value):
                s[f"{key}_{i}"] = v
        else:
            s[key] = value[0] if isinstance(value, list) else value
            if key in OPTIONAL and not math.isfinite(s[key]):
                s[key] = 0.
    s["gph"] = s["fuel_kg_s"] * 3600 / (KG * 6)
    s["ktas"] = s["tas_mps"] / MPS
    s["isa_delta"] = s["oat_c"] - (15 - .00198 * s["pa_ft"])
    s["power_pct"] = s["shaft_w"] * 100 / (215 * 745.7)
    s["engine_rpm"] = s["tach_rad_s"] * 30 / math.pi
    s["native_gov_rpm"] = s["gov_rad_s"] * 30 / math.pi
    if not all(math.isfinite(v) for v in s.values()):
        raise ValueError(f"Non-finite sample during {phase}")
    log.setdefault(phase, []).append(s)
    return s


def show(s):
    keys = ("time", "pa_ft", "isa_delta", "kg", "kias", "ktas", "fpm", "bank", "throttle",
            "mixture", "map_inhg", "rpm", "gph", "power_pct", "trim", "servos", "heading_status", "vertical_mode")
    print(" ".join(f"{k}={s[k]:.3f}" for k in (*keys, "thro_in", "thro_use", "mixt",
                                               "native_gov_rpm", "governor_rpm", "throttle_cmd")
                   if k in s), flush=True)


def tunables(api):
    names = live(api, TUNABLE)
    raw = api.get_batch(names)
    whole = lambda n: "/parts/" in n or n.endswith("_array")
    return {n: (raw[n][:PARTS] if whole(n) else raw[n][0]) if isinstance(raw[n], list) else raw[n]
            for n in names}


def setting(item, old):
    """NAME=V, NAME[i]=V, NAME[i:j]=V, or *= to scale the loaded values."""
    match = SETTING.match(item)
    if not match:
        raise ValueError(f"Bad setting: {item}")
    name, value = match["name"], float(match["value"])
    if name not in TUNABLE:
        raise ValueError(f"Not a tunable dataref: {name}")
    if old is None:
        return name, None
    change = (lambda v: v * value) if match["scale"] else (lambda v: value)
    if not isinstance(old, list):
        if match["first"]:
            raise ValueError(f"Not an array: {name}")
        return name, change(old)
    first = int(match["first"] or 0)
    end = int(match["end"] or first + 1)
    if not 0 <= first < end <= len(old):
        raise ValueError(f"Index outside {name}: {item}")
    return name, [change(v) if first <= i < end else v for i, v in enumerate(old)]


def apply_settings(api, args, log):
    """Temporary aircraft-file values for tuning. The same aircraft is not
    reread between flights, so restore() must put every value back."""
    log["tunables"] = tunables(api)
    before = log["settings_before"] = {}
    for item in getattr(args, "set", None) or []:
        name, _ = setting(item, None)
        old = api.get_raw(name)
        before.setdefault(name, old)
        _, wanted = setting(item, old)
        api.set_dataref(name, wanted)
        actual = api.get_raw(name)
        pairs = zip(actual, wanted) if isinstance(wanted, list) else [(actual, wanted)]
        if any(abs(a - w) > 1e-4 * max(1., abs(w)) for a, w in pairs):
            raise RuntimeError(f"Setting not acquired: {item}")
    if before:
        log["settings"] = tunables(api)


def restore(api, log):
    for name, old in log.get("settings_before", {}).items():
        api.set_dataref(name, old)
        if api.get_raw(name) != old:
            raise RuntimeError(f"Setting not restored: {name}")


def require_live_heading(args):
    """Wait for live instruments across site changes on 1.39 systems flights."""
    return (getattr(args, "wb_route", False)
            or (getattr(args, "version", 0) == 139 and not getattr(args, "baseline", False)
                and field_trial(getattr(args, "acf", ""), 139)))


def synchronize_heading(api, log, verify):
    """Issue HDG SYNC against a live compass before the first heading hold."""
    if not verify:
        api.command("sim/autopilot/heading_sync", .2)
        return
    # On a scenery change X-Plane can acknowledge unpause and every AP
    # command while time, magnetic heading and indicated airspeed are still
    # frozen. North itself is a valid heading. Do not use a nonzero test.
    deadline = time.monotonic() + 45
    entry = log["paused"][-1]["time"]
    while True:
        row = snapshot(api, log, "before_sync")
        if row["paused"] or row["path_override"]:
            raise RuntimeError("Lost control of route start before heading sync")
        elapsed = row["time"]-entry
        if (elapsed > 2 or abs(row["bank"]) > 20 or abs(row["fpm"]) > 3500
                or time.monotonic() >= deadline):
            raise RuntimeError("No stable first frame before heading sync")
        if (elapsed >= .05 and 70 < row["kias"] < 195 and row["running"]
                and row["avionics"] and row["rpm"] > 1500 and 0 <= row["hdg"] <= 360):
            break
        time.sleep(.04)
    api.command("sim/autopilot/heading_sync", .2)
    dial = api.get_scalar(AP+"heading_dial_deg_mag_pilot")
    error = abs((dial-row["hdg"]+180) % 360-180)
    log["heading_sync"] = dict(dial=dial, magnetic=row["hdg"], error=error, elapsed=elapsed)
    if not error <= 3:
        raise RuntimeError("Heading bug did not follow the live compass")


def setup(api, args, log):
    t = log["target"]
    pre = snapshot(api, log, "paused")
    show(pre)
    if pre["path_override"]:
        raise RuntimeError("Another plugin has path control")
    apply_settings(api, args, log)
    api.command("sim/autopilot/servos_fdir_off", .2)
    api.set_dataref("sim/cockpit2/controls/flap_handle_request_ratio", getattr(args, "flaps", 0) / 100)
    api.set_dataref("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot", 29.92)
    api.set_dataref(AP + "airspeed_is_mach", 0)
    throttle = 1.0 if t["rpm"] == 2700 else .72
    controls = {AP + "sync_hold_pitch_deg": 4.0 if args.climbing else 1.0,
                AP + "altitude_dial_ft": 17500.0 if args.climbing else round(geometric(args, args.alt)),
                AP + "heading_dial_deg_mag_pilot": pre["hdg"],
                THROTTLE: args.throttle if args.throttle is not None else throttle,
                MIXTURE: args.mixture if args.mixture is not None else (1.0 if args.climbing else .55)}
    if args.climbing:
        controls[AP + "airspeed_dial_kts"] = t["kias"] + args.bug_offset
    for name, value in controls.items():
        api.set_dataref(name, value)
    light = t["weight_lb"] == 2600
    stations = [KG * (200 if light else 400), KG * (0 if light else 230), 0.0]
    tanks = [KG * (108 if light else 168)] * 2
    for _ in range(3):
        for ref, wanted in ((WT + "stations", stations), (WT + "fuel", tanks)):
            api.set_dataref(ref, wanted + [0.0] * (len(api.get_raw(ref)) - len(wanted)))
        time.sleep(.75)
        ready = snapshot(api, log, "paused")
        if all(abs(ready[f"{key}_{i}"] - value) < .1
               for key, wanted in (("fuel", tanks), ("stations", stations)) for i, value in enumerate(wanted)):
            break
    else:
        raise RuntimeError("Tank or station load readback failed")
    log["controls"] = controls
    log["readback"] = api.get_batch(controls.keys())
    for ref, value in controls.items():
        tolerance = .6 if ref.startswith(AP) else .01
        if abs(log["readback"][ref] - value) > tolerance:
            raise RuntimeError(f"Control readback failed {ref}: {log['readback'][ref]} vs {value}")
    if ready["paused"] != 1:
        raise RuntimeError("Pause lost during loading")
    log["weather"] = api.get_batch([WX + ref for ref in ("wind_speed_kts", "shear_speed_kts", "turbulence")])
    layers = [(wind, gust, turb) for wind, gust, turb in zip(*log["weather"].values()) if wind >= 0]
    if not layers or any(abs(v) > .05 for layer in layers for v in layer):
        raise RuntimeError("Expected calm, turbulence-free wind layers")
    pause(api, False, 90)
    synchronize_heading(api, log, require_live_heading(args))
    api.command("sim/autopilot/heading", .2)
    api.command("sim/autopilot/" + ("level_change" if args.climbing else "altitude_hold"), .2)
    api.command("sim/autopilot/servos_on", .2)
    if args.climbing:
        time.sleep(.3)
        api.set_dataref(AP + "airspeed_dial_kts", t["kias"] + args.bug_offset)


def mode_ok(s, climbing):
    return (s["servos"] == 1 and s["heading_status"] == 2
            and s["vertical_mode"] == (5 if climbing else 6)
            and s["speed_status" if climbing else "alt_status"] == 2)


def safety(s, args):
    if not mode_ok(s, args.climbing):
        raise RuntimeError("AP mode lost")
    if s["paused"] or s["path_override"] or not s["running"] or not s["avionics"]:
        raise RuntimeError("Aircraft readiness lost")
    if not args.baseline and (s["version"] != args.version or s["active"] != 1):
        raise RuntimeError("Plugin inactive or unexpected version")
    if not args.baseline and (s["prop_override"] != 1 or s["throttle_override"] != 1):
        raise RuntimeError("Expected Field plugin throttle and prop pitch authority")
    if abs(s["bank"]) > 20 or abs(s["fpm"]) > 3500 or not 66 < s["kias"] < 195:
        raise RuntimeError("Unstable air start")


def correct_mass(api, target):
    for _ in range(4):
        difference = target * KG - api.get_scalar(WT + "total")
        if abs(difference) < .15:
            return
        stations = api.get_raw(WT + "stations")
        if abs(difference) > 4 or not 0 < stations[0] + difference < 440 * KG:
            raise RuntimeError(f"Unexpected mass error {difference:.2f} kg")
        stations[0] += difference
        api.set_dataref(WT + "stations", stations)
        time.sleep(.6)
    raise RuntimeError("Mass correction failed")


def adjust(api, s, args, t):
    # Incremental pilot inputs only during convergence. Leave governor and
    # aircraft attitude to the aircraft's own throttle system and autopilot.
    map_error = 0 if t["rpm"] == 2700 else t["map_inhg"] - s["map_inhg"]
    if abs(map_error) > .045 and args.throttle is None:
        delta = min(.045, max(-.045, .027 * map_error))
        api.set_dataref(THROTTLE, min(.875, max(.25, s["throttle"] + delta)))
    flow_error = (max_flow(s["pa_ft"], s["oat_c"]) if args.climbing else t["gph"]) - s["gph"]
    if abs(flow_error) > (.18 if args.climbing else .075) and abs(map_error) < .4 and args.mixture is None:
        delta = min(.045, max(-.045, .035 * flow_error))
        api.set_dataref(MIXTURE, min(1., max(.40, s["mixture"] + delta)))
    return abs(map_error) < .1 and abs(flow_error) < (.5 if args.climbing else .2)


def power_stable(recent, args, t):
    if len(recent) < 4:
        return False
    for s in recent:
        if abs(s["rpm"] - t["rpm"]) > 30 or s["gph"] <= 0:
            return False
        if args.climbing:
            if s["throttle"] < .995 or abs(s["gph"] - max_flow(s["pa_ft"], s["oat_c"])) > .75:
                return False
        elif abs(s["map_inhg"] - t["map_inhg"]) > .15 or abs(s["gph"] - t["gph"]) > .25:
            return False
        if not args.baseline and abs(s["governor_rpm"] - t["rpm"]) > 5:
            return False
    for key, tolerance in (("throttle", .002), ("mixture", .002), ("rpm", 20), ("gph", .25)):
        values = [s[key] for s in recent]
        if max(values) - min(values) > tolerance:
            return False
    return True


def fly(api, args, log):
    t = log["target"]
    # X-Plane may report the new AP mode while the first scenery frames still
    # have 0 KIAS, even with the correct air-start TAS. Require flight time
    # to advance and the sensors to settle before entering acquisition.
    deadline = time.monotonic() + 45
    entry_time = log["paused"][-1]["time"]
    while True:
        s = snapshot(api, log, "engagement")
        elapsed = s["time"] - entry_time
        if mode_ok(s, args.climbing) and elapsed >= 2.5 and s["kias"] > 70 and s["rpm"] > 1500:
            break
        if elapsed > 6 and not 70 < s["kias"] < 195:
            raise RuntimeError("Airspeed never settled after load")
        if elapsed > 15:
            raise RuntimeError("Aircraft or autopilot did not acquire")
        if time.monotonic() >= deadline:
            show(s)
            raise RuntimeError("Autopilot failed to acquire requested modes")
        time.sleep(.5)
    stable = 0
    start = time.monotonic()
    while time.monotonic() - start < (args.seconds if args.case == "probe" else 110):
        time.sleep(.9)
        s = snapshot(api, log, "acquisition")
        if len(log["acquisition"]) % 4 == 1:
            show(s)
        safety(s, args)
        power = adjust(api, s, args, t)
        if args.case == "probe":
            continue
        if getattr(args, "isa", 0) and not args.climbing and abs(s["fpm"]) < 40 and abs(s["pa_ft"] - args.alt) > 20:
            # Level but off the pressure altitude. Move the bug once and settle again.
            dial = api.get_scalar(AP + "altitude_dial_ft")
            api.set_dataref(AP + "altitude_dial_ft", round(dial + args.alt - s["pa_ft"]))
            stable = 0
            time.sleep(4)
            continue
        if args.climbing and len(log["acquisition"]) >= 8 and all(
                p["mixture"] >= .999 and abs(p["rpm"] - t["rpm"]) < 30
                and max_flow(p["pa_ft"], p["oat_c"]) - p["gph"] > 1 for p in log["acquisition"][-6:]):
            raise RuntimeError("Insufficient fuel flow at full rich")
        settled = (abs(s["kias"] - t["kias"]) < 1.25 if args.climbing
                   else abs(s["fpm"]) < 55 and abs(s["pa_ft"] - args.alt) < 90)
        stable = stable + 1 if power and settled and abs(s["bank"]) < 3 else 0
        if stable >= 4 and power_stable(log["acquisition"][-4:], args, t):
            break
    else:
        if args.case == "probe":
            return
        raise RuntimeError("Failed convergence")
    correct_mass(api, t["weight_lb"])
    initial = snapshot(api, log, "stabilization")
    safety(initial, args)
    deadline = time.monotonic() + 150
    while True:
        time.sleep(1)
        s = snapshot(api, log, "stabilization")
        safety(s, args)
        if s["time"] - initial["time"] >= (30 if args.climbing else 60):
            break
        if time.monotonic() > deadline:
            raise TimeoutError("Simulator time stalled")
    if not power_stable(log["stabilization"][-4:], args, t):
        raise RuntimeError("Power lost stability before sampling")
    for _ in range(15):
        s = snapshot(api, log, "samples")
        safety(s, args)
        if len(log["samples"]) < 15:
            time.sleep(.75)


def score(args, log):
    samples = log["samples"]
    t = log["target"]
    flaps, isa = getattr(args, "flaps", 0), getattr(args, "isa", 0)
    stats = {}
    for key in samples[0]:
        values = [s[key] for s in samples]
        stats[key] = dict(mean=statistics.fmean(values), minimum=min(values), maximum=max(values),
                          span=max(values) - min(values))
    log["stats"] = stats
    means = {k: v["mean"] for k, v in stats.items()}
    show(means)
    reasons = log["measurement_rejections"] = []
    if len(samples) != 15 or any(a["time"] >= b["time"] for a, b in zip(samples, samples[1:])):
        reasons.append("Incomplete or stalled sampling window")
    for name, target, band in [
        ("bank", 0, 3), ("flaps", flaps / 100, .005), ("kg", t["weight_lb"] * KG, 1.25),
        # The simulator relaxes a sea-level offset toward ISA with height
        # (30 C becomes about 24 C at 6,000 ft). The POH value is interpolated
        # at the sampled temperature.
        ("isa_delta", isa, 8 if isa else .75), ("wind_mps", 0, .25), ("rpm", t["rpm"], 30),
        # A climb is scored against the POH at its sampled altitude, so the
        # band only keeps the window near the named row.
        ("pa_ft", args.alt, 700 if args.climbing else 90),
    ]:
        if any(abs(s[name] - target) > band for s in samples):
            reasons.append(f"{name} outside {target:.3f} +/- {band:.3f}")
    if any(min(s["fuel_0"], s["fuel_1"], s["gph"]) <= 0 for s in samples):
        reasons.append("Insufficient fuel")
    for name, limit in [("kias", 1.5 if args.climbing else 1.), ("fpm", 120 if args.climbing else 70),
                        ("throttle", .002), ("mixture", .002), ("rpm", 20)]:
        if stats[name]["span"] > limit:
            reasons.append(f"{name} span above {limit}")
    if args.climbing:
        metric = "fpm"
        expected = climb_targets(t["weight_lb"], means["pa_ft"], means["oat_c"], flaps)
        if any(abs(s["kias"] - expected["kias"]) > 1.5 or s["throttle"] < .995
               or abs(s["gph"] - max_flow(s["pa_ft"], s["oat_c"])) > .75 for s in samples):
            reasons.append("Climb IAS, WOT or mixture mismatch")
        limit = 75
    else:
        metric = "ktas"
        expected = cruise_at_sample(t, means)
        if any(abs(s["map_inhg"] - t["map_inhg"]) > .15 or abs(s["gph"] - t["gph"]) > .25
               or abs(s["fpm"]) > 50 for s in samples) or stats["pa_ft"]["span"] > 15:
            reasons.append("Cruise MAP, mixture or altitude hold mismatch")
        limit = 3
    delta = means[metric] - expected[metric]
    log["comparison"] = {"metric": metric, "observed": means[metric], "expected": expected,
                         "delta": delta, "error_pct": 100 * delta / expected[metric], "limit": limit}
    miss = abs(delta) > limit
    if not args.climbing:
        power_delta = means["power_pct"] - expected["power_pct"]
        log["comparison"].update(shaft_pct=means["power_pct"], power_delta_pp=power_delta, power_limit_pp=1.5)
        miss |= abs(power_delta) > log["comparison"]["power_limit_pp"]
    log["status"] = ("rejected" if reasons else "out_of_tolerance" if miss
                     else "within_tolerance_pending_log_review")
    if log.get("settings_before") and not reasons:
        log["status"] = "diagnostic_" + log["status"]
    print(log["comparison"], reasons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--case", choices=["probe", "cruise", "climb"], required=True)
    parser.add_argument("--alt", type=int, default=6000)
    parser.add_argument("--map", type=float)
    parser.add_argument("--rpm", type=int, choices=[2500, 2700], default=2500)
    parser.add_argument("--weight", type=int, choices=[2600, 3150], default=3150, help="Climb only")
    parser.add_argument("--flaps", type=int, choices=[0, 50, 100], default=0, help="Climb only")
    parser.add_argument("--isa", type=int, default=0, help="Sea-level temperature offset from ISA, C")
    parser.add_argument("--acf", default=PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--set", action="append", metavar="DATAREF[I:J]=VALUE",
                        help="Temporary aircraft value for tuning, *= to scale. The result is diagnostic only")
    parser.add_argument("--probe-climb", action="store_true")
    parser.add_argument("--wb-route", action="store_true", help="Offshore test start for MFD fuel forecasts")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--offset", type=float, help="Air-start bias in feet (0 with --wb-route, +790 elsewhere)")
    parser.add_argument("--lead", type=float, default=55., help="Seconds of climb before target altitude")
    parser.add_argument("--bug-offset", type=float, default=0., help="FLC target correction, kt")
    parser.add_argument("--throttle", type=float, help="Fixed lever for diagnostics")
    parser.add_argument("--mixture", type=float, help="Fixed mixture for diagnostics")
    parser.add_argument("--seconds", type=float, default=24., help="Probe duration")
    args = parser.parse_args()
    args.climbing = args.case == "climb" or (args.case == "probe" and args.probe_climb)
    if args.case != "probe" and (args.throttle is not None or args.mixture is not None):
        parser.error("Fixed levers are probe-only")
    if any(v is not None and not 0 <= v <= 1 for v in (args.throttle, args.mixture)):
        parser.error("Lever out of range")
    if not args.climbing and (args.flaps or args.isa not in (-30, 0, 30)):
        parser.error("Cruise cards are flaps up at ISA or ISA +/- 30")
    target = targets(args)
    log = dict(args=vars(args), target=target, request=request(args, target), status="setup_failed",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               started=time.time())
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "trial.json"
    with path.open("x", encoding="utf-8") as file:
        json.dump(log, file, indent=2, default=str)
    print(target, flush=True)
    with XPlaneApi(args.port, timeout=45, workers=8) as api:
        try:
            load(api, args, log)
            setup(api, args, log)
            fly(api, args, log)
            if args.case == "probe":
                log["status"] = "diagnostic_only"
            else:
                score(args, log)
        except Exception as exc:
            log["error"] = repr(exc)
            if log.get("samples"):
                log["status"] = "rejected"
            raise
        finally:
            try:
                if "sim/operation/pause_on" in api.commands:
                    pause(api, True, 5)
                restore(api, log)
            except Exception as exc:
                log["pause_error"] = repr(exc)
                log["status"] = "rejected"
            log["finished"] = time.time()
            path.write_text(json.dumps(log, indent=2, default=str), encoding="utf-8")
            print(log["status"], path, flush=True)
    return 2 if log["status"].endswith(("rejected", "out_of_tolerance")) else 0


if __name__ == "__main__":
    raise SystemExit(main())
