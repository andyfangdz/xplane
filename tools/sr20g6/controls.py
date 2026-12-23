"""Small pilot-input doublets on a fresh, dedicated Field Edition air start."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import time

import trial
from release import VERSION


AXES = {"pitch": "pitch", "roll": "roll", "yaw": "heading"}
YOKE = {key: f"sim/joystick/yoke_{axis}_ratio" for key, axis in AXES.items()}
OVERRIDE = "sim/operation/override/override_"
LOCK = OVERRIDE + "joystick"
WING = "sim/flightmodel2/wing/"
RATES = {"pitch": "Q", "roll": "P", "yaw": "R"}
SURFACES = {"pitch": ("elevator_l", "elevator_r"),
            "roll": ("aileron_l", "aileron_r"), "yaw": ("rudder",)}
REFS = {key: trial.REFS[key] for key in (
    "time", "paused", "pa_ft", "bank", "pitch", "kias", "fpm", "kg", "running",
    "servos", "trim", "flaps", "path_override", "throttle", "mixture", "wind_mps")}
REFS.update({key: trial.POS + key for key in RATES.values()})
REFS.update({f"input_{key}": ref for key, ref in YOKE.items()})
REFS.update(lock=LOCK, active=trial.MOD + "active", version=trial.MOD + "version",
            matched=trial.MOD + "aircraft_match", elevator=WING + "elevator1_deg",
            aileron=WING + "aileron1_deg", rudder=WING + "rudder1_deg")
FOREIGN = [OVERRIDE + name for name in ("joystick_pitch", "joystick_roll", "joystick_heading",
                                         "autopilot", "flightcontrol", "control_surfaces", "artstab")]
FLAPS = "sim/cockpit2/controls/flap_handle_request_ratio"
POWER = {trial.THROTTLE: .768, trial.MIXTURE: .5, trial.REFS["trim"]: -.017, FLAPS: 0.}


def read(api, log, phase):
    raw = api.get_batch(REFS.values())
    s = {k: raw[v] for k, v in REFS.items()}
    # X-Plane wing indices mirror the active ACF wing panels.
    for key, left in (("elevator", 8), ("aileron", 4)):
        pair = s.pop(key)
        s[key + "_l"], s[key + "_r"] = pair[left], pair[left + 1]
    s["rudder"] = s["rudder"][10]
    for key in ("running", "path_override"):
        s[key] = s[key][0]
    if not all(math.isfinite(v) for v in s.values()):
        raise RuntimeError("Non-finite control trace")
    log["trace"].append(dict(s, phase=phase))
    if s["paused"] or s["servos"] or s["path_override"] or s["lock"] != 1:
        raise RuntimeError("Unexpected pause, AP engagement or conflicting control ownership")
    if abs(s["bank"]) > 22 or abs(s["pitch"]) > 15 or abs(s["fpm"]) > 3500:
        raise RuntimeError("Exceeded attitude or vertical speed guard")
    if phase != "entry" and not ready(s, log["version"]):
        raise RuntimeError("Aircraft left the measurement envelope")
    return s


def ready(s, version):
    return (s["active"] == s["running"] == s["matched"] == 1 and s["version"] == version
            and abs(s["kg"] - 2600 * trial.KG) < 1 and 95 < s["kias"] < 165
            and s["flaps"] < .01 and 5000 < s["pa_ft"] < 7000 and s["wind_mps"] < .3)


def hold(api, log, phase, start, duration):
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        time.sleep(.035)
        s = read(api, log, phase)
        if s["time"] >= start["time"] + duration:
            return s
    raise TimeoutError("Simulator clock stalled during pulse")


def doublet(api, log, axis):
    rate = RATES[axis]
    start = read(api, log, axis + "_neutral")
    if any(abs(start["input_" + key]) > .01 for key in YOKE):
        raise RuntimeError("Pilot inputs not centered")
    start = hold(api, log, axis + "_neutral", start, .12)
    previous = start
    for value in (.10, -.10):
        api.set_dataref(YOKE[axis], value)
        end = hold(api, log, f"{axis}_{value:+.2f}", previous, .24)
        if abs(end["input_" + axis] - value) > .01:
            raise RuntimeError(f"{axis} command readback mismatch")
        result = dict(axis=axis, requested=value, observed=end["input_" + axis],
                      interval_sec=end["time"] - previous["time"],
                      neutral_deg={k: start[k] for k in SURFACES[axis]},
                      delta_deg={k: end[k] - start[k] for k in SURFACES[axis]},
                      rate_axis=rate, start_deg_s=previous[rate], end_deg_s=end[rate],
                      delta_deg_s=end[rate] - previous[rate])
        log["observations"].append(result)
        print(result, flush=True)
        previous = end
    api.set_dataref(YOKE[axis], 0.)
    zero = hold(api, log, axis + "_released", previous, .15)
    if abs(zero["input_" + axis]) > .01:
        raise RuntimeError(f"{axis} did not center")


def run(api, args, log):
    trial.load(api, args, log)
    api.require_datarefs([*REFS.values(), *FOREIGN, FLAPS])
    before = log["before"] = api.get_batch([LOCK, *FOREIGN, *YOKE.values(), *POWER])
    if before[LOCK] or any(before[name] for name in FOREIGN) or api.get_scalar(trial.REFS["path_override"]):
        raise RuntimeError("Another owner has a control override")
    api.command("sim/autopilot/servos_fdir_yawd_off", .2)
    for name, weights in (("stations", [200., 0., 0.]), ("fuel", [108., 108.])):
        ref = trial.WT + name
        target = [w * trial.KG for w in weights] + [0.] * (len(api.get_raw(ref)) - len(weights))
        api.set_dataref(ref, target)
        time.sleep(.35)
        actual = log[name + "_kg"] = api.get_raw(ref)
        if len(actual) != len(target) or any(abs(a - b) > .12 for a, b in zip(actual, target)):
            raise RuntimeError(f"{name} load mismatch")
    if api.get_scalar(trial.PAUSED) != 1 or api.get_scalar(trial.REFS["servos"]):
        raise RuntimeError("Expected a paused no-servo setup")
    try:
        api.set_dataref(LOCK, 1)
        if api.get_scalar(LOCK) != 1:
            raise RuntimeError("Pilot input control unavailable")
        for ref in YOKE.values():
            api.set_dataref(ref, 0.)
        for ref, value in POWER.items():
            api.set_dataref(ref, value)
        trial.pause(api, False, 10)
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            s = read(api, log, "entry")
            if s["time"] >= 2 and ready(s, args.version):
                break
            if s["time"] > 6:
                raise RuntimeError("Unstable or unready air start")
            time.sleep(.10)
        else:
            raise TimeoutError("Air start failed to advance")
        for axis in AXES:
            doublet(api, log, axis)
    finally:
        errors = log["restore_errors"] = []
        try:
            trial.pause(api, True, 5)
        except Exception as exc:
            errors.append(repr(exc))
        for ref in (*YOKE.values(), *POWER, LOCK):
            try:
                api.set_dataref(ref, before[ref])
            except Exception as exc:
                errors.append(f"{ref} {exc}")
        after = log["after"] = api.get_batch([trial.PAUSED, *before])
        if errors or after[trial.PAUSED] != 1 or any(abs(after[r] - v) > .01 for r, v in before.items()):
            raise RuntimeError("Check pause and pilot-control restoration in controls.json")
    log["status"] = "observations_only"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=trial.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--offset", type=float, default=790.)
    args = parser.parse_args()
    args.baseline, args.climbing, args.alt, args.lead = False, False, 6000, 0.
    args.map, args.rpm = 22.3, 2500
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(status="incomplete", version=args.version, observations=[], trace=[], control_refs=REFS,
               request=trial.request(args, trial.targets(args)))
    with (args.out / "controls.json").open("x", encoding="utf-8") as stream:
        try:
            with trial.XPlaneApi(args.port, timeout=15, workers=8) as api:
                run(api, args, log)
        except Exception as exc:
            log["error"] = repr(exc)
            raise
        finally:
            json.dump(log, stream, indent=2)


if __name__ == "__main__":
    main()
