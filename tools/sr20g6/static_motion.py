"""Observe the native static blockage and alternate source in straight vertical motion.

Use the dedicated Field harness. The test pilot uses independently computed
calibrated airspeed and local vertical velocity throughout the exercise.
Never feed the failed gauges back into the controls. Preserve each raw row.
"""
import argparse
import hashlib
from itertools import groupby, pairwise
import json
import math
from pathlib import Path
from statistics import median
import sys

import attitude_card as ac
import flight_clock
from maneuver_checks import check_setup, offset_m
import maneuvers as m
import static_card as sc
import trial as t


FIXED = dict(ac.FIXED, weight=2600, cg="fwd")
SPEED = 112.
RATES = {"climb": 360., "descent": -360.}
IND = "sim/cockpit2/gauges/indicators/"
STATIC = {k: sc.REFS[k] for k in ("blockage", "alternate", "indicated_ft", "standby", "copilot",
                                  "ias_override", "ias_active", "field_kias", "field_kcas", "ground", "replay")}
STATIC.update(copilot_ft=IND+"altitude_ft_copilot", standby_ft=IND+"altitude_ft_stby",
              vsi=IND+"vvi_fpm_pilot", vsi_right=IND+"vvi_fpm_copilot")
REFS = m.REFS | {k: m.GO_REFS[k] for k in ("coupled", "conflict")} | ac.EXTRA | flight_clock.REFS | STATIC
# Duration in seconds, failure flag and alternate-static selector.
PHASES = {"primary": (6., 0, 0), "blocked": (17., 6, 0), "alternate_blocked": (10., 6, 1),
          "alternate": (8., 0, 1), "restored": (9., 0, 0)}
ORIGINAL = {sc.FAIL: 0, sc.SWITCH: 0}


def profile(reference, cycle=False):
    """Repeat both selector changes at the same times with clear ports."""
    phases = {}
    for name, setting in PHASES.items():
        phases[name] = setting
        if cycle and name == "alternate_blocked":
            phases.update(primary_recheck=(12., 6, 0), alternate_recheck=(10., 6, 1))
    if reference:
        return {k.replace("blocked", "reference"): (duration, 0, alternate)
                for k, (duration, _, alternate) in phases.items()}
    return phases


def guide(api, loop, pilot, label, target):
    loop.label = label
    s, dt = loop.next(label)
    if (not 2150 < s["alt_ft"] < 4950 or abs(s["local_vy"]) > 10 or not 86 < s["kcas"] < 142
            or s["ground"] or s["replay"] or s["conflict"]):
        raise RuntimeError("Outside static exercise envelope")
    ref = dict(s, kias=s["kcas"], fpm=s["local_vy"]/.00508)
    m.send(api, pitch=pilot.level(ref, dt, target), roll=pilot.bank(ref, 0., dt),
           yaw=m.clamp(-.03*s["beta"], -.3, .3), throttle=pilot.power(ref, SPEED, dt))
    return s


def restore(api, log):
    errors = log["source_errors"] = []
    for name, value in ORIGINAL.items():
        for attempt in range(3):
            try:
                if attempt or api.get_scalar(name) != value:
                    api.set_dataref(name, value)
                if api.get_scalar(name) != value:
                    raise RuntimeError("Readback mismatch")
                break
            except Exception as exc:
                log.setdefault("cleanup_attempts", []).append(f"{name} {exc}")
        else:
            errors.append(name)
    if errors:
        raise RuntimeError("Static source cleanup failed")


def fly(api, log, args):
    if sc.TOGGLE not in api.commands:
        raise RuntimeError("Alternate static command unavailable")
    loop, pilot = ac.Segment(api, log, 200.), m.Pilot()
    rate = RATES[args.direction]
    ready = start = None
    while True:
        r = guide(api, loop, pilot, "settle", rate)
        start = start or r["time"]
        if r["blockage"] or r["alternate"]:
            raise RuntimeError("Existing blockage or alternate static selection")
        ok = abs(r["kcas"]-SPEED) < .65 and abs(r["local_vy"]/.00508-rate) < 45 and abs(r["bank"]) < 1
        ready = (ready or r["time"]) if ok else None
        if ready and r["time"]-ready >= 5:
            break
        if r["time"]-start > 95:
            raise RuntimeError("No steady vertical motion")
    log["source_before"] = api.get_batch(list(ORIGINAL))
    if log["source_before"] != ORIGINAL:
        raise RuntimeError("Source changed before test")
    try:
        last_fail = last_alt = 0
        for name, (duration, fail, alt) in profile(args.reference, args.cycle_source).items():
            origin = r["time"]
            if fail != last_fail:
                api.set_dataref(sc.FAIL, fail)
            if alt != last_alt:
                api.command(sc.TOGGLE, .12)
            last_fail, last_alt = fail, alt
            while r["time"]-origin < duration:
                r = guide(api, loop, pilot, name, rate)
                if r["time"]-origin > .7 and (r["blockage"] != fail or abs(r["alternate"]-alt) > .01):
                    raise RuntimeError(f"Unexpected switch or failure in {name}")
    finally:
        restore(api, log)
        log["source_after"] = api.get_batch(list(ORIGINAL))
        if log["source_after"] != ORIGINAL:
            raise RuntimeError("Static source not restored")


def segment(rows, target, name, settings, calibrated_alternate=False):
    """Compare the first and last second, outside the switching interval."""
    duration, fail, alternate = settings
    start, end = rows[0]["time"], rows[-1]["time"]
    seq = [r for r in rows if r["time"]-start >= 1.]
    if not duration-.21 <= end-start <= duration+.21 or not seq:
        raise ValueError(f"Short or extended phase {name}")
    error = []
    for r in seq:
        if (not all(math.isfinite(r[k]) for k in (*STATIC, "kias", "kcas", "alt_ft", "local_vy"))
                or not 0 < r["pressure"] < 120000 or not r["sound"] > 0
                or not abs(r["kcas"]-m.stalls.kcas(r["tas_mps"], r["pressure"], r["sound"])) < .001
                or not abs(r["elevation_m"]/.3048-r["alt_ft"]) < .01
                or abs(r["local_vy"]/.00508-target) > 70 or abs(r["kcas"]-SPEED) > 2.
                or abs(r["bank"]) > 2 or abs(r["Q"]) > 1 or abs(r["g"]-1.) > .05):
            raise ValueError(f"Unstable or invalid flight during {name}")
        a = dict(r)
        if not sc.check(a, alternate, bool(fail), calibrated_alternate=calibrated_alternate):
            raise ValueError(f"Unexpected static source or ownership during {name}")
        if "chart_kias" in a:
            error.extend(abs(r[k]-a["chart_kias"]) for k in ("kias", "copilot", "standby"))
    early = [r for r in seq if r["time"]-seq[0]["time"] <= 1.]
    late = [r for r in seq if end-r["time"] <= 1.]

    def bounds(window):
        return {k: median(r[k] for r in window) for k in (
            "time", "alt_ft", "indicated_ft", "copilot_ft", "standby_ft", "vsi", "vsi_right",
            "kcas", "kias", "copilot", "standby", "pressure")}

    a, b = bounds(early), bounds(late)
    delta = {k: b[k]-a[k] for k in a}
    if (min(len(early), len(late)) < 4 or abs(delta["alt_ft"]*60/delta["time"]-target) > 65
            or delta["pressure"]*target >= 0):
        raise ValueError(f"Vertical displacement or pressure inconsistent during {name}")
    return dict(early=a, late=b, change=delta, samples=len(seq), max_error_kt=max(error, default=None))


def request(args):
    return t.request(args, dict(ktas=118.))


def score(log):
    a = log["args"]
    check_setup(log)
    if (log["status"] != "observation_pending_log_review" or log.get("error") or log["source_errors"]
            or log["source_before"] != ORIGINAL or log["source_after"] != ORIGINAL
            or not ac.valid_trial(log["version"], log["acf"]) or a["acf"] != log["acf"]
            or a["version"] != log["version"] or a["direction"] not in RATES or a.get("wb_route")
            or any(a[k] != v for k, v in FIXED.items()) or log["mode"] != a["mode"]
            or not isinstance(a["reference"], bool)
            or any(type(a.get(k, False)) is not bool for k in ("cycle_source", "calibrated_alternate"))
            or log["request"] != request(argparse.Namespace(**a))
            or any(log["sample_refs"].get(k) != v for k, v in REFS.items())):
        raise ValueError("Unexpected static motion trial")
    parts = [(name, list(rows)) for name, rows in groupby(log["trace"], lambda r: r["phase"])]
    phases = profile(a["reference"], a.get("cycle_source", False))
    if ([k for k, _ in parts] != ["settle", *phases]
            or any(s["blockage"] or s["alternate"] for s in parts[0][1])):
        raise ValueError("Missing or repeated phase")
    sequence = [r for _, rows in parts[1:] for r in rows]
    arm = offset_m(a["weight"], a["cg"])
    for r in sequence:
        if (any(r[k] != 1 for k in ("lock", "running", "prop_override", "throttle_override", "active", "coupled"))
                or any(r[k] for k in ("replay", "ground", "servos", "paused", "warning", "conflict", "path_override"))
                or r["version"] != a["version"] or not abs(r["flaps"]) < .005 or not abs(r["trim"]) < .003
                or not abs(r["kg"]/t.KG-a["weight"]) < 10 or not abs(r["cg_offset_m"]-arm) < .005
                or not 0 <= r["wind_mps"] < .3 or not 2150 < r["alt_ft"] < 4950):
            raise ValueError("Unexpected aircraft or controls")
    timing = flight_clock.compare(sequence)
    if not timing["verified"] or any(not 0 < r["time"]-q["time"] <= .21 for q, r in pairwise(sequence)):
        raise ValueError("Unverified timing")
    rate = RATES[a["direction"]]
    return dict(fpm=rate, clock=timing, reference=a["reference"],
                phases={k: segment(rows, rate, k, phases[k], a.get("calibrated_alternate", False))
                        for k, rows in parts[1:]})


def main():
    if sys.argv[1:2] == ["review"]:
        for path in sys.argv[2:]:
            data = json.loads(Path(path).read_bytes())
            result = score(data)
            if result != data["result"]:
                raise ValueError("Score changed on replay")
            print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--direction", choices=tuple(RATES), required=True)
    p.add_argument("--reference", action="store_true", help="Use the same selector sequence with no blockage")
    p.add_argument("--cycle-source", action="store_true", help="Reselect both sources before repair")
    p.add_argument("--calibrated-alternate", action="store_true",
                   help="Require calibrated airspeed on the alternate source with a primary blockage")
    a = p.parse_args()
    if not ac.valid_trial(a.version, a.acf):
        p.error("Use a separate Field trial")
    vars(a).update(FIXED)
    digest = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()
    log = dict(mode=a.mode, version=a.version, args=vars(a) | {"out": str(a.out)}, trace=[], sample_refs=REFS,
               request=request(a), status="incomplete", script_sha256=digest(__file__),
               pilot_sha256=digest(m.__file__), static_sha256=digest(sc.__file__), segment_sha256=digest(ac.__file__))
    a.out.mkdir(parents=True)
    with (a.out/"static-motion.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(a.port, timeout=15, workers=18) as api:
                m.run(api, a, log, exercise=fly)
            log["result"] = score(log)
            print("Static motion observed", flush=True)
            return 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1, allow_nan=False)


if __name__ == "__main__":
    raise SystemExit(main())
