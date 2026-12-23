"""Verify an uncommitted MFD W&B edit after a paused Field Edition card.

Start on the map in the 3-D cockpit, with the MFD popup closed. The script
uses only MFD and screenshot commands and restores the original pause state.
"""
import argparse
import json
import math
from pathlib import Path
import time

import engine_check as e
import trial as t
from lifecycle import field_path, verify_aircraft
from release import VERSION


GRAPH = e.MFD_CMD + "softkey3"
CURSOR = e.MFD_CMD + "cursor"
ENTER = e.MFD_CMD + "ent"
NEXT = e.MFD_CMD + "fms_outer_up"
COMMANDS = (e.MFD, e.KEY, e.FUEL_WB, GRAPH, CURSOR, e.PLUS_ONE, ENTER, NEXT,
            e.CLEAR, e.SHOT, "sim/operation/pause_on", "sim/operation/pause_off")
FIELD = t.MOD + "wb_field"
ZOOM = t.MOD + "wb_zoom"
PILOT = t.MOD + "wb_pilot_lb"
ZFW = t.MOD + "wb_zfw_lb"
WB = [PILOT, ZFW, *(t.MOD + "wb_" + name for name in
                    ("station_in", "current_lb", "estimated", "reserve_gal"))]
MENU = [e.STAGE, FIELD, ZOOM, e.ASSIST_ON, e.DECLUTTER_ON]
STATIONS = t.REFS["stations"]
FIXED = t.WT + "fixed"
TIME = t.REFS["time"]
READS = [*e.GUARD, *e.MEASURE, *MENU, *WB, STATIONS, FIXED, t.REFS["kg"], t.REFS["cg_offset_m"]]
PRE_KEY = [*e.GUARD, *MENU, PILOT, FIXED, STATIONS, t.REFS["fuel"], t.REFS["fuel_kg_s"],
           e.FUEL+"init_kg", e.FUEL+"sum_kg", e.FUEL+"sum_engine_kg"]
PICTURES = ("wb", "zoom", "edit", "undo")


def check_load(initial, raw, record, *, expected_init_kg=None):
    """Check the actual aircraft independently of the on-screen proposal."""
    if raw[STATIONS] != initial[STATIONS] or abs(raw[FIXED]-initial[FIXED]) > .001:
        raise RuntimeError("Payload changed during a display-only edit")
    tank, flow = t.REFS["fuel"], t.REFS["fuel_kg_s"]
    burn = sum(initial[tank])-sum(raw[tank])
    init = raw[e.FUEL+"init_kg"]-initial[e.FUEL+"init_kg"]
    used = raw[e.FUEL+"sum_kg"]-initial[e.FUEL+"sum_kg"]
    engine = raw[e.FUEL+"sum_engine_kg"][0]-initial[e.FUEL+"sum_engine_kg"][0]
    # The 1.14 cruise trace shows one-second fuel updates. Separate API
    # reads can straddle that tick. Initialization must still match exactly.
    tolerance = .002 + max(initial[flow][0], raw[flow][0])
    record["fuel_check_kg"] = dict(init_change=init, tank_burn=burn, used=used,
                                   engine_used=engine, tolerance=tolerance)
    wrong = (init != 0 if expected_init_kg is None else
             abs(raw[e.FUEL+"init_kg"]-expected_init_kg) > .0001)
    if (wrong or min(used, engine, burn) < -.0001
            or max(abs(used-burn), abs(engine-burn)) > tolerance):
        raise RuntimeError("Totalizer changed independently of tank burn")


def state(raw):
    return raw[e.EIS], raw[e.STAGE], raw[FIELD], raw[ZOOM]


def check_plan(raw, record, delta_lb=0):
    """Recalculate the loaded station from simulator rows and totalizer."""
    front, rear, cargo = [kg/t.KG for kg in raw[STATIONS][:3]]
    front += delta_lb
    zfw = 2184 + front + rear + cargo
    fuel = raw[e.FUEL+"init_kg"]/t.KG
    left = fuel - raw[e.FUEL+"sum_kg"]/t.KG
    moment = 2184*141.68 + front*143.5 + rear*180 + cargo*208 + left*154.9
    record["load_expected"] = values = dict(
        zfw_lb=zfw, ramp_lb=zfw+fuel, takeoff_lb=zfw+max(0, fuel-9),
        current_lb=zfw+left, station_in=moment/(zfw+left))
    if raw.get(t.MOD+"version", 0) >= 139:
        values.update(mac_pct=(values["station_in"]-133.1)*100/47.7,
                      taxi_lb=9, reserve_lb=raw[t.MOD+"wb_reserve_gal"]*6)
    for key, value in values.items():
        # The totalizer advances in one-second steps and is read asynchronously.
        tolerance = .002 if key == "station_in" else .06
        if not abs(raw[t.MOD+"wb_"+key]-value) <= tolerance:
            raise RuntimeError(f"Load calculation disagrees with simulator inputs for {key}")


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, field_path(args.acf, args.version))
    api.require_datarefs(READS)
    for cmd in COMMANDS:
        if cmd not in api.commands:
            raise RuntimeError(f"Missing command {cmd}")
    refs = sorted({*READS, *(key for key in api.datarefs if key.startswith(t.MOD))})
    initial = log["initial"] = api.get_batch(refs)
    mode = log["mode"] = e.check(initial, True)
    if initial[t.MOD+"version"] != args.version:
        raise RuntimeError("Unexpected Field Edition version")
    if (state(initial) != (0, 0, -1, 0) or initial[e.SELECTED] != 1
            or initial[e.ASSIST_ON] or initial[e.DECLUTTER_ON]):
        raise RuntimeError("Start with custom gauges on the map and no open editors")
    previous = initial

    def send(cmd):
        api.command(cmd, .2)
        log["commands"].append(cmd)
        time.sleep(.65)

    def guard(raw):
        if (e.check(raw, False) != mode or raw[e.SELECTED] != 1
                or raw[e.ASSIST_ON] or raw[e.DECLUTTER_ON]):
            raise RuntimeError("Aircraft or display state changed")

    def step(label, cmd, stage=0, *, field=-1, zoom=0, edited=False, page=3):
        nonlocal previous
        if cmd:
            # A capture takes time. Re-read the panel immediately before acting.
            now = api.get_batch(PRE_KEY)
            guard(now)
            check_load(initial, now, log.setdefault("before_key", {}).setdefault(label, {}))
            if state(now) != state(previous):
                raise RuntimeError(f"{label}: W&B state changed before key press")
            # Both softkey 11 and ENT can commit the totalizer in other modes.
            if cmd == e.FUEL_WB and state(now) not in ((3, 0, -1, 0), (3, 1, -1, 0), (3, 2, -1, 1)):
                raise RuntimeError("Softkey 11 is not Fuel, W&B or Graph Back")
            if cmd == ENTER and (state(now) != (3, 2, 0, 0) or now[PILOT] != previous[PILOT]):
                raise RuntimeError("ENT requires an active, verified pilot field")
            send(cmd)
        raw = api.get_batch(refs)
        record = log["snapshots"][label] = dict(raw=raw, derived=e.derived(raw))
        guard(raw)
        check_load(initial, raw, record)
        if state(raw) != (page, stage, field, zoom):
            raise RuntimeError(f"{label}: unexpected panel state {state(raw)}")
        draws = e.FULL if page else e.COMPACT
        if raw[TIME] <= previous[TIME] or raw[draws] <= previous[draws]:
            raise RuntimeError(f"{label}: flight or display stalled")
        if stage == 2:
            baseline = log["snapshots"]["wb"]["raw"]
            if not all(math.isfinite(raw[key]) for key in WB):
                raise RuntimeError(f"{label}: invalid W&B diagnostics")
            # The imported row can contain fractional pounds. The knob
            # advances the displayed whole-pound value by one detent.
            expected = math.floor(baseline[PILOT]+.5)+1 if edited else baseline[PILOT]
            check_plan(raw, record, expected-baseline[PILOT])
            if mode != "cruise" and raw[t.MOD+"wb_estimated"]:
                raise RuntimeError("Unexpected ground estimate")
            if abs(raw[PILOT]-expected) > .01:
                raise RuntimeError(f"{label}: unexpected pilot weight")
            if abs(raw[ZFW]-baseline[ZFW]-(expected-baseline[PILOT])) > .01:
                raise RuntimeError(f"{label}: zero fuel weight disagrees with edited load")
            if label == "undo" and abs(raw[ZFW]-baseline[ZFW]) > .05:
                raise RuntimeError("Undo did not restore zero fuel weight")
        if label in PICTURES:
            e.screenshot(api, args.xplane/"Output/screenshots", args.out, label, log, paused=False)
        previous = raw

    def close_editor():
        # On an interrupted edit, CLR can first cancel a field or close Graph.
        # Never use Back or ENT for recovery because their roles vary by page.
        for _ in range(5):
            if api.get_scalar(e.STAGE) == 0:
                return
            if api.get_scalar(e.EIS) != 3 or api.get_scalar(e.STAGE) not in (1, 2):
                break
            send(e.CLEAR)
        if api.get_scalar(e.STAGE) != 0:
            raise RuntimeError("Could not cancel W&B")

    def close_engine():
        if api.get_scalar(e.STAGE) == 0 and api.get_scalar(e.EIS) == 3:
            send(e.KEY)

    def close_popup():
        if log["commands"].count(e.MFD) % 2:
            send(e.MFD)

    errors = log["restore_errors"] = []
    try:
        t.pause(api, False, 8)
        time.sleep(1.)
        step("map", None, page=0)
        step("popup", e.MFD, page=0)
        step("engine", e.KEY)
        step("fuel", e.FUEL_WB, 1)
        step("wb", e.FUEL_WB, 2)
        step("graph", GRAPH, 2)
        step("zoom", GRAPH, 2, zoom=1)
        step("back", e.FUEL_WB, 2)
        pounds = args.version >= 139
        if pounds:
            step("taxi", CURSOR, 2, field=7)
            step("reserve", NEXT, 2, field=6)
        step("pilot", NEXT if pounds else CURSOR, 2, field=0)
        step("edit", e.PLUS_ONE, 2, field=0, edited=True)
        step("accepted", ENTER, 2, field=int(pounds), edited=True)
        step("next", NEXT, 2, field=1+int(pounds), edited=True)
        step("cursor_off", CURSOR, 2, edited=True)
        step("cancel", e.CLEAR)
        step("reopen", e.FUEL_WB, 1)
        step("undo", e.FUEL_WB, 2)
        step("closed", e.CLEAR)
    finally:
        for action in (close_editor, close_engine, close_popup, lambda: t.pause(api, True, 8)):
            try:
                action()
            except Exception as exc:
                errors.append(repr(exc))
        after = log["restored"] = api.get_batch(refs)
        errors.extend(key for key in (*e.RESTORE, *MENU) if abs(after[key]-initial[key]) > .001)
        if log["commands"].count(e.MFD) % 2:
            errors.append("Unpaired MFD popup")
        check_load(initial, after, log)
        if errors:
            raise RuntimeError(f"Restoration failed: {errors}")
    log["status"] = "captured"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--xplane", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(status="incomplete", captures={}, snapshots={}, commands=[], acf=args.acf, version=args.version)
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
