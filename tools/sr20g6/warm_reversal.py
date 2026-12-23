"""Offshore power application after a warm 81 KIAS descent.

Use the straight-flight pilot and guard from attitude_card. The three
lever travel times are inputs to a sensitivity test. These observations
are separate from the scored, high-altitude go-arounds in go_gate.
"""
import argparse
import hashlib
from itertools import groupby, pairwise, product
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

import attitude_card as ac
import approach_power
import flight_clock
import meter_balance
from maneuver_checks import check_setup, offset_m
import maneuvers as m
from release import VERSION
import trial as t

CASES = ((2600, "fwd"), (3150, "mid"))
RAMPS = (3, 1, 5)
# Longer on the shallower path to reach comparable pressure altitudes.
HOLDS = {3: 135., 4: 100.}
# Use a separate, steeper entry to exercise the low-MP metering limit.
# Keep the original matched-height series separate from this diagnostic.
METER_PATH = 5
ENTRY = HOLDS | {METER_PATH: 70.}
FLOW = approach_power.FUEL | dict(meter_mp=t.MOD+"map_inhg")
DURATION = 30.
REFS = m.REFS | m.GO_REFS | ac.EXTRA | flight_clock.REFS


def meter_trial(version, acf):
    return version >= 138 and re.fullmatch(
        rf"Aircraft/SR20 G6 Field Trials/f{version}[a-z]/SR20_G6\.acf", acf)


def valid_trial(version, acf, path):
    # The read-only fuel observer is restricted to the separate 5° flights.
    return ac.valid_trial(version, acf) or (path == METER_PATH and meter_trial(version, acf))


class Transition:
    """Use speed feedback through two flap changes. Trim remains fixed."""

    def __init__(self, entry, ramp):
        self.entry = entry
        self.ramp = ramp
        self.arrest = True
        self.half = self.clean = self.retracted = None

    def update(self, s):
        elapsed = s["time"] - self.entry["time"]
        initial = self.entry["throttle"]
        power = initial + (1.-initial)*min(1., elapsed/self.ramp)
        change = None
        if self.half is None and s["throttle"] >= .999:
            self.half = s
            change = .5
        elif self.half and self.clean is None and m.climb_gate(s, self.entry):
            self.clean = s
            change = 0.
        if self.clean and self.retracted is None and s["flaps"] <= .005:
            self.retracted = s
        speed, rate = (81., 0.) if self.retracted is None else m.climb_reference(
            s["time"]-self.retracted["time"], .8)
        self.arrest = self.arrest and s["fpm"] < 0 and self.clean is None
        return dict(lever=power, flap_change=change, target=speed, rate=rate, arrest=self.arrest)


def fly(api, log, args):
    loop, pilot = ac.Segment(api, log, 420.), m.Pilot()
    api.set_dataref(t.MIXTURE, 1.)
    m.send(api, throttle=.5)
    for label, setting in (("clean", 0.), ("half", .5), ("full", 1.)):
        loop.label = label
        m.send(api, flaps=setting)
        m.settle(loop, api, pilot, 90., seconds=6., timeout=95.)
    loop.label = "final"
    entry = m.approach(loop, api, pilot, 81., None, path=args.path,
                       seconds=ENTRY[args.path], timeout=235.)
    if not 400 <= entry["pa_ft"] < 1200:
        raise RuntimeError("Entry outside the low-altitude comparison")
    loop.label = "climb"
    guide = Transition(entry, args.ramp)
    while True:
        s, dt = loop.next("climb")
        command = s["command"] = guide.update(s)
        if command["flap_change"] is not None:
            m.send(api, flaps=command["flap_change"])
        pitch = pilot.speed(s, command["target"], dt, .1, rate=command["rate"], damping=.04,
                            arrest=command["arrest"])
        m.send(api, pitch=pitch, roll=pilot.bank(s, 0., dt), yaw=m.clamp(-.04*s["beta"], -.4, .4),
               throttle=command["lever"])
        if s["time"]-entry["time"] >= DURATION:
            break


def segments(card):
    phases = [(key, list(group)) for key, group in groupby(card["trace"], lambda r: r["phase"])]
    if [name for name, _ in phases] != ["clean", "half", "full", "final", "climb"]:
        raise ValueError("Incomplete or repeated phase")
    return phases[-2][1], phases[-1][1]


def replay(entry, rows, ramp):
    guide = Transition(entry, ramp)
    expected = entry["throttle"]
    for r in rows:
        command = guide.update(r)
        if r["command"] != command:
            raise ValueError("Unexpected lever, flap or speed command")
        if not abs(r["throttle"]-expected) <= .003:
            raise ValueError("Lever readback did not follow command")
        expected = command["lever"]
    if (guide.retracted is None or not ramp-.05 <= guide.half["time"]-entry["time"] < ramp+.5
            or not DURATION <= rows[-1]["time"]-entry["time"] < DURATION+.22
            or any(abs(r["flaps"]-1.) > .005 for r in rows if r["time"] <= guide.half["time"])
            or any(r["flaps"] < .495 for r in rows if r["time"] <= guide.clean["time"])
            or any(abs(r["flaps"]) > .005 for r in rows if r["time"] >= guide.retracted["time"])
            or any(r["throttle"] < .999 for r in rows if r["time"] >= guide.half["time"])):
        raise ValueError("Incomplete throttle or flap travel")
    return guide


def meter_exit(steady, climb):
    """Report the first sampled return to ordinary fuel authority."""
    interval = steady+climb
    if (any(not math.isfinite(s["meter_mp"]) or abs(s["meter_mp"]-s["map_inhg"]) > 2.
            for s in interval) or not any(s["meter_mp"] < 12. for s in steady[-10:])):
        raise ValueError("Missing low-power entry or invalid manifold pressure")
    crossing = next((s for s in climb if s["meter_mp"] >= 12.), None)
    if crossing is None:
        raise ValueError("No pressure crossing")
    after = [s for s in climb if s["meter_mp"] >= 12.]
    start = [s for s in steady if steady[-1]["time"]-s["time"] <= 6.]
    return dict(crossing_s=crossing["time"]-steady[-1]["time"], crossing_mp=crossing["meter_mp"],
                crossing_ratio=crossing["bsfc_ratio"], max_after=max(s["bsfc_ratio"] for s in after),
                over_limit=sum(s["bsfc_ratio"] > 2. for s in after),
                initial_ratio=median(s["bsfc_ratio"] for s in start),
                initial_gph=median(s["fuel_kg_s"] for s in start)*600/t.KG,
                peak_gph=max(s["fuel_kg_s"] for s in climb)*600/t.KG,
                gauge_peak_gph=max(s["gauge_kg_s"] for s in climb)*600/t.KG,
                raw=approach_power.fuel_balance(interval), aligned=meter_balance.compare(interval))


def score(card):
    check_setup(card)
    a = card["args"]
    case = a["weight"], a["cg"]
    if (case not in CASES or a["ramp"] not in RAMPS or a["path"] not in ENTRY
            or any(a[k] != v for k, v in ac.WARM.items()) or a.get("wb_route")
            or not valid_trial(a["version"], a["acf"], a["path"]) or card["version"] != a["version"]
            or card["acf"] != a["acf"] or card["mode"] != "attitude" or card.get("error")
            or card["status"] != "observation_pending_log_review"
            or card["request"] != t.request(argparse.Namespace(**a), dict(ktas=94.))):
        raise ValueError("Unexpected flight or setup")
    final, climb = segments(card)
    entry = final[-1]
    interval = ENTRY[a["path"]] - 1.
    steady = [r for r in final if r["time"] >= entry["time"]-interval]
    if (not 400 <= entry["pa_ft"] < 1200 or not abs(m.path_angle(entry)+a["path"]) < .05
            or entry["time"]-steady[0]["time"] < interval-.21
            or any(not (abs(r["kias"]-81.) < .8 and abs(r["bank"]) < 2.
                        and abs(r["g"]-1.) < .04 and abs(r["Q"]) < .6 and abs(r["flaps"]-1.) < .005
                        and abs(m.path_angle(r)+a["path"]) < .2) for r in steady)):
        raise ValueError("No continuous matching descent")
    seq = steady+climb
    clock = flight_clock.compare(seq)
    if not clock["verified"] or any(not 0 < s["time"]-r["time"] <= .21 for r, s in pairwise(seq)):
        raise ValueError("Gap or invalid simulator timing")
    arm = offset_m(*case)
    for r in seq:
        if (not all(math.isfinite(r[k]) for k in ("pitch", "rpm", "fpm", "map_inhg", "governor_rpm",
                                                    "fuel_kg_s", "alt_ft", "throttle", "flaps"))
                or not (200 <= r["pa_ft"] < 2200 and r["elevation_m"] >= 60. and 14 < r["oat_c"] < 24
                        and 72 <= r["kias"] <= 106 and not (r["flaps"] > .51 and r["kias"] > 100)
                        and abs(r["bank"]) < 5 and -1500 <= r["fpm"] < 2500 and 0 <= r["wind_mps"] < .3
                        and abs(r["kg"]/t.KG-case[0]) < 10 and abs(r["cg_offset_m"]-arm) < .005
                        and abs(r["trim"]) < .003 and abs(r["mixture"]-1.) < .005 and r["rpm"] > 1000
                        and r["version"] == card["version"] and r["stalled"] < .12)
                or not all(r[k] == 1 for k in ("active", "running", "coupled", "lock", "prop_override",
                                               "throttle_override"))
                or any(r[k] for k in ("conflict", "warning", "paused", "servos", "path_override"))):
            raise ValueError("Unexpected conditions, ownership or configuration")
    flight = replay(entry, climb, a["ramp"])
    start = [r for r in steady if entry["time"]-r["time"] <= 6.]
    row = dict(case=case, path=a["path"], ramp=a["ramp"], pa=entry["pa_ft"], clock=clock,
               entry_rpm=median(r["rpm"] for r in start), entry_map=median(r["map_inhg"] for r in start),
               peak_rpm=max(r["rpm"] for r in climb), minimum_kias=min(r["kias"] for r in climb),
               loss_ft=entry["alt_ft"]-min(r["alt_ft"] for r in [entry]+climb),
               half_s=flight.half["time"]-entry["time"], clean_s=flight.clean["time"]-entry["time"],
               retracted_s=flight.retracted["time"]-entry["time"])
    if a["path"] == METER_PATH:
        if any(card["sample_refs"].get(k) != v for k, v in FLOW.items()):
            raise ValueError("Unexpected metering source")
        row["meter"] = meter_exit(steady, climb)
    return row


def review(cards, *, metering=False):
    missing = set(product(CASES, (METER_PATH,) if metering else HOLDS, RAMPS))
    results, versions = [], set()
    for card in cards:
        versions.add(tuple(card[k] for k in ("acf", "version", "script_sha256", "pilot_sha256", "segment_sha256")))
        row = score(card)
        key = (row["case"], row["path"], row["ramp"])
        if key not in missing:
            raise ValueError("Duplicate or unrecognized flight")
        missing.remove(key)
        results.append(row)
    if len(versions) != 1:
        raise ValueError("Missing or mixed trials")
    return dict(identity=versions.pop(), runs=results, missing=sorted(missing))


def main():
    if sys.argv[1:2] in (["review"], ["meter"]):
        result = review((json.loads(Path(s).read_bytes()) for s in sys.argv[2:]),
                        metering=sys.argv[1] == "meter")
        print(json.dumps(result, indent=2, allow_nan=False))
        return 2 if result["missing"] else 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--acf", required=True)
    p.add_argument("--weight", type=int, choices=tuple(dict(CASES)), required=True)
    p.add_argument("--path", type=int, choices=tuple(ENTRY), required=True)
    p.add_argument("--ramp", type=int, choices=RAMPS, required=True)
    a = p.parse_args()
    if not valid_trial(a.version, a.acf, a.path):
        p.error("Use a separate 1.38 or later Field trial")
    a.cg = dict(CASES)[a.weight]
    vars(a).update(ac.WARM)
    digest = lambda file: hashlib.sha256(Path(file).read_bytes()).hexdigest()
    log = dict(mode=a.mode, version=a.version, args=vars(a) | {"out": str(a.out)}, trace=[], sample_refs=REFS,
               request=t.request(a, dict(ktas=94.)), status="incomplete", script_sha256=digest(__file__),
               pilot_sha256=digest(m.__file__), segment_sha256=digest(ac.__file__))
    if a.path == METER_PATH:
        log["sample_refs"] = REFS | FLOW
    a.out.mkdir(parents=True)
    with (a.out/"reversal.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(a.port, timeout=40, workers=18) as api:
                m.run(api, a, log, exercise=fly)
            log["result"] = score(log)
            print("Power change verified", flush=True)
            return 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
