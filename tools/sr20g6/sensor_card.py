"""Exercise Field EIS flags and canceled fuel edits during real sensor failures.

Use a dedicated hidden trial on the paused map after a stationary idle card.
No Confirm, fuel reset, maintenance command or aircraft mass write is used.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import time

import engine_check as e
import trial as t
import wb_check as wb
from lifecycle import field_path, verify_aircraft


FAILED = t.MOD+"eis_failed_inputs"
ENTERED = t.MOD+"eis_fuel_initial_gal"
ADDED = t.MOD+"eis_fuel_added_gal"
USED = t.MOD+"eis_used_gal"
REMAINING = t.MOD+"eis_remaining_gal"
RAMP = t.MOD+"wb_ramp_lb"
CURRENT = t.MOD+"wb_current_lb"
FUEL = e.MFD_CMD+"softkey7"
CHANNELS = {
    "gea": "g_gea", "adc1": "adc_comp", "adc2": "adc_comp_2",
    "oat1": "g_oat", "oat2": "tat_2", "rpm": "RPM_ind_0", "map": "MP_ind_0",
    "flow": "FF_ind0", "qty": "g_fuel", "oil_t": "oilt_ind_0",
    "oil_p": "oilp_ind_0", "cht": "CHT_ind_0", "egt": "EGT_ind_0",
}
FAIL = {k: "sim/operation/failures/rel_"+v for k, v in CHANNELS.items()}
CASES = [
    ("adc1", 0), ("adc2", 0), ("adc1 adc2", 6), ("oat1", 0), ("oat2", 0),
    ("adc1 oat2", 4), ("adc2 oat1", 4), ("oat1 oat2", 4),
    ("rpm", 8), ("map", 16), ("flow", 32), ("qty", 64), ("oil_t", 128),
    ("oil_p", 256), ("cht", 512), ("egt", 1024), ("gea", 1),
]


@contextmanager
def failure(api, pair):
    """Own only the faults this card selected, and unwind partial application."""
    refs = [FAIL[k] for k in pair.split()]
    if any(api.get_scalar(ref) != 0 for ref in refs):
        raise RuntimeError("Existing scheduled or active failure")
    changed = []
    try:
        for ref in refs:
            changed.append(ref)
            api.set_dataref(ref, 6)
        time.sleep(.53)
        yield
    finally:
        errors = []
        for ref in reversed(changed):
            try:
                if api.get_scalar(ref) == 6:
                    api.set_dataref(ref, 0)
                if api.get_scalar(ref) != 0:
                    errors.append(ref)
            except Exception as exc:
                errors.append(f"{ref} {exc!r}")
        time.sleep(.43)
        if errors:
            raise RuntimeError(f"Failure restoration incomplete {errors}")


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, field_path(args.acf, args.version))
    refs = sorted({*wb.READS, e.SHAFT_SPEED, *FAIL.values(), FAILED, ENTERED, ADDED, USED, REMAINING,
                   RAMP, CURRENT, *(k for k in api.datarefs if k.startswith(t.MOD))})
    api.require_datarefs(refs)
    for cmd in {*wb.COMMANDS, FUEL, e.TABS, e.ASSIST, e.DECLUTTER}:
        if cmd not in api.commands:
            raise RuntimeError(f"Missing {cmd}")
    start = log["before"] = api.get_batch(refs)
    if (start[t.MOD+"version"] != args.version or e.check(start, True) != "parked"
            or wb.state(start) != (0, 0, -1, 0) or start[e.SELECTED] != 1
            or any(start[r] for r in (*FAIL.values(), FAILED, e.ASSIST_ON, e.DECLUTTER_ON))):
        raise RuntimeError("Requires healthy paused idle with custom gauges on map")
    split = t.MOD+"adc_source" in start
    if split and start[t.MOD+"adc_source"] != 1:
        raise RuntimeError("Start this drill on ADC1")
    gallons = start[e.FUEL+"init_kg"]/(6*t.KG)
    if not 0 < gallons <= 56.001 or abs(gallons-26) < .1:
        raise RuntimeError("Need a valid initial quantity away from Tabs")
    popup = False
    prior = start

    def command(cmd):
        api.command(cmd, .15)
        log["commands"].append(cmd)
        time.sleep(.32)

    def panel(raw, expected):
        mode = e.check(raw, False, tach_failed=raw[FAIL["rpm"]] == 6)
        if (mode != "parked" or raw[e.SELECTED] != 1
                or wb.state(raw) != expected or raw[t.MOD+"version"] != args.version):
            raise RuntimeError(f"Expected {expected}, got {wb.state(raw)}")

    def step(label, cmd=None, *, mask=0, faults="", stage=0, cursor=-1, declutter=0,
             proposed=None, delta=0., seat=None, photo=False):
        nonlocal prior
        running = {FAIL[k] for k in faults.split()}
        if cmd:
            pre = api.get_batch([*wb.PRE_KEY, e.SHAFT_SPEED, *FAIL.values(), FAILED])
            panel(pre, wb.state(prior))
            wb.check_load(start, pre, {})
            if pre[FAILED] != mask or any(pre[r] != (6 if r in running else 0) for r in FAIL.values()):
                raise RuntimeError(f"{label} sensor state changed before key")
            if ((cmd == wb.ENTER and wb.state(pre) != (3, 2, 0, 0))
                    or (cmd == e.FUEL_WB and pre[e.STAGE] not in (0, 1))):
                raise RuntimeError(f"{label} refusing a possible fuel confirmation")
            command(cmd)
        raw = api.get_batch(refs)
        log["snapshots"][label] = record = dict(raw=raw)
        panel(raw, (3, stage, cursor, 0))
        wb.check_load(start, raw, record)
        if raw[FAILED] != mask or any(raw[r] != (6 if r in running else 0) for r in FAIL.values()):
            raise RuntimeError(f"{label} sensor state {raw[FAILED]}, expected {mask}")
        if raw[e.ASSIST_ON] or raw[e.DECLUTTER_ON] != declutter:
            raise RuntimeError(f"{label} unexpected ASSIST or declutter state")
        for name, dependencies in (("power_pct", 1|2|8|16), ("map_inhg", 1|16), ("oil_psi", 1|256)):
            value = raw[t.MOD+"eis_"+name]
            if not (value == -1 if mask & dependencies else value > 0):
                raise RuntimeError(f"{label} unexpected {name} {value}")
        if mask & 32:
            if raw[USED] != -1 or raw[REMAINING] != -1:
                raise RuntimeError(f"{label} unflagged fuel calculation")
        elif min(raw[USED], raw[REMAINING]) < 0 or abs(raw[USED]+raw[REMAINING]-gallons) > .004:
            raise RuntimeError(f"{label} inconsistent totalizer display")
        expected = {ENTERED: -1 if not stage or mask & 32 else proposed, ADDED: delta}
        if stage == 2:
            expected[RAMP] = raw[wb.ZFW]+6*proposed
            expected[CURRENT] = 0 if mask & 32 else raw[wb.ZFW]+6*(proposed-raw[USED])
        if seat is not None:
            expected[wb.PILOT] = seat
        record["expected"] = expected
        for ref, value in expected.items():
            if not abs(raw[ref]-value) <= (.035 if ref.endswith("_lb") else .001):
                raise RuntimeError(f"{label} {ref} expected {value}, got {raw[ref]}")
        prior = raw
        if photo:
            e.screenshot(api, args.xplane/"Output/screenshots", args.out, label, log, paused=False)
        print(label, int(mask), wb.state(raw), flush=True)
        return raw

    def edit():
        step("fuel", e.FUEL_WB, stage=1, proposed=gallons)
        step("tabs", e.TABS, stage=1, proposed=26., delta=26.-gallons)
        review = dict(stage=2, proposed=26.)
        pilot = step("review", e.FUEL_WB, **review)[wb.PILOT]
        # Knob detents start from the displayed integer, even if the
        # imported front station carried a fraction of a pound.
        incremented = int(pilot+.5)+1
        step("taxi", wb.CURSOR, cursor=7, **review)
        step("reserve", wb.NEXT, cursor=6, **review)
        step("pilot", wb.NEXT, cursor=0, **review)
        step("increase", e.PLUS_ONE, cursor=0, **review)
        step("copilot", wb.ENTER, cursor=1, seat=incremented, **review)
        step("close_cursor", wb.CURSOR, seat=incremented, photo=True, **review)
        failed = dict(mask=32, faults="flow")
        restored = dict(stage=2, proposed=gallons, seat=incremented)
        with failure(api, "flow"):
            step("flow_lost", photo=True, **failed, **restored)
            step("blocked_fuel", FUEL, **failed, **restored)
        step("flow_returned", photo=True, **restored)
        step("discarded", FUEL, stage=1, proposed=gallons, photo=True)
        step("cancel", e.CLEAR)
        with failure(api, "flow"):
            step("direct", e.FUEL_WB, stage=2, proposed=gallons, seat=pilot, **failed)
        step("direct_returned", stage=2, proposed=gallons, seat=pilot)
        step("direct_fuel", FUEL, stage=1, proposed=gallons)
        step("direct_cancel", e.CLEAR)
        step("again", e.FUEL_WB, stage=1, proposed=gallons)
        step("again_tabs", e.TABS, stage=1, proposed=26., delta=26.-gallons)
        with failure(api, "flow"):
            step("fail_in_editor", stage=2, proposed=gallons, seat=pilot, **failed)
        step("back_to_fuel", FUEL, stage=1, proposed=gallons)
        step("cancel_after_flow", e.CLEAR)
        step("before_gea", e.FUEL_WB, stage=1, proposed=gallons)
        step("before_gea_tabs", e.TABS, stage=1, proposed=26., delta=26.-gallons)
        with failure(api, "gea"):
            step("gea_cancels", mask=1, faults="gea", photo=True)
            step("blocked_entry", e.FUEL_WB, mask=1, faults="gea")
        step("gea_returned", e.FUEL_WB, stage=1, proposed=gallons)
        step("final_cancel", e.CLEAR)

    def instruments():
        for faults, mask in CASES:
            if split:
                mask = {"adc1": 6, "oat1": 4, "adc1 oat2": 6}.get(faults, mask)
            name = faults.replace(" ", "_")
            with failure(api, faults):
                photo = (faults in ("adc1", "adc2", "oat1", "oat2") if split else False)
                step(name, mask=mask, faults=faults, photo=photo or (bool(mask) and name not in
                     ("adc1_oat2", "adc2_oat1")))
                if faults in ("gea", "egt", "flow"):
                    args_on = dict(mask=mask, faults=faults, declutter=1)
                    step(name+"_declutter", e.DECLUTTER, **args_on)
                    step(name+"_blank", e.ASSIST, **args_on)
                    step(name+"_all", e.DECLUTTER, mask=mask, faults=faults)
            step(name+"_returned")

    try:
        t.pause(api, False, 8)
        time.sleep(1.)
        command(e.MFD)
        popup = True
        step("engine", e.KEY, photo=True)
        (edit if args.editor else instruments)()
        step("normal", photo=True)
    finally:
        try:
            for _ in range(3):
                if not api.get_scalar(e.STAGE):
                    break
                command(e.CLEAR)
            if api.get_scalar(e.EIS) == 3 and not api.get_scalar(e.STAGE):
                if api.get_scalar(e.ASSIST_ON):
                    command(e.ASSIST)
                if api.get_scalar(e.DECLUTTER_ON):
                    command(e.DECLUTTER)
                command(e.KEY)
            if popup:
                command(e.MFD)
        finally:
            t.pause(api, True, 8)
            after = log["restored"] = api.get_batch(refs)
            wb.check_load(start, after, log)
            if any(after[k] != start[k] for k in (*e.RESTORE, *wb.MENU, *FAIL.values(), FAILED)):
                raise RuntimeError("Panel or failures were not restored")
    log["status"] = "pass"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--version", required=True, type=int, choices=(139,))
    p.add_argument("--acf", required=True)
    p.add_argument("--editor", action="store_true", help="Interrupt fuel and W&B edits")
    args = p.parse_args()
    if not t.field_trial(args.acf, args.version):
        p.error("Use a separate matching Field trial")
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(version=args.version, acf=args.acf, status="incomplete", snapshots={},
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"sensors.json").open("x", encoding="utf8") as f:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, f, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
