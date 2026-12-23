"""Compare level flight, equal-speed flap steps and a stabilized descent.

A separate, calm simulator exercise using the existing virtual pilot. No
recorder data, aircraft adjustments or scripted attitude changes are used.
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

import flight_clock
from maneuver_checks import check_setup, offset_m
import maneuvers as m
from release import VERSION
import trial as t


CASES = ((2400, "solo"), (2500, "solo"), (2600, "fwd"), (2600, "rear"),
         (2600, "bags"), (2850, "pair"), (2850, "bags"), (3150, "fwd"),
         (3150, "mid"), (3150, "aft"))
# Nominal KIAS, actual flap fraction, descent angle (positive down).
HOLDS = {"fast": (130, 0., 0.), "clean": (90, 0., 0.), "half": (90, .5, 0.),
         "full": (90, 1., 0.), "final": (78, 1., 3.)}
EXTRA = {k: t.REFS[k] for k in ("mixture", "map_inhg", "fuel_kg_s", "oat_c")}
FIXED = dict(alt=3600, lead=0., offset=790., climbing=False, baseline=False, trim=0.,
             mode="attitude", set=None, sample_delay=.01, flaps=0)
WARM = dict(FIXED, alt=1950, isa=7, warm_band=True)
SPEEDS = {"quick_clean": (137, 0., 0.), "fast": HOLDS["fast"], "slow_clean": (121, 0., 0.),
          "clean": HOLDS["clean"], "half": HOLDS["half"], "full": HOLDS["full"],
          "quick_final": (82, 1., 3.), "final": HOLDS["final"], "slow_final": (74, 1., 3.)}


def valid_trial(version, acf):
    return version >= 138 and re.fullmatch(
        rf"Aircraft/SR20 G6 Field Trials/r{version}[a-z]/SR20_G6\.acf", acf)


class Segment(m.Loop):
    """Label the trace during collection rather than inferring flap transitions."""
    label = "fast"

    def next(self, phase):
        r, dt = super().next(self.label)
        if (r["warning"] or abs(r["bank"]) > 15 or r["kias"] < 72 or r["elevation_m"] < 60.
                or (r["flaps"] > .51 and r["kias"] > 100)
                or (r["flaps"] > .01 and r["kias"] > 115)):
            raise RuntimeError("Out of the straight-flight test envelope")
        return r, dt


def fly(api, log, args):
    warm = getattr(args, "warm_band", False)
    loop, pilot = Segment(api, log, 640. if warm else 420.), m.Pilot()
    for label, (speed, flaps, angle) in (SPEEDS if warm else HOLDS).items():
        loop.label = label
        if label == "clean":
            api.set_dataref(t.MIXTURE, 1.)
            m.send(api, throttle=.48)
        if angle:
            # Keep the first warm descent long enough to bring the two
            # slower points closer to sea level without changing position.
            duration = 90. if label == "quick_final" else 12.
            end = m.approach(loop, api, pilot, speed, None, path=angle,
                             seconds=duration, timeout=duration+88.)
            print("Height", round(end["pa_ft"]), flush=True)
        else:
            if flaps:
                if abs(log["trace"][-1]["kias"]-speed) >= 1.:
                    raise RuntimeError("Unexpected speed before flap extension")
                m.send(api, flaps=flaps)
            end = m.settle(loop, api, pilot, speed, seconds=12., timeout=120.)
        print(label, *(round(end[k], 3) for k in ("time", "kias", "pitch", "fpm", "flaps")), flush=True)


def measure(label, rows):
    """Last ten seconds, after allowing two seconds of settling margin."""
    speed, flap, angle = SPEEDS[label]
    target_mix = .8 if speed > 100 else 1.
    tail = [r for r in rows if rows[-1]["time"]-r["time"] <= 10.]
    if not tail or tail[-1]["time"]-tail[0]["time"] < 9.79:
        raise ValueError("Short interval in "+label)
    for r in tail:
        goal = -math.sin(math.radians(angle))*r["tas_mps"]/.00508
        if (not 0 < r["tas_mps"] < 95 or abs(r["flaps"]-flap) > .005
                or abs(r["kias"]-speed) > (1. if not angle else .8)
                or abs(r["mixture"]-target_mix) > .005
                or abs(r["fpm"]-goal) > (26 if angle else 60)
                or abs(r["g"]-1) > .04 or abs(r["bank"]) > 2.
                or abs(r["Q"]) > .6 or abs(r["beta"]) > 3.
                or r["warning"] or r["stalled"] >= .12):
            raise ValueError("Unsteady or misconfigured interval in "+label)
    result = {k: median(r[k] for r in tail) for k in (
        "kias", "kcas", "tas_mps", "fpm", "pa_ft", "pitch", "alpha", "beta",
        "flaps", "elev_deg", "throttle", "rpm", "map_inhg", "fuel_kg_s", "kg", "cg_offset_m")}
    # Cross-check pitch minus path against a separate path reconstructed
    # from absolute height change and the integral of true airspeed.
    length = sum((b["time"]-a["time"])*(b["tas_mps"]+a["tas_mps"])*.5 for a, b in pairwise(tail))
    dh = tail[-1]["elevation_m"]-tail[0]["elevation_m"]
    height_path = math.degrees(math.asin(dh/length))
    relative = median(r["pitch"]-m.path_angle(r) for r in tail)
    geometric = result["pitch"]-height_path
    if abs(geometric-relative) > .25:
        raise ValueError("Path estimates disagree in "+label)
    return dict(result, relative_deg=relative, geometric_deg=geometric,
                start=tail[0]["time"], end=tail[-1]["time"], samples=len(tail))


def score(card):
    check_setup(card)
    a = card["args"]
    warm = a.get("warm_band", False)
    targets, setup = (SPEEDS, WARM) if warm else (HOLDS, FIXED)
    case = a["weight"], a["cg"]
    if (case not in CASES or card["version"] != a["version"] or not valid_trial(a["version"], a["acf"])
            or card["status"] != "observation_pending_log_review" or card["mode"] != "attitude"
            or type(warm) is not bool or any(a[k] != v for k, v in setup.items())
            or a.get("isa", 0) != setup.get("isa", 0) or a.get("wb_route")
            or card.get("error") or card["acf"] != a["acf"]
            or card["request"] != request(argparse.Namespace(**a))):
        raise ValueError("Unexpected test setup")
    parts = [(key, list(group)) for key, group in groupby(card["trace"], lambda r: r["phase"])]
    if [key for key, _ in parts] != list(targets):
        raise ValueError("Missing or duplicated flight phase")
    # Startup and override acquisition are outside the continuous test.
    first = parts[0][1]
    rows = [r for r in card["trace"] if r["time"] >= first[-1]["time"]-10.]
    clock = flight_clock.compare(rows)
    arm = offset_m(*case)
    if (not clock["verified"] or any(not 0 < b["time"]-a["time"] <= .21 for a, b in pairwise(rows))
            or any(not all(math.isfinite(r[k]) for k in (
                    "kias", "kcas", "tas_mps", "bank", "pitch", "beta", "alpha", "Q", "g", "pa_ft",
                    "rpm", "throttle", "map_inhg", "fuel_kg_s", "stalled", "elev_deg", "flaps", "fpm",
                    "kg", "cg_offset_m", "wind_mps", "mixture", "trim", "elevation_m"))
                   or r["version"] != card["version"] or abs(r["kg"]/t.KG-case[0]) > 10.
                   or not m.height_ok(card, r) or r["elevation_m"] < 60. or r["wind_mps"] < 0
                   or abs(r["cg_offset_m"]-arm) > .005 or r["wind_mps"] > .3 or abs(r["trim"]) > .003
                   or not all(r[k] == 1 for k in ("active", "running", "lock", "coupled",
                                                  "prop_override", "throttle_override"))
                   or any(r[k] for k in ("warning", "paused", "conflict", "servos", "path_override"))
                   for r in rows)):
        raise ValueError("Aircraft, time, mass, balance or control ownership changed")
    levels = {key: measure(key, values) for key, values in parts}
    if warm:
        for key, samples in parts:
            tail = [r for r in samples if samples[-1]["time"]-r["time"] <= 10.]
            if not all(200 <= r["pa_ft"] < 2400 and 14 < r["oat_c"] < 24
                       and 1.05 < r["rho"] < 1.30 for r in tail):
                raise ValueError("Warm altitude or weather outside the comparison")
            levels[key].update(q_pa=median(.5*r["rho"]*r["tas_mps"]**2 for r in tail),
                               oat_c=median(r["oat_c"] for r in tail))
    delta = {key: levels["clean"]["relative_deg"]-levels[key]["relative_deg"]
             for key in ("half", "full")}
    return dict(case=case, clock=clock, holds=levels, drop_at_90=delta,
                final_minus_fast_deg=levels["final"]["relative_deg"]-levels["fast"]["relative_deg"])


def review(cards):
    seen, identities, flights = set(), set(), []
    modes = set()
    for card in cards:
        identities.add(tuple(card[k] for k in ("acf", "version", "script_sha256", "pilot_sha256")))
        result = score(card)
        modes.add(tuple(result["holds"]))
        if result["case"] in seen:
            raise ValueError("Repeated load")
        seen.add(result["case"])
        flights.append(result)
    if len(identities) != 1 or len(modes) != 1:
        raise ValueError("Missing or mixed aircraft or pilots")
    return dict(identity=identities.pop(), flights=flights, missing=sorted(set(CASES)-seen))


def request(a):
    return t.request(a, dict(ktas=146. if getattr(a, "warm_band", False) else 139.))


def main():
    if sys.argv[1:2] == ["review"]:
        report = review(json.loads((d/"attitude.json").read_bytes()) for d in map(Path, sys.argv[2:]))
        print(json.dumps(report, indent=2, allow_nan=False))
        return 2 if report["missing"] else 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--weight", type=int, required=True)
    p.add_argument("--cg", required=True)
    p.add_argument("--warm-band", action="store_true",
                   help="Use a lower, warmer entry with speed holds on either side of each comparison")
    a = p.parse_args()
    if (a.weight, a.cg) not in CASES or not valid_trial(a.version, a.acf):
        p.error("Use a separate Field trial and one of the listed station loads")
    vars(a).update(WARM if a.warm_band else FIXED)
    log = dict(mode=a.mode, version=a.version, args=vars(a) | {"out": str(a.out)}, trace=[],
               request=request(a), sample_refs=m.REFS | m.GO_REFS | EXTRA | flight_clock.REFS,
               status="incomplete", script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               pilot_sha256=hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest())
    a.out.mkdir(parents=True)
    with (a.out/"attitude.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(a.port, timeout=40, workers=18) as api:
                m.run(api, a, log, exercise=fly)
            log["review"] = score(log)
            print("Path and restoration checks passed", flush=True)
            return 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
