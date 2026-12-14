"""Temporary, stationary fine-stop sweep for the instrumented simulator build only."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import time

import controls as c
import takeoff as to
import trial as t
from release import VERSION

NATIVE = "sim/aircraft/prop/acf_min_pitch"
CUSTOM = t.MOD + "fine_stop_deg"
REFS = dict(to.REFS, native_deg=NATIVE, fine_stop_deg=CUSTOM,
            blade_deg=t.REFS["blade_deg"], commanded_deg=t.MOD + "blade_deg",
            governor_rpm=t.MOD + "governor_rpm", thrust_n=t.REFS["thrust_n"],
            torque_nm="sim/flightmodel/engine/ENGN_TRQ", shaft_w=t.REFS["shaft_w"])


def sample(api, log):
    raw = api.get_batch(REFS.values())
    s = {k: raw[r][0] if isinstance(raw[r], list) else raw[r] for k, r in REFS.items()}
    s["gph"] = s["fuel_kg_s"] * 600 / t.KG
    s["wheels"] = sum(raw[REFS["gear"]][:3])
    if not all(math.isfinite(v) for v in s.values()):
        raise RuntimeError("Nonfinite telemetry")
    log["trace"].append(s)
    if (s["paused"] or s["servos"] or s["path_override"] or s["lock"] != 1 or
            s["version"] != log["version"] or not (s["active"] == s["aircraft_match"] == s["running"]
            == s["throttle_override"] == s["prop_override"] == 1)):
        raise RuntimeError("Conflicting controls or unexpected aircraft state")
    start = log["stationary"]
    s["drift_m"] = math.hypot(s["local_x"] - start["local_x"], s["local_z"] - start["local_z"])
    if s["groundspeed"] > .25 or s["drift_m"] > .5 or s["wheels"] != 3 or min(s["applied"], s["brake"]) < .98:
        raise RuntimeError("Static probe lost braking or moved")
    if (abs(s["kg"] - 3150*t.KG) > 1.5 or s["throttle"] < .995 or s["mixture"] < .995
            or abs(s["flaps"]-.5) > .01 or s["rpm"] > 2900 or s["power_loss"] > .001):
        raise RuntimeError("Static engine test outside envelope")
    return s


def point(api, log, setting):
    # Never change the other slots in the simulator's 16-engine array.
    native = api.get_raw(NATIVE)
    if abs(native[0] - setting) > .0001:
        native[0] = setting
        api.set_dataref(NATIVE, native)
    start = sample(api, log)
    window = []
    deadline = time.monotonic() + 22
    while time.monotonic() < deadline:
        time.sleep(.12)
        s = sample(api, log)
        if any(abs(s[k]-setting) > .002 for k in ("fine_stop_deg", "native_deg")):
            raise RuntimeError("Fine stop readback mismatch")
        if s["time"] - start["time"] < 3:
            continue
        window.append(s)
        if len(window) >= 12 and window[-1]["time"] - window[0]["time"] >= 1.5:
            if max(p["rpm"] for p in window) - min(p["rpm"] for p in window) < 12:
                break
            window.pop(0)
    else:
        raise TimeoutError("Static engine speed never stabilized")
    keys = ("rpm", "blade_deg", "commanded_deg", "thrust_n", "torque_nm", "shaft_w", "gph",
            "fuel_kg_s", "map_inhg", "kg", "applied", "valve", "groundspeed", "drift_m")
    stats = {}
    for key in keys:
        values = [p[key] for p in window]
        stats[key] = dict(mean=statistics.mean(values), low=min(values), high=max(values))
    log["results"].append(dict(stop_deg=setting, start=window[0]["time"], end=window[-1]["time"],
                               count=len(window), stats=stats))
    print(setting, {k: round(stats[k]["mean"], 3) for k in
                    ("rpm", "blade_deg", "thrust_n", "torque_nm", "shaft_w", "gph")}, flush=True)


def run(api, args, log):
    t.load(api, args, log)
    api.require_datarefs([*REFS.values(), *c.FOREIGN, c.FLAPS, to.PUMP])
    before = log["before"] = api.get_batch(
        [*c.YOKE.values(), *c.POWER, to.VALVE, to.BRAKE, NATIVE, c.LOCK])
    if before[c.LOCK] or any(api.get_batch(c.FOREIGN).values()) or api.get_scalar(REFS["path_override"]):
        raise RuntimeError("Conflicting control override")
    pump = log["initial_pump"] = api.get_scalar(REFS["pump"])
    try:
        api.set_dataref(c.LOCK, 1)
        if api.get_scalar(c.LOCK) != 1:
            raise RuntimeError("Joystick unavailable")
        log["stationary"] = to.prepare(api, args, log)
        api.set_dataref(t.MIXTURE, 1.)
        for setting in args.stops:
            point(api, log, setting)
    finally:
        errors = log["restore_errors"] = []
        for action in (lambda: api.set_dataref(t.THROTTLE, 0.), lambda: t.pause(api, True, 8)):
            try:
                action()
            except Exception as exc:
                errors.append(repr(exc))
        for ref, value in before.items():
            try:
                api.set_dataref(ref, value)
            except Exception as exc:
                errors.append(f"{ref}: {exc}")
        if api.get_scalar(REFS["pump"]) != pump:
            api.command(to.PUMP + ("_boost" if pump else "_off"), .2)
            time.sleep(.3)
        after = log["after"] = api.get_batch([*before, t.PAUSED])
        after[REFS["pump"]] = api.get_scalar(REFS["pump"])
        if errors or after[t.PAUSED] != 1 or after[REFS["pump"]] != pump or any(
                abs(after[r]-v) > .001 for r, v in before.items() if r != NATIVE) or any(
                abs(x-y) > .001 for x, y in zip(before[NATIVE], after[NATIVE], strict=True)):
            raise RuntimeError("Static probe restoration failed")
    log["status"] = "diagnostic_only"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--stops", type=float, nargs="+", default=[10.36417, 9., 8., 7., 6., 5.])
    args = parser.parse_args()
    if not all(5 <= x <= 11 for x in args.stops) or len(args.stops) > 8:
        parser.error("Choose at most eight fine-stop values from 5 to 11 degrees")
    args.baseline = False
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(status="incomplete", version=args.version, request=to.request(), trace=[],
               settling=[], runup=[], trace_refs=REFS, results=[], stops=args.stops,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"static.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=60, workers=24) as api:
                run(api, args, log)
        except Exception as exc:
            log["error"] = repr(exc)
            raise
        finally:
            json.dump(log, stream, indent=2)
            print(log["status"], args.out)


if __name__ == "__main__":
    main()
