"""Stationary idle-ratio diagnostics on a newly loaded, dedicated Field session."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
import time

import controls as c
import takeoff as to
import trial as t
from release import VERSION

LOW = "sim/aircraft2/engine/low_idle_ratio"
HIGH = "sim/aircraft2/engine/high_idle_ratio"
PITCH = 6.5
EXTRA = dict(low=LOW, high=HIGH, thro_use=t.REFS["thro_use"],
             fine=t.MOD+"fine_stop_deg", oil_f="sim/flightmodel/engine/ENGN_oil_temp_c")


def point(api, log, ratio):
    for key in (LOW, HIGH):
        api.set_dataref(key, ratio)
    start = api.get_scalar(to.REFS["time"])
    origin = log["stationary"]
    window = []
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline:
        time.sleep(.15)
        s = to.read(api, log, "trace")
        raw = api.get_batch(EXTRA.values())
        s.update({k: raw[r][0] if isinstance(raw[r], list) else raw[r] for k, r in EXTRA.items()})
        s["drift_m"] = math.hypot(s["local_x"]-origin["local_x"], s["local_z"]-origin["local_z"])
        if not all(math.isfinite(v) for v in s.values()) or any(
                abs(s[k]-v) > .001 for k, v in dict(low=ratio, high=ratio, fine=PITCH,
                                                  throttle=0., mixture=1., pump=1.).items()):
            raise RuntimeError("Idle setting mismatch")
        if (s["wheels"] != 3 or s["groundspeed"] > .25 or s["drift_m"] > .5
                or min(s["applied"], s["brake"]) < .98 or s["power_loss"] > .001
                or abs(s["kg"]-3150*t.KG) > 1.5):
            raise RuntimeError("Lost static engine conditions")
        elapsed = s["time"]-start
        if elapsed < 8:
            continue
        if abs(s["blade_deg"]-PITCH) > .03 or abs(s["thro_use"]) > .002 or s["rpm"] > 1500:
            raise RuntimeError("Engine did not reach idle at fine pitch")
        window.append(s)
        if elapsed >= 13 and len(window) >= 10:
            break
    else:
        raise TimeoutError("Idle probe stalled")
    stats = {}
    for key in ("rpm", "gph", "map_inhg", "blade_deg", "thrust_n", "shaft_w", "oil_f"):
        values = [p[key] for p in window]
        stats[key] = dict(mean=mean(values), low=min(values), high=max(values))
    log["results"].append(dict(ratio=ratio, start=window[0]["time"], end=window[-1]["time"],
                               count=len(window), stats=stats))
    print(ratio, stats["rpm"], "oil F", round(stats["oil_f"]["mean"], 1), flush=True)


def run(api, args, log):
    t.load(api, args, log)
    weights = [t.WT+k for k in to.LOADING]
    api.require_datarefs([*to.REFS.values(), *EXTRA.values(), *c.FOREIGN, c.FLAPS, to.PUMP, *weights])
    before = log["before"] = api.get_batch([LOW, HIGH, to.FINE, *weights, *c.YOKE.values(),
                                             *c.POWER, to.VALVE, to.BRAKE, c.LOCK])
    if before[c.LOCK] or any(api.get_batch(c.FOREIGN).values()) or api.get_scalar(to.REFS["path_override"]):
        raise RuntimeError("Conflicting control override")
    pump = log["initial_pump"] = api.get_scalar(to.REFS["pump"])
    try:
        api.set_dataref(c.LOCK, 1)
        if api.get_scalar(c.LOCK) != 1:
            raise RuntimeError("Joystick unavailable")
        api.set_dataref(to.FINE, [PITCH, *before[to.FINE][1:]])
        log["perturbations"] = dict(min_pitch_deg=PITCH)
        log["stationary"] = to.prepare(api, args, log)
        api.set_dataref(t.THROTTLE, 0.)
        api.set_dataref(t.MIXTURE, 1.)
        for ratio in args.ratios:
            point(api, log, ratio)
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
        if api.get_scalar(to.REFS["pump"]) != pump:
            api.command(to.PUMP + ("_boost" if pump else "_off"), .2)
            time.sleep(.3)
        after = log["after"] = api.get_batch([*before, t.PAUSED])
        after[to.REFS["pump"]] = api.get_scalar(to.REFS["pump"])
        for key, old in before.items():
            new = after[key]
            if isinstance(old, list):
                ok = len(old) == len(new) and all(abs(x-y) <= .001 for x,y in zip(old, new))
            else:
                ok = abs(old-new) <= .001
            if not ok:
                errors.append(f"Readback mismatch {key}")
        if errors or after[t.PAUSED] != 1 or after[to.REFS["pump"]] != pump:
            raise RuntimeError("Idle probe restoration failed")
    log["status"] = "diagnostic_only"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH, help="Aircraft file relative to the simulator root")
    parser.add_argument("--ratios", type=float, nargs="+", default=[1.2, 1.3, 1.4, 1.5])
    args = parser.parse_args()
    if len(args.ratios) > 8 or not all(1.0 <= x <= 1.6 for x in args.ratios):
        parser.error("Choose at most eight ratios between 1.0 and 1.6")
    args.baseline = False
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(status="incomplete", version=args.version, request=to.request(args.acf), trace=[],
               settling=[], runup=[], trace_refs=dict(to.REFS, **EXTRA), results=[], ratios=args.ratios,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"idle.json").open("x", encoding="utf8") as stream:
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
