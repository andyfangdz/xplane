"""Check W&B against a disposable GPS Direct-To on the offshore simulator card.

Use only in a hidden Field session. No route files, user flight plans, or
simulator aircraft weights are written. End the session or reload the card
afterwards to discard the transient KLAX Direct-To.
"""
import argparse
import base64
import json
from pathlib import Path
import time

import engine_check as e
import trial as t
import wb_check as wb
from wb_entry import GCU, MODE, RESERVE, SHOW
from release import VERSION

GPS = "sim/cockpit2/radios/indicators/gps_"
IDENT = GPS+"nav_id"
DISTANCE = GPS+"dme_distance_nm"
FLIGHT = [IDENT, DISTANCE, GPS+"has_dme", GPS+"dme_time_min",
          "sim/cockpit/gps/destination_index", "sim/cockpit/radios/gps_sequencing",
          t.POS+"latitude", t.POS+"longitude"]


def nav_id(raw):
    value = raw[IDENT]
    data = base64.b64decode(value) if isinstance(value, str) else bytes(value)
    return data.split(b"\0")[0].decode().strip()


def run(api, args, log):
    api.refresh_catalogs()
    e.verify_aircraft(api)
    refs = sorted({*wb.READS, *FLIGHT, MODE, *(r for r in api.datarefs if r.startswith(e.MOD))})
    api.require_datarefs(refs)
    initial = log["initial"] = api.get_batch(refs)
    if (initial[e.MOD+"version"] != args.version or initial[e.SELECTED] != 1
            or initial[MODE] not in (0, 2) or wb.state(initial) != (0, 0, -1, 0)
            or e.check(initial, True) != "cruise" or nav_id(initial) not in ("", "KLAX")
            or abs(initial[t.POS+"latitude"]-32) > 1 or abs(initial[t.POS+"longitude"]+121) > 1):
        raise RuntimeError("Requires the paused offshore cruise fixture without an unrelated route")

    def key(cmd):
        api.command(cmd, .14)
        log["commands"].append(cmd)
        time.sleep(.38)

    def capture(label, overlay=0):
        raw = api.get_batch(refs)
        log["snapshots"][label] = record = dict(raw=raw)
        if (raw[e.OVERLAY] != overlay or not t.mode_ok({
                k:raw[t.REFS[k]] for k in ("servos", "heading_status", "vertical_mode", "alt_status")}, False)):
            raise RuntimeError(f"Unexpected page, keypad or autopilot mode at {label}")
        wb.check_load(initial, raw, record)
        e.screenshot(api, args.xplane/"Output/screenshots", args.out, label, log, paused=False)
        return raw

    def verify(raw, label):
        wb.check_plan(raw, log["snapshots"][label])
        if nav_id(raw) != "KLAX" or raw[e.MOD+"wb_estimated"] != 1:
            raise RuntimeError("No destination estimate")
        hours = raw[DISTANCE] / (raw[e.GS]/t.MPS)
        flow = raw[t.REFS["fuel_kg_s"]][0]*600/t.KG
        remaining_lb = (raw[e.FUEL+"init_kg"]-raw[e.FUEL+"sum_kg"])/t.KG
        fuel = remaining_lb-6*flow*hours
        expected = {"wb_ete_hr":hours,"wb_landing_fuel_lb":fuel,
                    "wb_landing_lb":raw[wb.ZFW]+fuel,"wb_excess_lb":fuel-6*raw[RESERVE]}
        log.setdefault("expected", []).append(expected)
        for name, value in expected.items():
            tolerance = .002 if name == "wb_ete_hr" else .3
            if abs(value-raw[e.MOD+name]) > tolerance:
                raise RuntimeError(f"Incorrect {name} for GPS route")

    popup = False
    try:
        t.pause(api, False, 8)
        time.sleep(1)
        if initial[MODE] == 2:
            key(GCU+"fms")
        if api.get_scalar(MODE) != 0:
            raise RuntimeError("FMS keypad unavailable")
        key(e.MFD)
        popup = True
        if not nav_id(initial):
            key(e.MFD_CMD+"direct")
            if api.get_scalar(e.OVERLAY) != 2:
                raise RuntimeError("Direct-To dialog unavailable")
            if api.get_scalar(MODE) != 0:
                key(GCU+"fms")
            for char in "KLAX":
                if api.get_scalar(e.OVERLAY) != 2:
                    raise RuntimeError("Lost Direct-To")
                api.command(GCU+char, .06)
                log["commands"].append(GCU+char)
                time.sleep(.12)
            capture("direct", 2)
            for _ in range(3):
                if api.get_scalar(e.OVERLAY) != 2:
                    break
                key(e.MFD_CMD+"ent")
            time.sleep(1)
        if api.get_scalar(MODE) != 0:
            key(GCU+"fms")
        nav = capture("map")
        if nav_id(nav) != "KLAX" or not 50 < nav[DISTANCE] < 220:
            raise RuntimeError("KLAX not active in GPS")
        key(SHOW)
        time.sleep(2)
        data = capture("destination")
        verify(data, "destination")
        if wb.state(data) != (0, 2, -1, 0):
            raise RuntimeError("Missing W&B page")
        if api.get_scalar(MODE) != 0:
            key(GCU+"fms")
        key(GCU+"cursor")
        key(GCU+"outer_down")
        if api.get_scalar(wb.FIELD) != 6:
            raise RuntimeError("No reserve cursor")
        for digit in ("2","0"):
            key(GCU+digit)
        if api.get_scalar(RESERVE) != 20 or api.get_scalar(wb.FIELD) != 6:
            raise RuntimeError("Incorrect reserve")
        key(GCU+"ent")
        key(GCU+"cursor")
        low = capture("low_reserve")
        verify(low, "low_reserve")
        if low[e.MOD+"wb_excess_lb"] >= 0:
            raise RuntimeError("No reserve deficit")
        key(e.MFD_CMD+"softkey10")
        log["status"] = "pass"
    finally:
        if api.get_scalar(e.STAGE):
            key(SHOW)
        if api.get_scalar(e.OVERLAY) == 2:
            key(e.CLEAR)
        if popup:
            key(e.MFD)
        if initial[MODE] == 2 and api.get_scalar(MODE) == 0:
            key(GCU+"com")
        t.pause(api, True, 8)
        after = log["after"] = api.get_batch(refs)
        wb.check_load(initial, after, log)
        if any(after[r] != initial[r] for r in (*e.RESTORE, *wb.MENU, MODE, RESERVE)):
            raise RuntimeError("Unexpected display state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--xplane", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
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
