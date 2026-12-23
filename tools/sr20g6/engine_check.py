"""Capture the live MFD from a paused idle or level-cruise Field Edition card.

Start in the 3-D cockpit on the map, with the MFD popup and ASSIST closed.
These two toggles have no native readback. Use only a dedicated test flight.
"""
import argparse
from contextlib import contextmanager
import json
import math
from pathlib import Path
import time

import trial as t
from capture import EIS, MFD, MOD, PAUSED, SHOT, VIEW, screenshot
from lifecycle import verify_aircraft
from live_panel import ASSIST, GAUGES, HEAD, KEY, SENSORS


SELECTED = MOD + "eis_selected"
ASSIST_ON = MOD + "eis_assist"
DECLUTTER_ON = MOD + "eis_declutter"
STAGE = MOD + "eis_fuel_stage"
MFD_CMD = "sim/GPS/g1000n3_"
FUEL_WB = MFD_CMD + "softkey11"
FULL_TANKS = MFD_CMD + "softkey2"
TABS = MFD_CMD + "softkey3"
DECLUTTER = MFD_CMD + "softkey4"
PLUS_ONE = MFD_CMD + "fms_inner_up"
CLEAR = MFD_CMD + "clr"
FULL = MOD + "eis_full_draws"
COMPACT = MOD + "eis_compact_draws"
OVERLAY = "sim/cockpit/g1000/g1000_n2_overlay"
BRAKE = "sim/cockpit2/controls/wheel_brake_ratio"
GEAR = "sim/flightmodel2/gear/on_ground"
GS = t.POS + "groundspeed"
FUEL = "sim/cockpit2/fuel/fuel_totalizer_"
RHO = "sim/weather/rho"
RESTORE = [PAUSED, HEAD, VIEW+"view_type", VIEW+"view_is_external", EIS, OVERLAY, SELECTED]
GUARD = [*RESTORE, GEAR, BRAKE, BRAKE+"_applied", GS, MOD+"enabled", MOD+"active",
         MOD+"aircraft_match", MOD+"version", MOD+"eis_registered", FULL, COMPACT,
         *(t.REFS[k] for k in ("running", "rpm", "path_override", "avionics", "time",
                               "bank", "fpm", "kias", "servos", "heading_status",
                               "vertical_mode", "alt_status"))]
MEASURE = [
    *(t.REFS[k] for k in ("elevation_m", "pa_ft", "oat_c", "tas_mps", "map_inhg",
                          "fuel_kg_s", "fuel", "shaft_w", "throttle", "mixture")),
    RHO, *SENSORS, FUEL+"init_kg", FUEL+"sum_kg", FUEL+"sum_engine_kg",
    "sim/cockpit2/fuel/fuel_quantity", "sim/cockpit2/controls/park_brake_valve",
    "sim/cockpit2/gauges/indicators/altitude_ft_pilot",
    "sim/cockpit2/oxygen/indicators/o2_bottle_pressure_psi",
    "sim/cockpit2/oxygen/indicators/o2_bottle_rem_liter",
    *("sim/cockpit2/electrical/"+k for k in (
        "battery_amps", "battery_voltage_actual_volts", "battery_voltage_indicated_volts",
        "generator_amps", "generator_volts", "bus_volts", "bus_load_amps")),
    *("sim/cockpit2/engine/indicators/"+k for k in (
        "oil_pressure_psi", "oil_temperature_deg_C", "oil_quantity_ratio", "fuel_pressure_psi",
        "engine_speed_rpm", "fuel_flow_kg_sec", "CHT_deg_cel", "EGT_deg_cel")),
    *("sim/flightmodel2/engines/"+k for k in ("CHT_CYL_cel", "EGT_CYL_cel")),
]


SHAFT_SPEED = "sim/flightmodel/engine/ENGN_tacrad"


def check(raw, paused, *, tach_failed=False):
    s = {key: raw[r][0] if isinstance(raw[r], list) else raw[r]
         for key, r in t.REFS.items() if r in raw}
    if tach_failed:
        # The failed instrument reads zero. Apply the same RPM limits to
        # the rotating shaft in this case, and require the fault readback.
        if raw["sim/operation/failures/rel_RPM_ind_0"] != 6:
            raise RuntimeError("Missing tachometer failure")
        s["rpm"] = raw[SHAFT_SPEED][0]*30/math.pi
        if not math.isfinite(s["rpm"]):
            raise RuntimeError("Invalid shaft speed")
    if (raw[PAUSED] != paused or not s["running"] or s["rpm"] < 300 or s["path_override"]
            or not s["avionics"] or not raw[MOD+"enabled"] or not raw[MOD+"aircraft_match"]
            or not raw[MOD+"eis_registered"] or (not paused and not raw[MOD+"active"])
            or raw[VIEW+"view_type"] != 1026 or raw[VIEW+"view_is_external"] or raw[OVERLAY]):
        raise RuntimeError("Requires running Field Edition, powered MFD and clear 3-D cockpit")
    wheels = raw[GEAR][:3]
    # The idle card restores an open parking valve and full brake request
    # while paused. Hydraulic pressure rebuilds after the first live frames.
    if (wheels == [1, 1, 1] and raw[GS] < .25 and s["rpm"] < 1500
            and raw[BRAKE] >= .98 and (paused or raw[BRAKE+"_applied"] >= .98)):
        return "parked"
    if (wheels == [0, 0, 0] and t.mode_ok(s, False) and abs(s["bank"]) < 3
            and abs(s["fpm"]) < 300 and 75 < s["kias"] < 185):
        return "cruise"
    raise RuntimeError("Requires stationary idle with parking brake or stable HDG/ALT cruise")


def derived(raw):
    # X-Plane exposes density in kg/m³. Invert the ISA troposphere density law.
    return dict(density_altitude_ft=(1-(raw[RHO]/1.225)**(1/4.25588))/6.87535e-6,
                msl_ft=raw[t.REFS["elevation_m"]]/.3048,
                ktas=raw[t.REFS["tas_mps"]]/t.MPS, gs_kt=raw[GS]/t.MPS,
                totalizer_remaining_kg=raw[FUEL+"init_kg"]-raw[FUEL+"sum_kg"],
                flow_gph=raw[t.REFS["fuel_kg_s"]][0]*3600/(6*t.KG))


def check_burn(log, label, raw):
    start = log["snapshots"]["assist_off"]["raw"]
    tank = t.REFS["fuel"]
    burn = sum(start[tank])-sum(raw[tank])
    used = raw[FUEL+"sum_kg"]-start[FUEL+"sum_kg"]
    engine = raw[FUEL+"sum_engine_kg"][0]-start[FUEL+"sum_engine_kg"][0]
    init = raw[FUEL+"init_kg"]-start[FUEL+"init_kg"]
    # Allow half a second of flow for staggered Web API reads, plus rounding.
    flow = t.REFS["fuel_kg_s"]
    tolerance = .002 + .5*max(start[flow][0], raw[flow][0])
    log["snapshots"][label]["fuel_check_kg"] = dict(
        init_change=init, used=used, engine_used=engine, tank_burn=burn, tolerance=tolerance)
    if (abs(init) > .0001 or min(used, engine) < -.0001
            or max(abs(used-burn), abs(engine-burn)) > tolerance):
        raise RuntimeError(f"{label}: totalizer change inconsistent with fuel burn")


def fuel_menu(api, shot, log):
    def key(cmd, expected):
        if (api.get_scalar(EIS) != 3 or api.get_scalar(SELECTED) != 1
                or api.get_scalar(MOD+"active") != 1 or api.get_scalar(OVERLAY)
                or api.get_scalar(ASSIST_ON) or api.get_scalar(DECLUTTER_ON)
                or api.get_scalar(STAGE) != expected):
            raise RuntimeError(f"Unsafe fuel menu state before {cmd}")
        api.command(cmd, .2)
        log["commands"].append(cmd)
        time.sleep(.7)

    try:
        for cmd, old, new, label in ((FUEL_WB, 0, 1, "fuel"),
                                     (FULL_TANKS, 1, 1, "full"),
                                     (TABS, 1, 1, "tabs"),
                                     (PLUS_ONE, 1, 1, "tabs_plus_one"),
                                     (FUEL_WB, 1, 2, "wb")):
            key(cmd, old)
            shot(label, new)
    finally:
        # CLR may dismiss W&B directly or return to the fuel editor first.
        for _ in range(2):
            stage = api.get_scalar(STAGE)
            if stage not in (1, 2):
                break
            key(CLEAR, stage)
            if api.get_scalar(STAGE) >= stage:
                raise RuntimeError("CLR did not back out of the fuel menu")
        if api.get_scalar(STAGE) != 0:
            raise RuntimeError("Fuel menu remains open")
    shot("fuel_cancel")


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    menus = [STAGE, ASSIST_ON, DECLUTTER_ON] if args.menus else []
    menu_keys = [FUEL_WB, FULL_TANKS, TABS, PLUS_ONE, CLEAR, DECLUTTER] if args.menus else []
    api.require_datarefs([*GUARD, *MEASURE, *menus])
    refs = sorted({*GUARD, *MEASURE, *(k for k in api.datarefs if k.startswith(
        (MOD, "sim/flightmodel/engine/ENGN_oil_", "sim/cockpit2/engine/indicators/oil_")))})
    for command in (KEY, MFD, ASSIST, GAUGES, SHOT, "sim/operation/pause_on", "sim/operation/pause_off", *menu_keys):
        if command not in api.commands:
            raise RuntimeError(f"Unavailable command {command}")
    before = log["initial"] = api.get_batch([*GUARD, *menus])
    mode = log["mode"] = check(before, True)
    if before[EIS] != 0 or before[SELECTED] != 1 or any(before[r] for r in menus):
        raise RuntimeError("Start on the map with custom gauges selected and ASSIST, DCLTR and fuel editor off")
    if args.version is not None and before[MOD+"version"] != args.version:
        raise RuntimeError("Unexpected Field Edition version")

    def restore_toggle(cmd):
        if args.menus and cmd != MFD and api.get_scalar(STAGE) != 0:
            raise RuntimeError("Refusing extra softkeys or gauge changes with fuel editor open")
        api.command(cmd, .2)
        log["commands"].append(cmd)
        time.sleep(.8)

    @contextmanager
    def toggle(cmd, ref=None):
        # Unwind toggles after a failed capture, using readback where available.
        api.command(cmd, .2)
        log["commands"].append(cmd)
        try:
            time.sleep(.8)
            yield
        finally:
            if ref is None or api.get_scalar(ref) != before[ref]:
                restore_toggle(cmd)

    previous = before

    def shot(label, stage=0):
        nonlocal previous
        raw = api.get_batch(refs)
        log["snapshots"][label] = dict(raw=raw, derived=derived(raw))
        page = 0 if label == "map" else 3
        custom = label != "native"
        if (check(raw, False) != mode or raw[EIS] != page or raw[SELECTED] != custom
                or raw[t.REFS["time"]] <= previous[t.REFS["time"]]):
            raise RuntimeError(f"{label}: flight or MFD state changed unexpectedly")
        counter = FULL if page else COMPACT
        if custom and raw[counter] <= previous[counter]:
            raise RuntimeError(f"{label}: no new custom draw")
        if args.menus:
            if (raw[STAGE] != stage or raw[ASSIST_ON] != (label == "assist")
                    or raw[DECLUTTER_ON] != (label == "declutter")):
                raise RuntimeError(f"{label}: unexpected ASSIST, DCLTR or fuel editor state")
            # Proposed quantity is visible only on the screen. Record the
            # expected value separately from measured data for visual review.
            proposal = {"full": 56, "tabs": 26, "tabs_plus_one": 27, "wb": 27}
            if label in proposal:
                log["snapshots"][label]["expected_proposal_gal"] = proposal[label]
            if "assist_off" in log["snapshots"]:
                check_burn(log, label, raw)
        screenshot(api, args.xplane/"Output/screenshots", args.out, label, log, paused=False)
        previous = raw

    errors = log["restore_errors"] = []
    try:
        api.set_dataref(HEAD, -15.)
        t.pause(api, False, 8)
        time.sleep(1.)
        shot("map")
        with toggle(KEY, EIS):
            shot("engine")
            with toggle(MFD):
                shot("popup")
                with toggle(ASSIST):
                    shot("assist")
                shot("assist_off")
                if args.menus:
                    with toggle(DECLUTTER, DECLUTTER_ON):
                        shot("declutter")
                    shot("declutter_off")
                    fuel_menu(api, shot, log)
                with toggle(GAUGES, SELECTED):
                    shot("native")
                shot("custom")
    finally:
        # Execute every remaining restoration step independently.
        for ref, cmd in ((SELECTED, GAUGES), (EIS, KEY)):
            try:
                if api.get_scalar(ref) != before[ref]:
                    restore_toggle(cmd)
            except Exception as exc:
                errors.append(f"{ref}: {exc}")
        for action in (lambda: t.pause(api, True, 8), lambda: api.set_dataref(HEAD, before[HEAD])):
            try:
                action()
            except Exception as exc:
                errors.append(repr(exc))
        after = log["restored"] = api.get_batch([*RESTORE, *menus])
        errors.extend(r for r in after if abs(before[r]-after[r]) > .001)
        errors.extend(cmd for cmd in (MFD, ASSIST) if log["commands"].count(cmd) % 2)
        if errors:
            raise RuntimeError(f"Restoration failed: {errors}")
    log["status"] = "captured"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--xplane", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--menus", action="store_true", help="Check ASSIST, DCLTR and cancel a Fuel/W&B edit")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(status="incomplete", captures={}, snapshots={}, commands=[])
    with (args.out/"evidence.json").open("x", encoding="utf-8") as stream:
        try:
            with t.XPlaneApi(args.port, workers=24) as api:
                run(api, args, log)
        except Exception as exc:
            log["error"] = repr(exc)
            raise
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], args.out, flush=True)


if __name__ == "__main__":
    main()
