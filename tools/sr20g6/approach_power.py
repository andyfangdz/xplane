"""Warm straight descent at 78 KIAS and fixed manifold pressures.

An offshore sensitivity study for a separate Field trial. Every run writes
only propeller slot zero, verifies both stop readbacks and restores the
original array. The descent rate and RPM are results, never pilot targets.
Use the separate mixture comparison only at the original pitch stop.
"""
import argparse
import hashlib
from itertools import groupby, pairwise
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

import attitude_card as ac
import flight_clock
from maneuver_checks import check_setup, offset_m
import maneuvers as m
from release import VERSION
import takeoff
import trial as t


NATIVE = "sim/aircraft/prop/acf_min_pitch"
STOPS = (6.5, 7., 7.5, 8.)
CASES = ((2600, "fwd"), (3150, "mid"))
MIXTURES = (1., .9, .8, .7)
LEVELS = (15., 13.5, 12., 10.5)
LOW_MAP = (12., 11.5, 11., 10.5, 10., 9.5, 9.)
FUEL = dict(tank_kg="sim/flightmodel/weight/m_fuel_total",
            gauge_kg_s="sim/cockpit2/engine/indicators/fuel_flow_kg_sec",
            bsfc_ratio=t.MOD+"bsfc_ratio", power_trim=t.MOD+"power_trim",
            power_loss=t.MOD+"power_loss", mixture_strength=t.MOD+"mixture_strength")
LOW_HOLD_S = 110.
FIELDS = ("time", "kias", "kcas", "tas_mps", "pa_ft", "pitch", "alpha", "fpm",
          "throttle", "mixture", "rpm", "map_inhg", "fuel_kg_s", "oat_c", "rho",
          "actual_blade", "blade_deg", "governor_rpm", "shaft_w", "thrust_n", "elev_deg")
REFS = dict(m.REFS | m.GO_REFS | ac.EXTRA | flight_clock.REFS, native_deg=NATIVE,
            fine_deg=t.MOD+"fine_stop_deg")


def setting(stop):
    if stop not in STOPS:
        raise ValueError("Unrecognized diagnostic pitch stop")
    return [f"{NATIVE}[0]={stop:.1f}"]


def targets(reverse, low_map=False):
    if low_map:
        return list(LOW_MAP)
    return list(LEVELS[::-1] if reverse else LEVELS)


def label(target):
    return f"map-{target:g}"


def ready(r, target, mixture=1.):
    return (abs(r["kias"]-78.) <= .6 and abs(r["map_inhg"]-target) <= .15
            and abs(r["flaps"]-1.) <= .005 and abs(r["mixture"]-mixture) <= .005
            and abs(r["g"]-1.) <= .035 and abs(r["bank"]) < 2.
            and abs(r["beta"]) < 3. and abs(r["Q"]) < .6 and abs(r["fpm"]) < 1250.)


def stop_matches(r, stop):
    return abs(r["fine_deg"]-stop) < .002 and abs(r["native_deg"]-stop) < .002


def verify_setting(log, stop):
    before = log["settings_before"]
    if (set(before) != {NATIVE} or not isinstance(before[NATIVE], list) or not before[NATIVE]
            or abs(before[NATIVE][0]-6.5) > .0001 or abs(log["settings"][NATIVE]-stop) > .0001):
        raise ValueError("Unexpected native setting or starting aircraft")


def fly(api, log, args):
    verify_setting(log, args.stop)
    loop, pilot = ac.Segment(api, log, 480. if args.lower else 360.), m.Pilot()
    api.set_dataref(t.MIXTURE, 1.)
    m.send(api, throttle=.5)
    for phase, flaps in (("clean", 0.), ("half", .5), ("full", 1.)):
        loop.label = phase
        m.send(api, flaps=flaps)
        m.settle(loop, api, pilot, 90., seconds=6., timeout=95.)
    loop.label = "final"
    # Keep the same initial altitude and floor. Extend the stabilized
    # descent to lower the pressure-altitude mismatch on approach.
    entry = m.approach(loop, api, pilot, 78., None, path=3.,
                       seconds=LOW_HOLD_S if args.lower else 9.,
                       timeout=220. if args.lower else 100.)
    lever = entry["throttle"]
    mixture = args.mix_test if args.mix_test is not None else 1.
    if args.mix_test is not None:
        api.set_dataref(t.MIXTURE, mixture)
    for target in targets(args.reverse, args.low_map):
        loop.label = label(target)
        start = log["trace"][-1]["time"]
        good = None
        while True:
            r, dt = loop.next(loop.label)
            if not stop_matches(r, args.stop) or not r["coupled"] or r["conflict"]:
                raise RuntimeError("Lost propeller or power control")
            if r["time"]-start > 50.:
                raise RuntimeError("Could not establish a steady pressure and speed")
            pilot.speed(r, 78., dt)
            lever += m.clamp(.05*(target-r["map_inhg"]), -.055, .055)*dt
            lever = m.clamp(lever, .1, .75)
            m.send(api, pitch=pilot.elevator, roll=pilot.bank(r, 0., dt),
                   yaw=m.clamp(-.03*r["beta"], -.3, .3), throttle=lever)
            good = (good or r["time"]) if ready(r, target, mixture) else None
            if good and r["time"]-good >= 10.:
                print(label(target), *(round(r[k], 3) for k in ("kias", "pa_ft", "rpm", "actual_blade",
                                                               "map_inhg", "fpm")), flush=True)
                break


def window(rows, target, mixture=1.):
    interval = [r for r in rows if rows[-1]["time"]-r["time"] <= 8.]
    if (not interval or interval[-1]["time"]-interval[0]["time"] < 7.79
            or not all(ready(s, target, mixture) for s in interval)):
        raise ValueError("Unsteady manifold pressure or airspeed window")
    point = {k: median(r[k] for r in interval) for k in FIELDS}
    if "bsfc_ratio" in interval[0]:
        point.update({k: median(r[k] for r in interval) for k in FUEL})
        point["indicated_gph"] = point["gauge_kg_s"]*600/t.KG
    rpm_range = max(r["rpm"] for r in interval)-min(r["rpm"] for r in interval)
    return dict(point, samples=len(interval), target=target, rpm_range=rpm_range,
                gph=point["fuel_kg_s"]*600/t.KG, ktas=point["tas_mps"]*3600/1852,
                relative_deg=median(s["pitch"]-m.path_angle(s) for s in interval))


def fuel_balance(rows):
    """Compare the total in the tanks, engine flow and gauge through all pressure steps."""
    if (len(rows) < 2 or rows[-1]["time"]-rows[0]["time"] < 39.
            or any(not 0 < b["time"]-a["time"] <= .21 for a, b in pairwise(rows))
            or any(not all(math.isfinite(s[k]) for k in (*FUEL, "fuel_kg_s"))
                   or min(s["gauge_kg_s"], s["fuel_kg_s"], s["tank_kg"], s["mixture_strength"]) <= 0
                   or s["power_loss"] or not .6 <= s["bsfc_ratio"] <= 3.
                   or not .7 <= s["power_trim"] <= 1.12 for s in rows)):
        raise ValueError("Invalid metering trace")
    def integrate(key):
        return sum(.5*(a[key]+b[key])*(b["time"]-a["time"]) for a, b in pairwise(rows))
    used = rows[0]["tank_kg"]-rows[-1]["tank_kg"]
    delivered, gauge = integrate("fuel_kg_s"), integrate("gauge_kg_s")
    if used <= 0 or any(b["tank_kg"]-a["tank_kg"] > .0001 for a, b in pairwise(rows)):
        raise ValueError("Unexpected fuel increase or no consumption")
    return dict(tank_kg=used, delivered_kg=delivered, gauge_kg=gauge,
                tank_error_pct=100*(used/delivered-1), gauge_error_pct=100*(gauge/delivered-1))


def score(log):
    check_setup(log)
    a = log["args"]
    case = a["weight"], a["cg"]
    stop = a["stop"]
    lower = a.get("lower", False)
    mix_test = a.get("mix_test")
    low_map = a.get("low_map", False)
    if type(low_map) is not bool or (low_map and mix_test is None):
        raise ValueError("Low pressure sweep requires a separate mixture test")
    if mix_test is not None and (lower == low_map or a["reverse"] or stop != 6.5
                                 or type(mix_test) is not float or mix_test not in MIXTURES):
        raise ValueError("Mixture comparison requires one descending sweep at the normal stop")
    mixture = mix_test if mix_test is not None else 1.
    conf = dict(ac.WARM, set=setting(stop))
    if (case not in CASES or not ac.valid_trial(a["version"], a["acf"])
            or log["version"] != a["version"] or log["acf"] != a["acf"]
            or log["mode"] != "attitude" or log["status"] != "diagnostic_only"
            or type(a["reverse"]) is not bool or type(lower) is not bool or log.get("error") or a.get("wb_route")
            or any(a[k] != v for k, v in conf.items())
            or log["request"] != t.request(argparse.Namespace(**a), dict(ktas=94.))
            or log["restored_stop"] != log["settings_before"][NATIVE]):
        raise ValueError("Unexpected setup, power schedule or restoration")
    verify_setting(log, stop)
    phases = [(k, list(g)) for k, g in groupby(log["trace"], key=lambda r: r["phase"])]
    pressure = targets(a["reverse"], low_map)
    if [p for p, _ in phases] != ["clean", "half", "full", "final", *map(label, pressure)]:
        raise ValueError("Missing or repeated step")
    rows = phases[3][1]
    interval = LOW_HOLD_S-1 if lower else 8.
    entry = [r for r in rows if r["time"] >= rows[-1]["time"]-interval]
    if lower and (not 800. <= rows[-1]["pa_ft"] <= 1050.
                  or entry[-1]["time"]-entry[0]["time"] < interval-.21
                  or any(not (abs(r["kias"]-78.) < .8 and abs(r["bank"]) < 2.
                              and abs(r["g"]-1) < .04 and abs(r["Q"]) < .6
                              and abs(m.path_angle(r)+3.) < .2) for r in entry)):
        raise ValueError("Expected a continuous lower descent")
    if not lower and rows[-1]["pa_ft"] < 1400.:
        raise ValueError("Unexpected low entry for the original sweep")
    sequence = [r for r in log["trace"] if r["time"] >= entry[0]["time"]]
    clock = flight_clock.compare(sequence)
    arm = offset_m(*case)
    if not clock["verified"] or any(not 0 < s["time"]-r["time"] <= .21 for r, s in pairwise(sequence)):
        raise ValueError("Gap or invalid simulator timing")
    for r in sequence:
        wanted = 1. if r["phase"] == "final" else mixture
        if (not all(math.isfinite(r[k]) for k in FIELDS)
                or not (200 <= r["pa_ft"] <= 2200 and 14 < r["oat_c"] < 24
                        and 72 <= r["kias"] <= 84 and r["elevation_m"] >= 60.
                        and abs(r["bank"]) < 5 and abs(r["fpm"]) < 1500 and 0 <= r["wind_mps"] < .3
                        and abs(r["kg"]/t.KG-case[0]) < 10 and abs(r["cg_offset_m"]-arm) < .005
                        and r["version"] == log["version"] and abs(r["trim"]) < .003
                        and abs(r["mixture"]-wanted) < .005 and abs(r["flaps"]-1.) < .005
                        and r["rpm"] > 1000 and abs(r["governor_rpm"]-2500.) < 1.
                        and min(r["actual_blade"], r["blade_deg"]) >= stop-.005
                        and r["stalled"] < .12 and stop_matches(r, stop))
                or not all(r[k] == 1 for k in ("active", "running", "coupled", "lock", "prop_override",
                                               "throttle_override"))
                or any(r[k] for k in ("conflict", "warning", "paused", "servos", "path_override"))):
            raise ValueError("Aircraft state or propeller setting mismatch")
    result = dict(case=case, stop=stop, reverse=a["reverse"], lower=lower, clock=clock,
                  points=[window(group, target, mixture) for (_, group), target in zip(phases[4:], pressure, strict=True)])
    if mix_test is not None:
        result["mix_test"] = mix_test
        if "low_map" in a:
            if any(log["sample_refs"].get(k) != v for k, v in FUEL.items()):
                raise ValueError("Unexpected fuel data source")
            result["low_map"] = low_map
            result["fuel_balance"] = fuel_balance([r for _, group in phases[4:] for r in group])
    return result


def review(cards, *, mixture=False, low_map=False):
    if low_map and not mixture:
        raise ValueError("Low pressure sweep requires mixture scoring")
    runs, seen, versions = [], set(), set()
    for log in cards:
        result = score(log)
        if ("mix_test" in result) != mixture or result.get("low_map", False) != low_map:
            raise ValueError("Keep the stop and mixture comparisons separate")
        key = result["case"], result["mix_test" if mixture else "stop"], result["reverse"]
        if key in seen:
            raise ValueError("Repeated diagnostic")
        seen.add(key)
        runs.append(result)
        versions.add(tuple(log[k] for k in ("acf", "version", "script_sha256", "pilot_sha256", "segment_sha256")))
    if len(versions) != 1 or len({s["lower"] for s in runs}) != 1:
        raise ValueError("Missing or mixed model, pilot or entry height")
    expected = {(case, setting, False) for case in CASES for setting in (MIXTURES if mixture else STOPS)}
    return dict(identity=versions.pop(), runs=runs, missing=sorted(expected-seen))


def departure(log):
    """Replay a temporary-stop takeoff and retain every original rejection."""
    stop = log["perturbations"].get("min_pitch_deg")
    before = log["settings_before"]
    if (stop not in STOPS or log["version"] < 138 or not re.fullmatch(
            rf"Aircraft/SR20 G6 Field Trials/q{log['version']}[a-z]/SR20_G6\.acf", log["acf"])
            or log["perturbations"] != {"min_pitch_deg": stop} or log["set"]
            or log.get("screen") or log.get("error") or log["pilot_variant"] or log["interpolate_cue"]
            or log["pilot_profile"] != "later" or log["light_rotation"] != "whole"
            or log["weight_lb"] != 3150 or log["field"] != "KCDW"
            or log["requested_oat_c"] not in (5., 22., 30.)
            or set(before) != {NATIVE} or before[NATIVE][0] != 6.5 or before != log["settings_after"]
            or log["settings_readback"][NATIVE] != stop
            or log["restore_errors"] or log["after"][t.PAUSED] != 1
            or log["initial_pump"] != log["after"][takeoff.REFS["pump"]]
            or any(abs(log["after"][k]-v) > .01 for k, v in log["before"].items())):
        raise ValueError("Expected a restored warm or cold stop diagnostic")
    copy = log.copy()
    takeoff.score(copy)
    if (any(copy[key] != log[key] for key in ("measured", "error_pct", "status", "rejections"))
            or log["frame_review"] != takeoff.check_recorder(copy, "takeoff", takeoff.LIMITS["roll_ft"])):
        raise ValueError("Departure did not reproduce")
    rows = log["trace"]
    entry = log["release"]
    climb = [r for r in rows if 52 <= r["kias"] <= 70]
    if (not climb or any(not (abs(r["min_pitch_deg"]-stop) <= .002 and r["blade_deg"] >= stop-.005
                              and r["rpm"] > 1000)
                         for r in [entry, *rows])):
        raise ValueError("Missing departure speeds or incorrect fine stop")
    return dict(stop=stop, oat_c=log["requested_oat_c"], rpm=entry["rpm"], blade_deg=entry["blade_deg"],
                early_rpm=median(r["rpm"] for r in climb), min_blade_deg=min(r["blade_deg"] for r in climb),
                max_blade_deg=max(r["blade_deg"] for r in climb), measured=log["measured"],
                error_pct=log["error_pct"], rejected=log["rejections"], frame_review=log["frame_review"])


def runway(cards):
    missing = {(temp, stop) for temp in (5., 22., 30.) for stop in STOPS}
    versions, rows = set(), []
    for card in cards:
        versions.add(tuple(card[k] for k in ("acf", "version", "script_sha256")))
        d = departure(card)
        key = d["oat_c"], d["stop"]
        if key not in missing:
            raise ValueError("Repeated takeoff")
        missing.remove(key)
        rows.append(d)
    if len(versions) != 1:
        raise ValueError("Missing or mixed takeoff series")
    return dict(identity=versions.pop(), runs=rows, missing=sorted(missing))


def main():
    if sys.argv[1:2] in (["review"], ["runway"], ["mixture"], ["low-map"]):
        cards = (json.loads(Path(s).read_bytes()) for s in sys.argv[2:])
        data = runway(cards) if sys.argv[1] == "runway" else review(
            cards, mixture=sys.argv[1] in ("mixture", "low-map"), low_map=sys.argv[1] == "low-map")
        print(json.dumps(data, indent=2, allow_nan=False))
        return 2 if data["missing"] else 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--acf", required=True)
    p.add_argument("--weight", type=int, choices=(2600, 3150), required=True)
    p.add_argument("--stop", type=float, choices=STOPS, required=True)
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--lower", action="store_true", help="Extend the 3 degree descent before the pressure sweep")
    p.add_argument("--low-map", action="store_true", help="Sample 12 down to 9 inHg after the high entry")
    p.add_argument("--mix-test", type=float, choices=MIXTURES,
                   help="Separate sensitivity test with --lower or --low-map at the 6.5 degree stop")
    a = p.parse_args()
    if not ac.valid_trial(a.version, a.acf):
        p.error("Use a separate 1.38 or later Field trial")
    if a.low_map and a.mix_test is None:
        p.error("--low-map needs --mix-test")
    if a.mix_test is not None and (a.lower == a.low_map or a.reverse or a.stop != 6.5):
        p.error("--mix-test needs one of --lower and --low-map, --stop 6.5 and no --reverse")
    a.cg = dict(CASES)[a.weight]
    vars(a).update(ac.WARM)
    a.set = setting(a.stop)
    digest = lambda file: hashlib.sha256(Path(file).read_bytes()).hexdigest()
    log = dict(mode=a.mode, version=a.version, args=vars(a) | {"out": str(a.out)}, trace=[], sample_refs=REFS,
               request=t.request(a, dict(ktas=94.)), status="incomplete", script_sha256=digest(__file__),
               pilot_sha256=digest(m.__file__), segment_sha256=digest(ac.__file__))
    if a.mix_test is not None:
        log["sample_refs"] = REFS | FUEL
    a.out.mkdir(parents=True)
    with (a.out/"approach-power.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(a.port, timeout=40, workers=18) as api:
                m.run(api, a, log, exercise=fly)
                log["restored_stop"] = api.get_raw(NATIVE)
            log["result"] = score(log)
            print("Diagnostic verified", flush=True)
            return 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
