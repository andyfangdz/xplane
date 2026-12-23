"""Parked stance and service check for a fresh, disposable Field test copy."""
import argparse
import json
from pathlib import Path
import time

from trial import XPlaneApi, PATH, MOD, POS, PAUSED, REFS, load, pause
from lifecycle import field_path, verify_aircraft
from release import VERSION


def switches(api, result):
    pump = "laminar/sr22/switch/boost_pump"
    battery = "sim/cockpit2/electrical/battery_on"
    handle = "sim/cockpit2/controls/flap_handle_request_ratio"
    names = [pump, "sim/cockpit2/engine/actuators/fuel_pump_on", battery, handle,
             "sim/flightmodel2/controls/flap1_deploy_ratio", "sim/flightmodel2/wing/flap1_deg",
             *["laminar/sr22/annunciators/flaps_" + n for n in ("up", "50", "100")],
             REFS["running"], POS+"groundspeed", "sim/flightmodel2/gear/on_ground", MOD+"rpm"]
    api.require_datarefs(names)
    trace = result["switches"] = []

    def observe():
        values = api.get_batch(names)
        p, pumps, bats, lever, ratio, flap, *lamps, running, speed, contact, rpm = (values[k] for k in names)
        row = dict(rocker=p, pump=pumps[0], batteries=bats[:2], lever=lever, ratio=ratio,
                   deg=flap[2:4], lights=lamps, rpm=rpm, groundspeed=speed)
        trace.append(row)
        # These electrical checks require ground contact, a stopped engine
        # and no motion. Propeller coast is checked separately for servicing.
        if running[0] or speed > .25 or contact[:3] != [1, 1, 1]:
            raise RuntimeError("Aircraft moved or engine started")
        return row

    start = observe()
    if start["lever"] or start["ratio"] or start["pump"]:
        raise RuntimeError("Expected flaps up and boost off")

    def batteries(flags):
        for n, flag in enumerate(flags, 1):
            api.command(f"sim/electrical/battery_{n}_" + ("on" if flag else "off"), .2)
        time.sleep(.6)

    try:
        batteries([1, 1])
        for position in (1, 0, 0):
            api.command(pump + ("_boost" if position else "_off"), .2)
            time.sleep(.55)
            s = observe()
            if s["pump"] != position or s["rocker"] != position:
                raise RuntimeError("Boost rocker and native pump disagree")
        for fraction in (.5, 1., .5, 0.):
            api.set_dataref(handle, fraction)
            end = time.monotonic()+10
            while time.monotonic() < end:
                time.sleep(.26)
                s = observe()
                if abs(s["ratio"] - fraction) < .001:
                    time.sleep(.3)
                    s = observe()
                    break
            else:
                raise RuntimeError("Flap travel timeout")
            if (any(abs(angle-32*fraction) > .15 for angle in s["deg"]) or
                    [i for i, lamp in enumerate(s["lights"]) if lamp > .01] != [int(fraction*2)]):
                raise RuntimeError("Flap detent or lights mismatch")
    finally:
        api.command(pump + "_off", .2)
        api.set_dataref(handle, 0.)
        deadline = time.monotonic()+7
        while api.get_scalar(names[4]) > .001 and time.monotonic() < deadline:
            time.sleep(.3)
        batteries(start["batteries"])
        final = observe()
        if any(final[k] != start[k] for k in ("lever", "pump", "rocker", "batteries", "ratio")):
            raise RuntimeError("Switch restoration failed")


def check(api, args, result):
    # Same known runway-start scene as the rendering harness.
    result["request"] = {"data": {
        "aircraft": {"path": field_path(args.acf, args.version)}, "runway_start": {"airport_id": "KCDW", "runway": "22"},
        "engine_status": {"all_engines": {"running": False}}, "ai_aircraft": [],
        "local_time": {"day_of_year": 150, "time_in_24_hours": 14},
        "weather": {"definition": "vfr_few_clouds", "vertical_speed_in_thermal_in_feet_per_minute": 0,
                    "wave_height_in_meters": 0, "wave_direction_in_degrees": 0,
                    "terrain_state": "dry", "variation_across_region_percentage": 0,
                    "evolution_over_time_enum": "static"}}}
    load(api, args, result)
    verify_aircraft(api, args.acf)
    parts = "sim/flightmodel/parts/tire_"
    gear = "sim/flightmodel2/gear/"
    refs = {name: MOD + name for name in ("active", "state_ok", "parked", "coupled", "oil_qt",
                                         "hours", "since_service_h", "rpm", "version")}
    refs.update({name: REFS[name] for name in ("time", "running", "kg", "throttle_override", "prop_override")})
    refs.update(agl_m=POS+"y_agl", speed_mps=POS+"groundspeed", pitch_deg=POS+"theta",
                ground=gear+"on_ground", deflection_m=gear+"tire_vertical_deflection_mtr",
                x_m=parts+"x_no_deflection", z_m=parts+"z_no_deflection")
    api.require_datarefs(list(refs.values()))
    result["refs"] = refs
    def read():
        raw = api.get_batch(refs.values())
        return {k: raw[r][:3] if isinstance(raw[r], list) else raw[r] for k, r in refs.items()}

    try:
        pause(api, False, 120)
        # A cold start can still have a few RPM of residual prop rotation
        # after the first 12 seconds. Require an actual stopped propeller.
        deadline = time.monotonic() + 70
        stationary_from = None
        while time.monotonic() < deadline:
            time.sleep(.4)
            s = read()
            result["last_reading"] = s
            if s["time"] > 40:
                raise RuntimeError("Parked flight did not settle")
            # A coasting prop can reverse sign several times before rest.
            # Require two continuous seconds at zero, keeping the service
            # assertion independent from the panel's below-1 RPM gate.
            if s["time"] > 18 and s["parked"] == 1 and s["rpm"] == 0 and s["ground"] == [1, 1, 1]:
                if stationary_from is None:
                    stationary_from = s["time"]
                elif s["time"] - stationary_from >= 2:
                    break
            else:
                stationary_from = None
        else:
            raise RuntimeError("Parked scene timeout")
        result["before"] = s
        if (s["active"] != 1 or s["version"] != args.version or s["state_ok"] != 1 or s["running"][0] or
                s["coupled"] or s["rpm"] > 1 or s["speed_mps"] > .25 or
                s["throttle_override"] or s["prop_override"]):
            raise RuntimeError("Engine, wheel or control state unexpected")
        result["uncompressed_m"] = {
            "track": abs(s["x_m"][1]-s["x_m"][2]),
            "wheelbase": abs(s["z_m"][0] - (s["z_m"][1]+s["z_m"][2])/2)}
        if args.top_up:
            verify_aircraft(api, args.acf)
            api.command(MOD + "top_up", .2)
            time.sleep(.7)
            after = result["after"] = read()
            if after["oil_qt"] != 7 or not after["parked"] or not after["state_ok"] or any(
                    s[k] != after[k] for k in ("hours", "since_service_h")):
                raise RuntimeError("Oil service or hours check failed")
            api.command(MOD + "monitor", .2)
        if args.switches:
            switches(api, result)
    finally:
        pause(api, True, 10)
    if api.get_scalar(PAUSED) != 1:
        raise RuntimeError("Pause not confirmed")
    result["status"] = "parked"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--top-up", action="store_true", help="Replenish oil on a disposable test copy")
    parser.add_argument("--switches", action="store_true", help="Check pump and flap controls on the ground")
    parser.add_argument("--acf", default=PATH)
    parser.add_argument("--version", type=int, default=VERSION)
    args = parser.parse_args()
    args.baseline = False
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(status="incomplete")
    try:
        with XPlaneApi(args.port, timeout=90, workers=6) as api:
            check(api, args, log)
        print(log["status"], log["uncompressed_m"], log["before"])
    finally:
        (args.out/"parked.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
