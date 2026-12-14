"""Record shaft power and fuel flow over a lever and mixture grid in one level flight.

Diagnostic only. The autopilot holds altitude and heading while the script
steps the power lever and the mixture. Shaft power, manifold pressure, RPM and
fuel flow settle within seconds, so airspeed is left to drift. Compare the
rows with the POH power columns to see what the engine model does away from
the cruise fit point. Run only in a dedicated Field session.
"""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import time

import trial as t
from release import VERSION

LEVERS = (1.0, .94, .875, .80, .72, .64, .56, .48)
MIXTURES = (1.0, .90, .80, .70, .62, .58, .54, .50, .46)
KEYS = ("pa_ft", "oat_c", "isa_delta", "kias", "ktas", "throttle", "mixture", "map_inhg", "rpm", "gph",
        "power_pct", "shaft_w", "thrust_n", "blade_deg", "thro_use", "rated_w")
# Engine values a probe may step. Each is put back after its last value.
PROBES = ("sim/aircraft2/engine/engine_friction_ratio", "sim/aircraft2/engine/engine_health",
          "sim/aircraft2/engine/max_power_limited_watts", "sim/aircraft/engine/acf_pmax",
          "sim/aircraft/engine/acf_critalt", "sim/aircraft/engine/acf_mpmax")


def point(api, args, log, lever, mixture):
    api.set_dataref(t.THROTTLE, lever)
    api.set_dataref(t.MIXTURE, mixture)
    start = None
    window = []
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        time.sleep(.45)
        s = t.snapshot(api, log, "trace")
        t.safety(s, args)
        start = s["time"] if start is None else start
        if s["time"] - start < args.settle:
            continue
        window.append(s)
        if len(window) == 4:
            break
    else:
        raise TimeoutError("Simulator time stalled")
    row = {k: statistics.fmean(s[k] for s in window) for k in (*KEYS, *t.OPTIONAL) if k in window[0]}
    row.update(lever=lever, mixture_set=mixture,
               power_span=max(s["power_pct"] for s in window) - min(s["power_pct"] for s in window))
    log["points"].append(row)
    print(" ".join(f"{k}={row[k]:.2f}" for k in ("lever", "mixture_set", "map_inhg", "rpm", "gph", "power_pct",
                                                 "power_span", "kias", "pa_ft")), flush=True)
    return row


def probe(api, args, log, item, lever, mixture):
    """NAME=v1,v2: hold the lever and mixture, step one engine value, restore it."""
    name, _, values = item.partition("=")
    if name not in PROBES:
        raise ValueError(f"Not a probe dataref: {name}")
    old = api.get_raw(name)
    try:
        for value in map(float, values.split(",")):
            api.set_dataref(name, [value, *old[1:]] if isinstance(old, list) else value)
            row = point(api, args, log, lever, mixture)
            back = api.get_raw(name)
            row.update(probe=name, value=value, readback=back[0] if isinstance(back, list) else back)
            print(f"  {name.rsplit('/', 1)[-1]}={value:g} readback={row['readback']:g} "
                  f"thrust_n={row['thrust_n']:.0f} blade_deg={row['blade_deg']:.2f}", flush=True)
    finally:
        api.set_dataref(name, old)
        log.setdefault("probes_restored", {})[name] = api.get_raw(name) == old


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--alt", type=int, default=6000)
    parser.add_argument("--isa", type=float, default=0., help="Requested ISA deviation in Celsius")
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", default=t.PATH)
    parser.add_argument("--settle", type=float, default=3.5, help="Simulator seconds after each lever change")
    parser.add_argument("--levers", type=lambda v: tuple(map(float, v.split(","))), default=LEVERS)
    parser.add_argument("--mixtures", type=lambda v: tuple(map(float, v.split(","))), default=MIXTURES)
    parser.add_argument("--probe", action="append", metavar="DATAREF=V1,V2", help="After the grid")
    parser.add_argument("--probe-at", default="0.875:0.70", help="Lever:mixture pairs for the probes")
    args = parser.parse_args()
    args.case, args.climbing, args.baseline = "probe", False, False
    args.rpm, args.map, args.weight, args.flaps = 2500, None, 2600, 0
    args.offset, args.lead, args.bug_offset, args.throttle, args.mixture, args.set = 790., 55., 0., .72, .58, None
    target = dict(ktas=140., rpm=2500, weight_lb=2600, map_inhg=22., gph=11.)
    log = dict(args={k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()}, target=target,
               request=t.request(args, target), status="setup_failed", points=[],
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    args.out.mkdir(parents=True, exist_ok=False)
    path = args.out / "enginemap.json"
    with t.XPlaneApi(args.port, timeout=45, workers=8) as api:
        try:
            t.load(api, args, log)
            t.setup(api, args, log)
            deadline = time.monotonic() + 40
            while True:
                s = t.snapshot(api, log, "engagement")
                if t.mode_ok(s, False) and s["time"] - log["paused"][-1]["time"] > 4 and s["kias"] > 70:
                    break
                if time.monotonic() > deadline:
                    raise RuntimeError("Autopilot failed to acquire altitude hold")
                time.sleep(.5)
            for lever in args.levers:
                for mixture in args.mixtures:
                    row = point(api, args, log, lever, mixture)
                    # Stop leaning once combustion is failing. Enrich before the next lever.
                    if row["gph"] < 3 or row["power_pct"] < 15:
                        break
                api.set_dataref(t.MIXTURE, .8)
                time.sleep(1.5)
            for pair in args.probe_at.split(",") if args.probe else ():
                lever, mixture = map(float, pair.split(":"))
                point(api, args, log, lever, mixture)
                for item in args.probe:
                    probe(api, args, log, item, lever, mixture)
                    point(api, args, log, lever, mixture)
            log["status"] = "diagnostic_only"
        except Exception as exc:
            log["error"] = repr(exc)
            raise
        finally:
            try:
                api.set_dataref(t.THROTTLE, .72)
                api.set_dataref(t.MIXTURE, .58)
                if "sim/operation/pause_on" in api.commands:
                    t.pause(api, True, 5)
            except Exception as exc:
                log["pause_error"] = repr(exc)
            path.write_text(json.dumps(log, indent=1, default=str), encoding="utf-8", newline="\n")
            print(log["status"], path, flush=True)


if __name__ == "__main__":
    main()
