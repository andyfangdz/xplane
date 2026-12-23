"""Record the four raw EGTs and the indicated channels on a hidden systems trial.

Start after a new paused, stabilized standard-day cruise. Only the
simulated mixture lever changes. Keep the autopilot and display page.
Results are for thermal and indication comparisons, never performance.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time

import engine_check as engine
import trial as t


POINTS = {2000: (20.5, 22.7, 24.9), 4000: (20.8, 23., 24.1),
          6000: (19., 20.1, 22.3), 8000: (19.4, 20.5), 10000: (20.,)}
# Fixed normalized input for the 6000 ft test flight only. In X-Plane
# a ramp toward .42 passed through a sharp torque break near .433.
DEEP_LIMIT = .445


def steady_power(entry_pct, current_pct):
    """Reject loss of torque even if the governor still holds cruise RPM."""
    return (35. <= entry_pct <= 90. and .85*entry_pct <= current_pct <= 1.15*entry_pct)


EGT = t.OPTIONAL["egt_c"]
FIELD = ("oil_f", "eis_power_pct", "power_loss", "shaft_pct", "mixture_relative",
         "mixture_strength", "eis_power_estimated",
         *(f"{sensor}{i}_f" for sensor in ("egt", "cht") for i in range(1, 5)))
SIM = ("time", "rpm", "pa_ft", "map_inhg", "oat_c", "fuel_kg_s", "kias", "fpm",
       "bank", "throttle", "flaps", "mixture", "mixture_override")
GUARDS = dict(paused=engine.PAUSED, replay="sim/operation/prefs/replay_mode", speed="sim/time/sim_speed",
              rate="sim/time/ground_speed", joystick="sim/operation/override/override_joystick",
              autopilot="sim/operation/override/override_autopilot")
REFS = {**{key: t.REFS[key] for key in SIM}, **GUARDS, **{k: t.MOD+k for k in FIELD}}
ALL = list(dict.fromkeys([*engine.GUARD, engine.STAGE, *REFS.values(), t.MIXTURE, EGT]))


def command(entry, elapsed, seconds, deep=False):
    """Fixed test inputs. The schedule has no feedback from temperatures."""
    if not .4 <= entry <= .70 or seconds not in (15, 30, 60) or not 0 <= elapsed < 200:
        raise ValueError("Unsupported mixture comparison")
    if deep and not .47 <= entry <= .550001:
        raise ValueError("Extended sweep requires the reference cruise")
    rich, lean = 1.17*entry, DEEP_LIMIT if deep else .905*entry
    if elapsed < 4:
        return "entry", entry
    if elapsed < 17:
        return "rich", rich
    if elapsed < 17+seconds:
        return "decrease", rich-(rich-lean)*(elapsed-17)/seconds
    if elapsed < 30+seconds:
        return "lean", lean
    if elapsed < 30+1.5*seconds:
        return "increase", lean+(rich-lean)*(elapsed-30-seconds)/(.5*seconds)
    if elapsed < 40+1.5*seconds:
        return "rich_again", rich
    return "return", entry


def validate(s, alt, manifold, *, paused=False):
    if (not all(math.isfinite(s[k]) for k in REFS)
            or not .32 <= s["mixture"] <= .84
            or any(s[k] for k in ("mixture_override", "replay", "joystick", "autopilot"))
            or s["paused"] != paused or s["rate"] != 1
            or not (s["speed"] == 1 or (paused and s["speed"] == 0)) or abs(s["flaps"]) > .01
            or abs(s["pa_ft"]-alt) > 100 or abs(s["map_inhg"]-manifold) > .9
            or abs(s["oat_c"]-(15.-.00198*alt)) > 5.
            or abs(s["rpm"]-2500.) > 65 or not 100. < s["kias"] < 166.
            or not 6. <= s["gph"] <= 17. or abs(s["power_loss"]) > .001):
        raise RuntimeError("Cruise, speed, clock or control changed")
    if (any(len(s[k]) != 4 for k in ("native_f", "egt_f", "cht_f")) or not 80 <= s["oil_f"] <= 235
            or not all(900 <= v <= 1690 for v in s["native_f"]+s["egt_f"])
            or not all(100 <= v < 435 for v in s["cht_f"])):
        raise RuntimeError("Thermal guard")


def sample(api, args, paused):
    weight = t.MOD+"egt_cruise_weight"
    raw = api.get_batch([*ALL, weight] if weight in api.datarefs else ALL)
    if (raw[t.MOD+"version"] != args.version or engine.check(raw, paused) != "cruise"
            or not raw[engine.SELECTED] or raw[engine.EIS] or raw[engine.STAGE]):
        raise RuntimeError("Need a clean coupled Field cruise with the default map")
    s = {k: raw[name][0] if isinstance(raw[name], list) else raw[name] for k, name in REFS.items()}
    s["native_f"] = [1.8*v+32 for v in raw[EGT][:4]]
    for name in ("egt", "cht"):
        s[name+"_f"] = [s[f"{name}{i}_f"] for i in range(1, 5)]
    s["gph"] = s["fuel_kg_s"]*600/t.KG
    if weight in raw:
        s["weight"] = raw[weight]
        if not 0 <= s["weight"] <= 1:
            raise RuntimeError("Invalid EGT correction weight")
    try:
        validate(s, args.alt, args.map, paused=paused)
    except RuntimeError as error:
        keys = ("time", "pa_ft", "oat_c", "mixture", "map_inhg", "rpm", "gph", "kias",
                "fpm", "oil_f", "power_loss", "shaft_pct", "native_f", "egt_f", "cht_f", *GUARDS, "flaps", "mixture_override")
        raise RuntimeError(str(error)+" "+repr({k: s[k] for k in keys})) from error
    return s


def run(api, args, log):
    api.refresh_catalogs()
    engine.verify_aircraft(api, args.acf)
    api.require_datarefs(ALL)
    initial = log["initial"] = sample(api, args, True)
    start = initial["time"]
    entry = initial["mixture"]
    deep = bool(log.get("deep"))
    if deep and (args.alt != 6000 or args.map != 22.3):
        raise ValueError("Extended sweep only at 6000 ft and 22.3 in Hg")
    command(entry, 0., args.seconds, deep)
    if abs(initial["map_inhg"]-args.map) > .2:
        raise RuntimeError("Start on the specified cruise row")
    if not steady_power(initial["shaft_pct"], initial["shaft_pct"]):
        raise RuntimeError("Check cruise power before the ramp")
    deadline = time.monotonic()+100+args.seconds*3
    last, target, phase = start, entry, None
    try:
        t.pause(api, False, 8)
        while time.monotonic() < deadline:
            time.sleep(.10)
            row = sample(api, args, False)
            if not steady_power(initial["shaft_pct"], row["shaft_pct"]):
                raise RuntimeError(f"Torque break during ramp, shaft percent {row['shaft_pct']:.2f}")
            now = row["time"]
            elapsed = now-start
            if abs(row["throttle"]-initial["throttle"]) > .002 or not 0 <= now-last <= .85:
                raise RuntimeError("Gap or throttle change")
            if abs(row["mixture"]-target) > .002:
                raise RuntimeError("Unexpected mixture input")
            label, value = command(entry, elapsed, args.seconds, deep)
            row.update(elapsed=elapsed, phase=label, commanded=value, interval=now-last)
            log["trace"].append(row)
            if label != phase:
                print(label, round(elapsed, 2), round(row["gph"], 2), row["egt_f"], flush=True)
            if abs(value-target) > .00005:
                api.set_dataref(t.MIXTURE, value)
                target = value
            last, phase = now, label
            if elapsed >= 52+1.5*args.seconds:
                break
        else:
            raise TimeoutError("Mixture comparison clock")
    finally:
        try:
            api.set_dataref(t.MIXTURE, entry)
        finally:
            t.pause(api, True, 8)
        after = log["restored"] = sample(api, args, True)
        if any(abs(after[k]-initial[k]) > .002 for k in ("throttle", "mixture")):
            raise RuntimeError("Pilot setting restoration")
    log["status"] = "observed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--acf", required=True)
    parser.add_argument("--alt", type=int, choices=tuple(POINTS), required=True)
    parser.add_argument("--map", type=float, required=True)
    parser.add_argument("--seconds", type=int, choices=(15, 30, 60), default=30)
    parser.add_argument("--deep", action="store_true",
                        help="Explore the same lower control stop as lean_check on the 6000 ft card")
    args = parser.parse_args()
    if args.deep and (args.alt != 6000 or args.map != 22.3):
        parser.error("Use --deep with --alt 6000 --map 22.3")
    if args.version != 139 or not t.field_trial(args.acf, args.version) or args.map not in POINTS[args.alt]:
        parser.error("Use a separate 1.39 systems trial on a supported cruise entry")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, deep=args.deep, alt=args.alt, map=args.map, seconds=args.seconds,
               status="incomplete", trace=[], script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"mixture.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, workers=16) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(error=repr(exc), status="failed")
            raise
        finally:
            json.dump(log, stream, indent=2, allow_nan=False)
            print(log["status"])


if __name__ == "__main__":
    main()
