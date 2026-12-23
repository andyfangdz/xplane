"""Check W&B against a disposable GPS Direct-To on the offshore simulator card.

Use only in a hidden Field session. No route files, user flight plans, or
simulator aircraft weights are written. End the session or reload the card
afterwards to discard the transient KLAX Direct-To.
"""
import argparse
from contextlib import contextmanager
import base64
import json
from pathlib import Path
import time

import display_card as d
import engine_check as e
import trial as t
import wb_check as wb
from wb_entry import GCU, MODE, RESERVE, SHOW
from release import VERSION
from lifecycle import field_path

GPS = "sim/cockpit2/radios/indicators/gps_"
IDENT = GPS+"nav_id"
DISTANCE = GPS+"dme_distance_nm"
BACKUP = d.REFS["backup"]
FAILURES = ["sim/operation/failures/rel_gps"+k for k in ("", "2")]
PRACTICE = [t.MOD+"fault_gps"+k for k in ("1", "2")]
SOLUTION = t.MOD+"gps_solution"
DEST = t.MOD+"eis_dest_gal"
INIT, USED = e.FUEL+"init_kg", e.FUEL+"sum_kg"
FLIGHT = [IDENT, DISTANCE, GPS+"has_dme", GPS+"dme_time_min",
          "sim/cockpit/gps/destination_index", "sim/cockpit/radios/gps_sequencing",
          t.POS+"latitude", t.POS+"longitude"]


def nav_id(raw):
    value = raw[IDENT]
    data = base64.b64decode(value) if isinstance(value, str) else bytes(value)
    return data.split(b"\0")[0].decode().strip()


def run(api, args, log):
    api.refresh_catalogs()
    e.verify_aircraft(api, field_path(args.acf, args.version))
    extra = [BACKUP, *FAILURES, DEST] if args.systems else []
    refs = sorted({*wb.READS, *FLIGHT, *extra, MODE, *(r for r in api.datarefs if r.startswith(e.MOD))})
    api.require_datarefs(refs)
    initial = log["initial"] = api.get_batch(refs)
    if (initial[e.MOD+"version"] != args.version or initial[e.SELECTED] != 1
            or initial[MODE] not in (0, 2) or wb.state(initial) != (0, 0, -1, 0)
            or e.check(initial, True) != "cruise" or nav_id(initial) not in ("", "KLAX")
            or abs(initial[t.POS+"latitude"]-32) > 1 or abs(initial[t.POS+"longitude"]+121) > 1):
        raise RuntimeError("Requires the paused offshore cruise fixture without an unrelated route")

    split = args.systems and SOLUTION in initial
    if split and any(r not in api.commands or initial.get(r) != 0 for r in PRACTICE):
        raise RuntimeError("Practice receiver faults unavailable or already active")
    target_kg = None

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
        wb.check_load(initial, raw, record, expected_init_kg=target_kg)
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

    @contextmanager
    def interrupt(ref):
        if api.get_scalar(ref) != 0:
            raise RuntimeError("Receiver no longer serviceable at test entry")
        try:
            practice = ref in PRACTICE
            if practice:
                if any(api.get_scalar(r) for r in FAILURES):
                    raise RuntimeError("Unexpected native receiver failure")
                key(ref)
            else:
                api.set_dataref(ref, 6)
            time.sleep(.85)
            if api.get_scalar(ref) != (1 if practice else 6):
                raise RuntimeError("Receiver did not fail")
            yield
        finally:
            if practice:
                if api.get_scalar(ref) == 1:
                    key(ref)
            elif api.get_scalar(ref) == 6:
                api.set_dataref(ref, 0)
            time.sleep(1.)
            if api.get_scalar(ref) != 0:
                raise RuntimeError("Receiver not restored")

    def match_load():
        """Enter the known fixture load through the bezel, never by changing the tanks."""
        nonlocal target_kg
        old = log["snapshots"]["destination"]["raw"]
        original = old[INIT]/(6*t.KG)
        actual = (sum(old[t.REFS["fuel"]])+old[USED])/(6*t.KG)
        discrepancy = old[t.REFS["kg"]]/t.KG - old[e.MOD+"wb_current_lb"]
        if (abs(actual-36.) > .02 or abs(original-28.) > .02 or abs(discrepancy-48.) > .12
                or old[e.MOD+"wb_reserve_lb"] != 0):
            raise RuntimeError("This recovery drill needs the 36 gal load and 28 gal initial fixture")
        if api.get_scalar(e.EIS) or api.get_scalar(e.STAGE) or api.get_scalar(e.OVERLAY):
            raise RuntimeError("Return to the map before matching fuel")
        key(e.KEY)
        if api.get_scalar(e.EIS) != 3:
            raise RuntimeError("No ENGINE page")
        key(e.FUEL_WB)
        if api.get_scalar(e.STAGE) != 1:
            raise RuntimeError("Fuel initialization unavailable")
        key(e.TABS)
        key(wb.NEXT)  # 26 + one outer detent of 10
        entered = capture("correct_initial")
        if (wb.state(entered) != (3, 1, -1, 0)
                or abs(entered[e.MOD+"eis_fuel_initial_gal"]-36.) > .001
                or abs(entered[e.MOD+"eis_fuel_added_gal"]-8.) > .001):
            raise RuntimeError("Incorrect MFD entry")
        key(e.FUEL_WB)
        staged = capture("correct_preview")
        if (wb.state(staged) != (3, 2, -1, 0)
                or abs(staged[e.MOD+"wb_current_lb"]-staged[t.REFS["kg"]]/t.KG) > .12
                or abs(staged[e.MOD+"wb_ramp_lb"]-staged[wb.ZFW]-216) > .02):
            raise RuntimeError("Preview does not match the fuel load")
        now = api.get_batch(refs)
        if (wb.state(now) != (3, 2, -1, 0) or abs(now[e.MOD+"eis_fuel_initial_gal"]-36.) > .001
                or e.check(now, False) != "cruise" or now[INIT] != initial[INIT]):
            raise RuntimeError("Invalid commit state")
        target_kg = 36*6*t.KG
        key(e.FUEL_WB)
        committed = capture("correct_confirm")
        if wb.state(committed) != (0, 0, -1, 0) or committed[USED] < now[USED]-.0001:
            raise RuntimeError("Wrong exit or fuel counter reset")
        key(SHOW)
        time.sleep(1.)
        checked = capture("matched")
        verify(checked, "matched")
        difference = checked[t.REFS["kg"]]/t.KG - checked[e.MOD+"wb_current_lb"]
        if abs(difference) > .12:
            raise RuntimeError("Unexpected difference after entering matching initial fuel")
        log["match"] = dict(before_lb=discrepancy, after_lb=difference,
                            used_before_kg=now[USED], used_after_kg=committed[USED])
        key(e.MFD_CMD+"softkey10")

    def system_strip():
        """Check the same route in reversion, with an independent fuel calculation."""
        gps1, gps2 = FAILURES
        if any(api.get_scalar(r) for r in FAILURES) or api.get_raw(BACKUP) != [0, 0]:
            raise RuntimeError("Pre-existing receiver failure or display reversion")

        def check(label, paths, practice=False):
            solution = 0 if split and not practice and paths == 2 else paths
            deadline = time.monotonic() + 14
            while time.monotonic() < deadline:
                if api.get_scalar(e.MOD+"gps_sources") == paths:
                    current = api.get_scalar(DEST)
                    if (current == -9999) == (solution == 0):
                        break
                time.sleep(.2)
            s = capture(label)
            if (s[BACKUP] != [1, 1] or s[e.MOD+"eis_backup_mfd"] != 2
                    or s[e.MOD+"gps_sources"] != paths or s[e.MOD+"eis_map_inhg"] <= 0
                    or s[e.MOD+"fuel_endurance_hr"] <= 0):
                raise RuntimeError("Lost display or source at "+label)
            if split and s[SOLUTION] != solution:
                raise RuntimeError("Unexpected navigation source at "+label)
            if solution == 0:
                if not (s[DEST] == -9999 and s[e.MOD+"fuel_economy"] == s[e.MOD+"fuel_range_nm"] == -1):
                    raise RuntimeError("Stale fuel calculations after losing the GPS solution")
                return
            if nav_id(s) != "KLAX" or not 50 < s[DISTANCE] < 220:
                raise RuntimeError("No active KLAX leg at "+label)
            hours = s[DISTANCE]/(s[e.GS]/t.MPS)
            gallons = (s[e.FUEL+"init_kg"]-s[e.FUEL+"sum_kg"])/(6*t.KG)
            gph = s[t.REFS["fuel_kg_s"]][0]*600/t.KG
            expected = gallons-hours*gph
            log["snapshots"][label]["forecast"] = dict(ete_hr=hours, gph=gph, remaining=gallons,
                                                       expected=expected, actual=s[DEST])
            if not abs(s[DEST]-expected) <= .05:
                raise RuntimeError(f"{label} predicted {expected} gal, got {s[DEST]}")

        try:
            key(d.BACKUP)
            if api.get_raw(BACKUP) != [1, 1]:
                raise RuntimeError("Reversion not engaged")
            key(e.KEY)
            if api.get_scalar(e.MOD+"eis_backup_mfd") != 1:
                raise RuntimeError("ENGINE submenu expected")
            key(e.FULL_TANKS)  # The same bezel position is SYSTEM here.
            check("system_both", 3)
            with interrupt(gps1):
                check("gps2_only", 2)
                with interrupt(gps2):
                    check("no_receiver", 0)
                check("gps2_restored", 2)
            check("both_restored", 3)
            with interrupt(gps2):
                check("gps1_only", 1)
            check("system_restored", 3)
            if split:
                # Recover the primary first. This catches a self-latched
                # rel_gps after a plugin-initiated dual outage.
                with interrupt(PRACTICE[1]):
                    check("practice_gps1", 1, True)
                    with interrupt(PRACTICE[0]):
                        check("practice_lost", 0, True)
                    check("practice_gps1_back", 1, True)
                with interrupt(PRACTICE[0]):
                    check("practice_gps2", 2, True)
                check("practice_restored", 3, True)
            key(e.FUEL_WB)  # Back.
        finally:
            if api.get_raw(BACKUP) != [0, 0]:
                key(d.BACKUP)
            if (api.get_raw(BACKUP) != [0, 0] or any(api.get_scalar(r) for r in FAILURES)
                    or (split and any(api.get_scalar(r) for r in PRACTICE))):
                raise RuntimeError("Did not restore navigation inputs")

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
        key(GCU+("outer_up" if args.version >= 139 else "outer_down"))
        if api.get_scalar(wb.FIELD) != 6:
            raise RuntimeError("No reserve cursor")
        # A modern trial can initialize with the full fixture load. Choose
        # a reserve larger than the positive forecast, up to usable capacity.
        reserve = 56 if args.version >= 139 else 20
        for digit in str(6*reserve if args.version >= 139 else reserve):
            key(GCU+digit)
        if api.get_scalar(RESERVE) != reserve or api.get_scalar(wb.FIELD) != 6:
            raise RuntimeError("Incorrect reserve")
        key(GCU+"ent")
        key(GCU+"cursor")
        low = capture("low_reserve")
        verify(low, "low_reserve")
        if low[e.MOD+"wb_excess_lb"] >= 0:
            raise RuntimeError("No reserve deficit")
        if args.systems:
            if any(api.get_scalar(r) for r in FAILURES) or api.get_raw(BACKUP) != [0, 0]:
                raise RuntimeError("Expected two live GPS receivers on the map")
            def lost_estimate(label, mask):
                lost = capture(label)
                if (lost[e.MOD+"gps_sources"] != mask or lost[e.MOD+"wb_estimated"]
                        or lost.get(SOLUTION, 0) or lost[e.MOD+"wb_ete_hr"] != -1 or lost[DEST] != -9999
                        or lost[RESERVE] != reserve or wb.state(lost) != (0, 2, -1, 0)
                        or any(lost[e.MOD+"wb_"+k] for k in ("landing_lb", "landing_fuel_lb", "excess_lb"))):
                    raise RuntimeError("Stale load estimate or lost entries after GPS loss")
                wb.check_plan(lost, log["snapshots"][label])

            if split:
                with interrupt(PRACTICE[0]):
                    verify(capture("wb_practice_gps2"), "wb_practice_gps2")
                    with interrupt(PRACTICE[1]):
                        lost_estimate("wb_practice_lost", 0)
                    verify(capture("wb_practice_gps2_back"), "wb_practice_gps2_back")
            with interrupt(FAILURES[0]):
                if split:
                    lost_estimate("wb_native_dr", 2)
                with interrupt(FAILURES[1]):
                    lost_estimate("wb_lost", 0)
            deadline = time.monotonic() + 14.
            while time.monotonic() < deadline and api.get_scalar(e.MOD+"wb_estimated") != 1:
                time.sleep(.2)
            restored = capture("wb_restored")
            verify(restored, "wb_restored")
            if restored[RESERVE] != reserve or restored[e.MOD+"gps_sources"] != 3:
                raise RuntimeError("Reserve or receivers did not recover")
        key(e.MFD_CMD+"softkey10")
        if args.match_load:
            match_load()
        if args.systems:
            if api.get_scalar(e.STAGE):
                raise RuntimeError("Sheet did not close")
            system_strip()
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
        if target_kg is not None:
            # Undo the test-specific initial entry while paused. Counter and
            # per-engine consumption must keep the actual fuel burned.
            api.set_dataref(INIT, initial[INIT])
        after = log["after"] = api.get_batch(refs)
        wb.check_load(initial, after, log)
        if any(after[r] != initial[r] for r in (*e.RESTORE, *wb.MENU, MODE, RESERVE)):
            raise RuntimeError("Unexpected display state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH)
    parser.add_argument("--xplane", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--systems", action="store_true",
                        help="Also check backup System with both, one and no usable receiver")
    parser.add_argument("--match-load", action="store_true",
                        help="Correct a deliberately different totalizer through FUEL-W&B")
    args = parser.parse_args()
    if (args.systems or args.match_load) and (args.version < 139 or args.acf == t.PATH):
        parser.error("Use a separate 1.39 or later trial for the receiver or load drills")
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(snapshots={}, captures={}, commands=[], status="incomplete", acf=args.acf, version=args.version)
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
