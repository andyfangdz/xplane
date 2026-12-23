"""Exercise the simulated GCU and W&B shortcut in a dedicated Field session."""
from pathlib import Path
import argparse
import json
import time

import engine_check as e
import trial as t
import wb_check as wb
from release import VERSION
from lifecycle import field_path

GCU = "sim/GPS/gcu478/"
MODE = "sim/cockpit/g1000/gcu478_input_sel"
SHOW = e.MOD+"weight_balance"
RESERVE = e.MOD+"wb_reserve_gal"


def run(api, args, log):
    api.refresh_catalogs()
    e.verify_aircraft(api, field_path(args.acf, args.version))
    pounds = args.version >= 139
    taxi = e.MOD+"wb_taxi_lb"
    reserve_lb = e.MOD+"wb_reserve_lb"
    refs = sorted({*wb.READS, MODE, *(r for r in api.datarefs if r.startswith(e.MOD))})
    api.require_datarefs(refs)
    initial = log["initial"] = api.get_batch(refs)
    flight = e.check(initial, True)
    if (initial[e.MOD+"version"] != args.version or initial[e.SELECTED] != 1
            or initial[MODE] not in (0, 2) or wb.state(initial) != (0, 0, -1, 0)):
        raise RuntimeError("Requires map with FMS or COM selected")

    def send(cmd):
        api.command(cmd, .12)
        log["commands"].append(cmd)
        time.sleep(.3)

    def check(label, field=-1, capture=False):
        raw = api.get_batch(refs)
        log["snapshots"][label] = entry = dict(raw=raw)
        if (wb.state(raw) != (0, 2, field, 0) or raw[MODE] != 0 or e.check(raw, False) != flight):
            raise RuntimeError(f"Lost editor at {label}")
        wb.check_load(initial, raw, entry)
        if capture:
            e.screenshot(api, args.xplane/"Output/screenshots", args.out, label, log, paused=False)
        return raw

    def set_reserve():
        check("reserve", 6)
        for digit in ("6", "3") if pounds else ("1", "0", "dot", "5"):
            send(GCU+digit)
        entered = check("reserves", 6, True)
        if entered[RESERVE] != 10.5 or (pounds and entered[reserve_lb] != 63):
            raise RuntimeError("Reserve entry or conversion")
        send(GCU+"ent")

    popup = False
    try:
        t.pause(api, False, 8)
        time.sleep(1)
        if initial[MODE] == 2:
            send(GCU+"fms")
        if api.get_scalar(MODE) != 0:
            raise RuntimeError("FMS keypad unavailable")
        send(e.MFD)
        popup = True
        send(SHOW)
        start = check("direct", capture=True)
        send(GCU+"cursor")
        if pounds:
            check("taxi", 7, True)
            for digit in "12":
                send(GCU+digit)
            edited = check("taxi_edit", 7)
            takeoff = edited[e.MOD+"wb_ramp_lb"] - edited[e.MOD+"wb_takeoff_lb"]
            if (edited[taxi] != 12 or abs(takeoff-12) > .002
                    or edited[e.MOD+"wb_ramp_lb"] != start[e.MOD+"wb_ramp_lb"]):
                raise RuntimeError("Taxi entry did not change takeoff independently")
            send(GCU+"ent")
            set_reserve()
        check("cursor", 0)
        for digit in "185":
            send(GCU+digit)
        edit = check("pilot", 0)
        if edit[wb.PILOT] != 185:
            raise RuntimeError("Keypad pilot entry")
        send(GCU+"ent")
        if pounds:
            check("copilot", 1)
            for _ in range(4):
                send(GCU+"outer_up")
        else:
            send(GCU+"outer_down")
            set_reserve()
            send(GCU+"outer_down")
        check("cargo", 5)
        for digit in "350":
            send(GCU+digit)
        check("overload", 5, True)
        send(GCU+"clr")
        check("cancel_value", 5)
        send(GCU+"cursor")
        check("before_undo")
        send(e.MFD_CMD+"softkey10")
        if api.get_scalar(e.STAGE) != 0:
            raise RuntimeError("Undo did not exit")
        send(SHOW)
        original = check("restored_load")
        restore = [wb.ZFW, wb.PILOT, RESERVE]
        if pounds:
            restore.extend([taxi, reserve_lb])
        if any(original[r] != start[r] for r in restore):
            raise RuntimeError("Load sheet not rolled back")
        # Confirm a review with no fuel change. This must never reset fuel used.
        send(e.MFD_CMD+"softkey11")
        if api.get_scalar(e.STAGE) != 0:
            raise RuntimeError("Confirm did not exit")
        log["status"] = "pass"
    finally:
        if api.get_scalar(e.STAGE):
            send(SHOW)
        if popup:
            send(e.MFD)
        if initial[MODE] == 2 and api.get_scalar(MODE) == 0:
            send(GCU+"com")
        t.pause(api, True, 8)
        after = log["after"] = api.get_batch(refs)
        wb.check_load(initial, after, log)
        if any(after[r] != initial[r] for r in (*e.RESTORE, *wb.MENU, MODE)):
            raise RuntimeError("Unexpected display state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--xplane", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(snapshots={}, captures={}, commands=[], status="incomplete")
    with (args.out/"evidence.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, workers=20) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], args.out)


if __name__ == "__main__":
    main()
