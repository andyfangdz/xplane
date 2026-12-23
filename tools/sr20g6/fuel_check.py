"""Exercise ENT confirmation after the stationary engine check in a dedicated hidden session."""
import argparse
import json
from pathlib import Path
import time

import engine_check as e
import trial as t
import wb_check as wb
from lifecycle import field_path
from release import VERSION


def run(api, args, log):
    """Match SR20 trainer fuel entry with independently sampled quantities."""
    api.refresh_catalogs()
    e.verify_aircraft(api, field_path(args.acf, args.version))
    init, used = (e.FUEL + n for n in ("init_kg", "sum_kg"))
    entered, added, counted, remaining = (e.MOD+"eis_"+name+"_gal" for name in
                                         ("fuel_initial", "fuel_added", "used", "remaining"))
    refs = sorted({*wb.READS, *(k for k in api.datarefs if k.startswith(e.MOD))})
    api.require_datarefs([*refs, entered, added, counted, remaining])
    before = log["before"] = api.get_batch(refs)
    if (before[e.MOD+"version"] != args.version or e.check(before, True) != "parked"
            or before[e.SELECTED] != 1 or wb.state(before) != (0, 0, -1, 0)
            or before[e.ASSIST_ON] or before[e.DECLUTTER_ON]):
        raise RuntimeError("Requires paused idle with custom gauges on map")
    original = before[init]/(6*t.KG)
    if not (0 < original <= 56.001 and before[used] > .01 and abs(original-26) > .01):
        raise RuntimeError("Need a partly used totalizer with initial fuel away from tabs")
    visits = log["snapshots"] = {}
    log.update(captures={}, commands=[])
    popup = False
    expected_state = wb.state(before)
    target = before[init]

    def key(cmd):
        api.command(cmd, .15)
        log["commands"].append(cmd)
        time.sleep(.5)

    def step(label, cmd, stage, proposed=-1., change=0., *, page=3, photo=False, commit=False):
        nonlocal expected_state, target
        now = api.get_batch(refs)
        if e.check(now, False) != "parked" or wb.state(now) != expected_state:
            raise RuntimeError(f"{label} lost the expected menu before the keypress")
        wb.check_load(before, now, {}, expected_init_kg=target)
        if commit and (expected_state != (3, 2, -1, 0) or abs(now[entered]-26) > .001):
            raise RuntimeError("Unverified confirmation state")
        key(cmd)
        if commit:
            target = 26*6*t.KG
        raw = api.get_batch(refs)
        visits[label] = record = dict(raw=raw)
        expected_state = (page, stage, -1, 0)
        if (e.check(raw, False) != "parked" or raw[e.SELECTED] != 1
                or wb.state(raw) != expected_state):
            raise RuntimeError(f"{label} expected {expected_state}, got {wb.state(raw)}")
        wb.check_load(before, raw, record, expected_init_kg=target)
        measured = raw[used]/(6*t.KG)
        expected = record["expected"] = {entered:proposed, added:change,
                                        counted:measured, remaining:max(0., target/(6*t.KG)-measured)}
        if stage == 2:
            zfw = raw[wb.ZFW]
            expected.update({e.MOD+"wb_ramp_lb":zfw+6*proposed,
                             e.MOD+"wb_current_lb":zfw+6*max(0., proposed-measured),
                             e.MOD+"wb_takeoff_lb":zfw+max(0., 6*proposed-9)})
        for ref, value in expected.items():
            # The Web API may span a totalizer tick.
            tol = .035 if ref.endswith("_lb") else .004 if ref in (counted, remaining) else .001
            if not abs(raw[ref]-value) <= tol:
                raise RuntimeError(f"{label} {ref} expected {value}, got {raw[ref]}")
        if photo and args.xplane:
            e.screenshot(api, args.xplane/"Output/screenshots", args.out, label, log, paused=False)

    undo = e.MFD_CMD+"softkey10"
    ent = e.MFD_CMD+"ent"
    try:
        t.pause(api, False, 8)
        time.sleep(1.)
        if args.xplane:
            key(e.MFD)
            popup = True
        step("engine", e.KEY, 0)
        step("initial", e.FUEL_WB, 1, original, photo=True)
        step("full", e.FULL_TANKS, 1, 56., 56.-original)
        step("tabs", e.TABS, 1, 26., 26.-original, photo=True)
        step("undo", undo, 1, original, photo=True)
        step("tabs_again", e.TABS, 1, 26., 26.-original)
        step("review", ent, 2, 26., photo=True)
        step("back_to_fuel", e.MFD_CMD+"softkey7", 1, 26.)
        step("change", e.FULL_TANKS, 1, 56., 30.)
        step("undo_again", undo, 1, 26., photo=True)
        step("before_confirm", e.FUEL_WB, 2, 26.)
        step("confirmed", e.FUEL_WB, 0, page=0, commit=True, photo=True)
        step("reopen_engine", e.KEY, 0, photo=True)
        step("reopen_fuel", e.FUEL_WB, 1, 26., photo=True)
        step("check_weight", ent, 2, 26.)
        step("ent_confirm", ent, 0, page=0)
    finally:
        try:
            if api.get_scalar(e.STAGE):
                key(e.CLEAR)
            if api.get_scalar(e.EIS) == 3 and not api.get_scalar(e.STAGE):
                key(e.KEY)
            if popup:
                key(e.MFD)
        finally:
            t.pause(api, True, 8)
            if abs(api.get_scalar(init)-before[init]) > .0001:
                # Only the ramp quantity was touched. Preserve all measured burn.
                api.set_dataref(init, before[init])
            after = log["restored"] = api.get_batch(refs)
            wb.check_load(before, after, log)
            if any(after[r] != before[r] for r in (*e.RESTORE, *wb.MENU)):
                raise RuntimeError("Unexpected panel after fuel card")
    log["status"] = "pass"


def legacy_run(api, args, log):
    api.refresh_catalogs()
    e.verify_aircraft(api, field_path(args.acf, args.version))
    init, used, engine = [e.FUEL + n for n in ("init_kg", "sum_kg", "sum_engine_kg")]
    tanks = t.REFS["fuel"]
    refs = [*e.GUARD, e.STAGE, e.ASSIST_ON, e.DECLUTTER_ON, init, used, engine, tanks]
    api.require_datarefs(refs)
    before = log["before"] = api.get_batch(refs)
    if (before[e.MOD+"version"] != args.version or e.check(before, True) != "parked"
            or not before[e.SELECTED] or before[e.EIS]
            or any(before[r] for r in (e.STAGE, e.ASSIST_ON, e.DECLUTTER_ON))):
        raise RuntimeError("Parked on the map with custom gauges required")

    def snapshot(stage):
        raw = api.get_batch(refs)
        if (e.check(raw, False) != "parked" or raw[e.STAGE] != stage or raw[e.EIS] != 3
                or not raw[e.SELECTED]):
            raise RuntimeError("Flight or fuel editor state changed")
        return raw

    def key(cmd):
        api.command(cmd, .18)
        time.sleep(.45)

    try:
        t.pause(api, False, 8)
        time.sleep(1)
        key(e.KEY)
        snapshot(0)
        key(e.FUEL_WB)
        snapshot(1)
        key(e.TABS)
        snapshot(1)
        key(e.MFD_CMD+"ent")
        log["review"] = snapshot(2)
        key(e.MFD_CMD+"ent")
        result = log["confirmed"] = snapshot(0)
        burn = sum(before[tanks])-sum(result[tanks])
        if (abs(result[init]-26*6*t.KG) > .001 or not 0 <= result[used] < .01
                or abs(result[engine][0]-result[used]) > .001 or not -.001 < burn < .05):
            raise RuntimeError("Unexpected initialization, used fuel or tank mass")
    finally:
        try:
            if api.get_scalar(e.STAGE) != 0:
                key(e.CLEAR)
            if api.get_scalar(e.EIS) == 3 and api.get_scalar(e.STAGE) == 0:
                key(e.KEY)
        finally:
            t.pause(api, True, 8)
            now = api.get_batch(refs)
            burn = sum(before[tanks])-sum(now[tanks])
            if not -.001 < burn < .1:
                raise RuntimeError("Unexpected physical fuel change")
            if abs(now[init]-before[init]) > .0001:
                # Reconcile only the three totalizer registers. Preserve the
                # fuel burned while the engine ran, including after reset.
                api.set_dataref(engine, [before[engine][0]+burn, *before[engine][1:]])
                api.set_dataref(used, before[used]+burn)
                api.set_dataref(init, before[init])
            after = log["restored"] = api.get_batch(refs)
            if (any(after[r] != before[r] for r in (*e.RESTORE, e.STAGE))
                    or abs(after[init]-before[init]) > .0001
                    or abs(after[used]-before[used]-burn) > .002
                    or abs(after[engine][0]-before[engine][0]-burn) > .002):
                raise RuntimeError("Totalizer or display not restored")
    log["status"] = "pass"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--acf", default=t.PATH)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--xplane", type=Path, help="Simulator root for optional popup captures")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    log = {"status": "incomplete"}
    with (args.out/"fuel.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, workers=16) as api:
                (run if args.version >= 139 else legacy_run)(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], args.out)


if __name__ == "__main__":
    main()
