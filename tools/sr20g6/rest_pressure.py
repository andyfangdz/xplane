"""Check stopped and running MAP in an isolated 1.38 simulator trial.

Read local absolute pressure at the aircraft independently of the engine,
Field sensor and EIS. Only the optional panel test interrupts the MAP sensor.
The optional start uses the existing cold-start and idle card. Never write
pressure readings, engine state, position or cockpit barometer settings.
"""
import argparse
from contextlib import contextmanager
import hashlib
from itertools import pairwise
import json
import math
from pathlib import Path
import re
from statistics import median
import sys
import time

import capture
import display_card as panel
import idle_load
import reference_pressure
import start_card as sc
import trial as t

PA_PER_INHG = 3386.39
STD = 1013.25
FAIL = "sim/operation/failures/rel_MP_ind_0"
WEATHER = ["sim/weather/region/"+k for k in ("sealevel_pressure_pas", "qnh_pas")]
REFS = dict(idle_load.PRESSURE, map_inhg=t.REFS["map_inhg"], eis_map_inhg=t.MOD+"eis_map_inhg",
            mp_fault=FAIL, gea_fault=panel.FAULTS["gea"], elev_m=t.REFS["elevation_m"],
            eis_registered=t.MOD+"eis_registered", eis_selected=t.MOD+"eis_selected")
VALUES = ("ambient_pa", "pressure_alt_ft", "elev_m", "map_inhg", "field_map_inhg", "gauge_map_inhg",
          "eis_map_inhg", "rpm", "groundspeed", "applied", "drift_m", "time")
PANELS = ("map_strip", "map_dial", "map_failed", "map_repaired")
EDITOR = dict(fuel_stage=t.MOD+"eis_fuel_stage", fuel_init="sim/cockpit2/fuel/fuel_totalizer_init_kg",
              fuel_used="sim/cockpit2/fuel/fuel_totalizer_sum_kg")


def restrict(acf, version=138):
    return (version in (138, 139)
            and re.fullmatch(rf"Aircraft/SR20 G6 Field Trials/r{version}[a-z]/SR20_G6\.acf", acf) is not None)


def request(acf, field, qnh):
    data = sc.ground.request(acf, oat=20, qnh=qnh, field=field)
    data["data"]["engine_status"]["all_engines"]["running"] = False
    return data


def sources():
    files = [Path(m.__file__) for m in (sc, sc.ground, t, idle_load, reference_pressure, capture, panel)]
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__), *files]}


def measure(rows, elevation_ft, qnh, *, running=False, failed=False, version=138):
    """Require a sustained window. Simultaneous Python reads can straddle a frame."""
    if (len(rows) < 12 or rows[-1]["time"]-rows[0]["time"] < 3.4 or
            any(not 0 < b["time"]-a["time"] < .8 for a, b in pairwise(rows))):
        raise ValueError("Insufficient steady pressure data")
    expected_pa = sc.ground.pressure_altitude(qnh, elevation_ft)
    errors = []
    for r in rows:
        if (not all(math.isfinite(r[k]) for k in VALUES)
                or r["paused"] or r["path_override"] or r["starter"] or r["version"] != version
                or not all(r[k] for k in ("state_ok", "active", "aircraft_match", "eis_registered", "eis_selected"))
                or r["gear"] != [1, 1, 1] or abs(r["groundspeed"]) >= .25 or r["drift_m"] >= .5
                or r["applied"] <= .97 or r["battery"] != [1, 1] or r["volts"][2] <= 12
                or r["running"] != running or r["parked"] != (not running)
                or r["mp_fault"] != (6 if failed else 0) or r["gea_fault"]
                or abs(r["elev_m"]/.3048-elevation_ft) > 70
                or abs(r["pressure_alt_ft"]-expected_pa) > 100):
            raise ValueError("Invalid engine, display, ground or weather state")
        local = r["ambient_pa"]/PA_PER_INHG
        raw = r["map_inhg"]
        if (not 20 < local < 33 or abs(local-reference_pressure.pressure(r["pressure_alt_ft"])) > .025
                or abs(r["field_map_inhg"]-raw) > (.1 if running else .002)):
            raise ValueError("Local pressure or raw sample mismatch")
        if running:
            if (not 650 <= r["rpm"] <= 800 or not r["coupled"] or r["throttle"] > .01
                    or r["mixture"] < .99 or not 4 < raw < 18 or abs(raw-r["gauge_map_inhg"]) > .2):
                raise ValueError("Unstable running comparison")
        elif (abs(r["rpm"]) >= 1 or r["coupled"] or not 10 < raw < 35
              or (not failed and abs(raw-r["gauge_map_inhg"]) > .02)):
            raise ValueError("Unexpected stopped engine or native pressure")
        wanted = -1. if failed else r["field_map_inhg"] if running else local
        errors.append(abs(r["eis_map_inhg"]-wanted))
    if max(errors) > (0. if failed else .1 if running else .005):
        raise ValueError("Indication diverged")
    result = {k: median(r[k] for r in rows) for k in VALUES[:8]}
    result.update(samples=len(rows), ambient_inhg=result.pop("ambient_pa")/PA_PER_INHG,
                  max_error=max(errors))
    return result


def verify_switches(rows):
    """One stationary acquisition after shutdown. Count every simulated frame in the plugin."""
    initial = [r for r in rows if r["phase"] == "ready"]
    finished = [r for r in rows if r["phase"] == "stopped"]
    crank = [r for r in rows if r["starter"]]
    if len(initial) != 1 or not crank or not finished:
        raise ValueError("Missing stopped-pressure transition")
    base = initial[0]["map_rests"]
    samples = [r for r in rows if initial[0]["time"] <= r["time"] <= finished[-1]["time"]]
    counts = [r["map_rests"] for r in samples]
    if (not math.isfinite(base) or base < 1 or not float(base).is_integer()
            or any(c not in (base, base+1) for c in counts) or counts != sorted(counts)
            or any(r["map_rests"] != base for r in samples if r["phase"] not in ("coast", "stopped"))
            or any(r["map_rests"] != base+1 for r in finished)
            or any(not abs(r["field_map_inhg"]-r["eis_map_inhg"]) < .12 for r in crank)):
        raise ValueError("Unexpected stopped-pressure changes through the start or shutdown")


def review(log):
    field, qnh = log["field"], log["qnh"]
    if (not restrict(log["acf"], log["version"]) or log["status"] != "diagnostic_only"
            or field not in ("KCDW", "KSLC") or not 980 <= qnh <= 1045
            or log["request"] != request(log["acf"], field, qnh)
            or any(log["sample_refs"].get(k) != v for k, v in REFS.items())
            or log["restore_errors"] or not log["restored"]["parked"] or log["restored"]["mp_fault"]
            or log["restored"]["running"] or any(log["restored"]["battery"])
            or not log["paused_after"] or log["sources"] != sources()):
        raise ValueError("Invalid pressure run or incomplete restoration")
    if qnh != STD and any(abs(log["weather_after"][k]-log["weather_before"][k]) > 2 for k in WEATHER):
        raise ValueError("Weather restoration missing")
    phases = ["rest"]
    if log["panels"]:
        verify_prompt(log)
        if (set(log["captures"]) != set(PANELS) or log["panel_after"] != 0
                or any(log["captures"][key]["readback"][capture.EIS] != (0 if key == PANELS[0] else 3)
                       for key in PANELS)):
            raise ValueError("Missing or incorrect panel views")
        phases.extend(["failed", "repaired"])
    if log["cycle"]:
        if "map_rests" in log["sample_refs"]:
            if log["sample_refs"]["map_rests"] != t.MOD+"eis_map_rests":
                raise ValueError("Wrong transition counter")
            verify_switches(log["trace"])
        if (not log["starter_seen"] or not log["idle"]["stable"] or not log["magnetos"]["passes"]
                or not any(r["phase"] == "crank" and r["starter"] for r in log["trace"])):
            raise ValueError("Start or idle evidence missing")
        phases.extend(["idle", "stopped"])
    result = {}
    last = -math.inf
    for phase in phases:
        rows = [r for r in log["trace"] if r["phase"] == phase]
        if not rows or not last < rows[0]["time"]:
            raise ValueError("Phase missing or out of order")
        last = rows[-1]["time"]
        result[phase] = measure([r for r in rows if last-r["time"] <= 4.],
                                sc.ground.RUNWAYS[field][-1], qnh, running=phase == "idle",
                                failed=phase == "failed", version=log["version"])
    return result


@contextmanager
def weather(api, args, log):
    if args.qnh == STD:
        yield
        return
    sc.verify_aircraft(api, args.acf)
    sc.require(api.get_scalar(t.PAUSED) == 1, "Expected paused test flight")
    before = log["weather_before"] = api.get_batch(WEATHER)
    sc.require(all(90000 < n < 108000 for n in before.values()), "Invalid starting pressure")
    try:
        sc.ground.set_pressure(api, args.qnh)
        yield
    finally:
        for k in WEATHER:
            api.set_dataref(k, before[k])
        api.set_dataref("sim/weather/region/update_immediately", 1)
        time.sleep(.5)
        log["weather_after"] = api.get_batch(WEATHER)


def region_setting(qnh, region):
    """Bound one correction to the simulator's adjustable sea-level setting.

    At an elevated field X-Plane converts this setting into its regional
    QNH. The two can differ by several hPa even with the weather static.
    """
    sea, measured = (region[k] for k in WEATHER)
    if not (90000 < sea < 108000 and 90000 < measured < 108000 and 980 <= qnh <= 1045):
        raise ValueError("Invalid region pressure")
    return qnh + max(-12., min(12., (sea-measured)/100))


def check_weather(c):
    """A newly loaded flight can replace the pressure set during the initial pause."""
    qnh, field = c.args.qnh, c.args.field
    if qnh == STD:
        return
    h = sc.ground.pressure_altitude(qnh, sc.ground.RUNWAYS[field][-1])
    attempts = c.log["weather_checks"] = []
    setting = qnh
    for i in range(4):
        if i:
            sc.ground.set_pressure(c.api, setting)
            c.wait("pressure_update", 6, lambda row, dt: dt >= 3.)
        row = c.read("pressure_check")
        region = c.api.get_batch(WEATHER)
        attempts.append(dict(region=region, recorded_ft=row["pressure_alt_ft"], requested_ft=h,
                             applied_hpa=setting))
        if abs(row["pressure_alt_ft"]-h) < 100 and abs(region[WEATHER[1]]-100*qnh) < 100:
            return
        setting = region_setting(qnh, region)
    # Keep the full rest window. The observer marks an unmet pressure as
    # rejected and will not compare a display against the wrong field.


def verify_prompt(log):
    if any(log["sample_refs"].get(k) != v for k, v in EDITOR.items()):
        raise ValueError("Missing fuel prompt channels")
    original = [r for r in log["trace"] if r["phase"] == "fuel_prompt"]
    closed = [r for r in log["trace"] if r["phase"] == "fuel_cancel"]
    if (not original or original[-1]["fuel_stage"] != 1 or not closed or closed[-1]["fuel_stage"]
            or any(not abs(closed[-1][k]-original[-1][k]) <= .001 for k in ("fuel_init", "fuel_used"))
            or not closed[-1]["eis_compact_draws"] > original[-1]["eis_compact_draws"]):
        raise ValueError("Fuel initialization was not safely cancelled")
    if log["version"] >= 139:
        undo = [r for r in log["trace"] if r["phase"] == "fuel_undo"]
        if (not undo or undo[-1]["fuel_stage"] != 1
                or any(not abs(undo[-1][k]-original[-1][k]) <= .001 for k in ("fuel_init", "fuel_used"))):
            raise ValueError("Missing in-place initial fuel undo")
    for i, key in enumerate(PANELS):
        before = [r for r in log["trace"] if r["phase"] == key+"_before"]
        rows = [r for r in log["trace"] if r["phase"] == key]
        counter = "eis_full_draws" if i else "eis_compact_draws"
        if (len(before) != 1 or not rows or rows[-1]["fuel_stage"] or rows[-1]["mode"] != (3 if i else 0)
                or rows[-1]["mp_fault"] != (6 if key == "map_failed" else 0)
                or not rows[-1][counter] > before[0][counter]):
            raise ValueError("Missing fresh panel draw for "+key)


def panels(c):
    api, log = c.api, c.log
    sc.verify_aircraft(api, c.args.acf)
    directory = c.args.shots
    pending = True

    def ready(row, dt):
        nonlocal pending
        if row["overlay"] == -1 and pending and dt >= 4:
            c.cmd(panel.ENTER)
            pending = False
        return (dt >= 5 and row["overlay"] == row["mode"] == 0
                and row["fuel_stage"] == 1 and row["eis_selected"])

    initial = c.wait("fuel_prompt", 40, ready, .45)
    c.cmd("sim/GPS/g1000n3_softkey10")
    if c.args.version >= 139:
        c.wait("fuel_undo", 8, lambda r, dt: dt > .3 and r["fuel_stage"] == 1
               and all(abs(r[k]-initial[k]) <= .001 for k in ("fuel_init", "fuel_used")))
        c.cmd("sim/GPS/g1000n3_clr")
    closed = c.wait("fuel_cancel", 8, lambda r, dt: r["fuel_stage"] == r["mode"] == r["overlay"] == 0
                    and r["eis_compact_draws"] > initial["eis_compact_draws"])
    sc.require(all(abs(closed[k]-initial[k]) <= .001 for k in ("fuel_init", "fuel_used")),
               "Totalizer changed during cancellation")

    def shot(label, mode):
        counter = "eis_full_draws" if mode else "eis_compact_draws"
        last = c.read(label+"_before")[counter]
        c.cmd(panel.MFD)
        try:
            c.wait(label, 5, lambda r, dt: dt >= 1.2 and r[counter] > last
                   and r["mode"] == mode and r["parked"] and not r["fuel_stage"])
            capture.screenshot(api, directory, c.args.out, label, log, paused=False)
        finally:
            c.cmd(panel.MFD)

    shot(PANELS[0], 0)
    try:
        c.cmd(panel.ENGINE)
        c.wait("open", 5, lambda r, dt: r["mode"] == 3)
        shot(PANELS[1], 3)
        sc.require(api.get_scalar(FAIL) == 0, "Pre-existing instrument failure")
        try:
            api.set_dataref(FAIL, 6)
            c.wait("failed", 8, lambda r, dt: dt >= 6.)
            shot(PANELS[2], 3)
        finally:
            api.set_dataref(FAIL, 0)
            c.wait("repaired", 8, lambda r, dt: dt >= 6. and not r["mp_fault"])
        shot(PANELS[3], 3)
    finally:
        if api.get_scalar(capture.EIS) == 3:
            c.cmd(panel.ENGINE)
        log["panel_after"] = c.wait("map_back", 5, lambda r, dt: r["mode"] == 0)["mode"]


def run(api, args, log):
    t.load(api, args, log)
    c = sc.Card(api, args, log)
    c.refs.update(REFS)
    if t.MOD+"eis_map_rests" in api.datarefs:
        c.refs.update(map_rests=t.MOD+"eis_map_rests")
    if args.shots:
        c.refs.update(EDITOR)
        c.refs.update({k: panel.REFS[k] for k in ("overlay", "mode", "eis_full_draws", "eis_compact_draws")})
    with weather(api, args, log):
        try:
            c.preflight()
            check_weather(c)
            sc.require(not c.trace[-1]["mp_fault"] and not c.trace[-1]["gea_fault"], "Fault already present")
            c.cmd(sc.BAT+"1_on")
            c.cmd(sc.BAT+"2_on")
            c.cmd(sc.AV+"on")
            c.wait("rest", 18, lambda r, dt: dt >= 12.)
            if args.shots:
                panels(c)
            if args.cycle:
                c.cmd(sc.AV+"off")
                c.start()
                c.runup()
                c.shutdown()
                c.cmd(sc.MAG+"off_1")
                c.wait("coast", 22, lambda r, dt: dt >= 6. and r["parked"])
                c.wait("stopped", 10, lambda r, dt: dt >= 6.)
        finally:
            c.restore()
        log["paused_after"] = api.get_scalar(t.PAUSED) == 1


def main():
    if sys.argv[1:2] == ["review"]:
        p = Path(sys.argv[2])
        log = json.loads(p.read_bytes())
        if log["result"] != review(log):
            raise ValueError("Results changed")
        for key in PANELS if log["panels"] else ():
            image = (p.parent/(key+".png")).read_bytes()
            if hashlib.sha256(image).hexdigest() != log["captures"][key]["sha256"]:
                raise ValueError("Capture changed")
        print(json.dumps(log["result"], indent=1))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--version", type=int, required=True, choices=[138, 139])
    parser.add_argument("--acf", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--qnh", type=float, default=STD)
    parser.add_argument("--field", choices=["KCDW", "KSLC"], default="KCDW")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--cycle", action="store_true", help="Include a cold start, run-up and shutdown at KCDW")
    mode.add_argument("--shots", type=Path, help="X-Plane screenshots folder for the MAP failure test")
    args = parser.parse_args()
    if (not restrict(args.acf, args.version) or not 980 <= args.qnh <= 1045
            or args.cycle and (args.qnh != STD or args.field != "KCDW")
            or args.shots and not args.shots.is_dir()):
        parser.error("Use a separate matching trial, valid settings and an existing screenshot folder")
    args.baseline = args.rich_crank = args.intake = args.hot_mixture = args.warm_restart = False
    args.warmup = True
    args.hot_hold, args.crank_sec, args.idle_ratio = False, 2., None
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", version=args.version, field=args.field, qnh=args.qnh, sources=sources(),
               request=request(args.acf, args.field, args.qnh), panels=bool(args.shots),
               captures={}, cycle=args.cycle)
    with (args.out/"rest_pressure.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=25, workers=12) as api:
                run(api, args, log)
            log["status"] = "diagnostic_only"
            log["result"] = review(log)
            print(log["result"], flush=True)
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1)


if __name__ == "__main__":
    main()
