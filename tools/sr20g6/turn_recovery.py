"""Simulator diagnostic. Recover promptly from a turning stall at unchanged lever.

Separate from the delayed, neutral-axes stress tests. Keep every measurement,
including the power actually delivered. This is not a certification test.
"""
import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys

import flight_clock
import maneuvers as m
from maneuver_checks import check_setup, offset_m
from release import VERSION
import trial as t

# One ball diameter on the Field standby display. This is an indicated
# displacement, distinct from aerodynamic sideslip and actual pedal input.
BALL_DEG = 3.
PEDAL_REFS = dict(slip_deg="sim/cockpit2/gauges/indicators/slip_deg",
                  slip_ratio="sim/flightmodel/misc/slip")


def cases(pedals=False):
    if pedals:
        for power in (0., 1.):
            for flaps in (0, 100):
                for pedal in (0, -1, 1):
                    for bank in (-30, 30):
                        yield "aft", flaps, power, bank, pedal
        return
    for cg in ("aft", "fwd"):
        for flaps, lever in ((0, .75), (0, 1.), (50, 1.), (100, 1.), (0, 0.), (50, 0.), (100, 0.)):
            for bank in (-30, 30):
                yield cg, flaps, lever, bank


def check(s, a):
    if (not all(math.isfinite(s[k]) for k in ("time", "bank", "pitch", "alpha", "stalled", "kias", "kcas",
            "fpm", "alt_ft", "Q", "P", "g", "beta", "elevator", "aileron", "rudder", "shaft_w", "throttle"))
            or any(s[k] for k in ("paused", "servos", "path_override", "conflict"))
            or not all(s[k] == 1 for k in ("running", "lock", "active", "coupled", "prop_override", "throttle_override"))
            or s["version"] != a["version"] or not (s["wind_mps"] < .5 and abs(s["flaps"]-a["flaps"]/100) < .005
            and abs(s["trim"]-.16) < .002 and abs(s["kg"]/t.KG-3150) < 10
            and abs(s["cg_offset_m"]-offset_m(3150, a["cg"])) < .005)):
        raise ValueError("Invalid aircraft, motion or configuration during turn")


def clear(s):
    # An idle-power, attached descent counts as a recovery here. No added power.
    return (not s["warning"] and s["stalled"] < .03 and abs(s["bank"]) < 5.
            and abs(s["P"]) < 5. and abs(s["Q"]) < 3. and abs(s["beta"]) < 4.
            and -2200 < s["fpm"] < 2100)


def broken(s, a):
    return (m.broke(s, 1/math.cos(math.radians(a["bank"])), a["bank"])
            or (s["elevator"] >= .999 and s["stalled"] >= .12 and s["fpm"] < -800))


def pedal_limit(a):
    return .15 if a.get("small_offset") else .5


def pedal_reached(s, direction, limit):
    return abs(s["slip_deg"]) >= BALL_DEG or direction*s["rudder"] >= limit-.001


def pedal_entry(api, log, loop, pilot, target):
    """Freeze the virtual rudder before the bleed, including a neutral comparison."""
    a = log["args"]
    direction = a["pedal"]
    limit = pedal_limit(a)
    start = log["entries"][-1]["time"]
    m.send(api, yaw=0.)
    while True:
        s, dt = loop.next("pedal")
        check(s, a)
        if (s["time"]-start > 5 or abs(s["bank"]-a["bank"]) > 6 or s["warning"]
                or abs(s["kias"]-target) > 3 or abs(s["beta"]) > 14):
            raise RuntimeError("Unstable pedal setup")
        if not direction or pedal_reached(s, direction, limit):
            return s["rudder"]
        roll, _ = m.track_turn(pilot, s, a["bank"], dt)
        m.send(api, pitch=pilot.level(s, dt), throttle=pilot.power(s, target, dt),
               roll=roll, yaw=direction*min(limit, .15*(s["time"]-start)))


def fly(api, log, args):
    a = log["args"]
    loop, pilot = m.Loop(api, log, 155), m.Pilot(.1)
    target = m.stall_entry_kias(args.flaps, args.bank, None)
    m.stabilize(api, log, loop, pilot, target, args.bank)
    pedal = pedal_entry(api, log, loop, pilot, target) if a.get("pedal") is not None else None
    m.send(api, throttle=args.power)
    start = None
    while True:
        s, dt = loop.next("approach")
        check(s, a)
        start = start or s["time"]
        if broken(s, a):
            break
        if s["time"]-start > 70:
            raise RuntimeError("No aerodynamic break")
        roll, yaw = m.track_turn(pilot, s, args.bank, dt, limit=1. if a.get("full_aileron") else .8)
        m.send(api, pitch=pilot.speed(s, target-.9*(s["time"]-start), dt, rate=-.9),
               roll=roll, yaw=yaw if pedal is None else pedal)
    log["break"] = s
    brk = s
    pilot = m.Pilot(m.clamp(s["elevator"]-.6, -.4, .2))
    m.send(api, pitch=pilot.elevator, roll=0., yaw=0.)
    since = None
    while True:
        s, dt = loop.next("recovery")
        check(s, a)
        if s["time"]-brk["time"] > 30:
            raise RuntimeError("No sustained wings-level recovery")
        if "released" not in log and s["stalled"] < .03 and s["alpha"] < brk["alpha"]-3.:
            log["released"] = s
        if "released" in log:
            pilot.climb_speed(s, target, dt)
            if s["alpha"] > brk["alpha"]-2.:
                pilot.elevator = max(-.4, pilot.elevator-.5*dt)
        roll = pilot.bank(s, 0., dt, .055) if "released" in log else 0.
        m.send(api, pitch=pilot.elevator, roll=roll, yaw=m.clamp(-.05*s["beta"], -.5, .5))
        since = (since or s["time"]) if "released" in log and clear(s) else None
        if since and s["time"]-since >= 2.:
            return


def pedal_score(a, entry, ramp, approach):
    limit = pedal_limit(a)
    direction = a["pedal"]
    held = ramp[-1]["rudder"]
    rows = [entry[-1], *ramp, *approach]
    if (not 0 <= held*direction <= limit+.001 or abs(ramp[0]["rudder"]) > .002
            or any(not 0 < b["time"]-r["time"] <= .21 for r, b in zip(rows, rows[1:]))
            or any(not math.isfinite(s[k]) for k in PEDAL_REFS for s in rows)
            or any(abs(s["rudder"]-held) > .002 for s in approach)):
        raise ValueError("Invalid pedal hold")
    if not direction:
        if len(ramp) != 1 or abs(held) > .002:
            raise ValueError("Unexpected neutral pedal input")
    elif (direction*held <= 0 or not pedal_reached(ramp[-1], direction, limit)
          or any(pedal_reached(s, direction, limit) for s in ramp[:-1])
          or any(abs(y["rudder"]-direction*min(limit, .15*(x["time"]-rows[0]["time"]))) > .002
                 for x, y in zip(ramp, ramp[1:]))):
        raise ValueError("Incorrect rudder acquisition")
    for s in ramp:
        check(s, a)
    peak = max(approach, key=lambda s: abs(s["bank"]-a["bank"]))
    return dict(rudder=held, pedal_limit=limit,
                peak_before_break_s=approach[-1]["time"]-peak["time"],
                slip_at_freeze=ramp[-1]["slip_deg"], slip_at_break=approach[-1]["slip_deg"],
                beta_at_break=approach[-1]["beta"], peak_beta=max(abs(s["beta"]) for s in approach),
                opposed_fraction=sum(held*r["aileron"] < 0 for r in approach)/len(approach))


def audit_aileron(entry, approach, a, ramp=()):
    """Replay the pilot against the previous frame and retain the whole entry error."""
    pilot = m.Pilot()
    target = a["bank"]
    full = bool(a.get("full_aileron"))
    limit = 1. if full else .8
    for s, b in zip(entry, entry[1:]):
        pilot.bank(b, target, min(.15, b["time"]-s["time"]))
    prev = entry[-1]
    # Acquisition uses the same 80% limit in both groups. The last
    # acquisition sample freezes yaw without another bank command.
    for s, b in zip(ramp, ramp[1:]):
        v, _ = m.track_turn(pilot, s, target, min(.15, s["time"]-prev["time"]))
        if abs(b["aileron"]-v) > .002:
            raise ValueError("Recorded aileron differs during pedal acquisition")
        prev = s
    if ramp:
        prev = ramp[-1]
    saturated_s = 0.
    for s, b in zip(approach, approach[1:]):
        v, _ = m.track_turn(pilot, s, target, min(.15, s["time"]-prev["time"]), limit=limit)
        if abs(b["aileron"] - v) > .002:
            raise ValueError("Recorded aileron differs from pilot output")
        if abs(v) >= limit - .001:
            saturated_s += b["time"]-s["time"]
        prev = s
    onset = next((s for s in approach if s["stalled"] >= .12), None)
    if onset is None:
        raise ValueError("No separation before recovery")
    def lead(test):
        return next((approach[-1]["time"] - s["time"] for s in approach if test(s)), None)

    return dict(full_aileron=full, saturated_s=saturated_s,
                first_limit_s=lead(lambda s: abs(s["aileron"]) >= limit - .001),
                first_excess_s=lead(lambda s: abs(s["bank"]-target) > 3.),
                peak_aileron=max(abs(s["aileron"]) for s in approach),
                separated_s=approach[-1]["time"]-onset["time"],
                track_to_separation=max(abs(s["bank"]-target) for s in approach if s["time"] <= onset["time"]))


def score(log):
    a = log["args"]
    check_setup(log)
    case = tuple(a[k] for k in ("cg", "flaps", "power", "bank"))
    pedals = a.get("pedal") is not None
    if a.get("small_offset") and not pedals:
        raise ValueError("A reduced offset requires a fixed-pedal test")
    if a.get("full_aileron") and "running_s" not in log.get("sample_refs", {}):
        raise ValueError("Full aileron comparison requires a timed approach")
    if pedals:
        case += (a["pedal"],)
    if (case not in set(cases(pedals)) or a["set"] or a["weight"] != 3150 or a["version"] != log["version"]
            or a["acf"] != log["acf"] or log["status"] != "observation_pending_log_review"):
        raise ValueError("Unexpected turning stall exercise")
    phases = [(k, list(group)) for k, group in itertools.groupby(log["trace"], lambda r: r["phase"])]
    if [x[0] for x in phases] != ["entry", *(["pedal"] if pedals else []), "approach", "recovery"]:
        raise ValueError("Incomplete prompt recovery")
    entry, approach, recovery = phases[0][1], phases[-2][1], phases[-1][1]
    extra = pedal_score(a, entry, phases[1][1], approach) if pedals else {}
    rows = approach+recovery
    brk, first, end = approach[-1], recovery[0], recovery[-1]
    bank, sign = a["bank"], 1 if a["bank"] > 0 else -1
    target = m.stall_entry_kias(a["flaps"], bank, None)
    if (entry[-1] != log["entries"][-1] or abs(entry[-1]["bank"]-bank) >= 2
            or abs(entry[-1]["kias"]-target) >= 2 or abs(entry[-1]["beta"]) >= 2
            or abs(entry[-1]["fpm"]) >= 300 or len(approach) < 50
            or brk != log["break"] or not broken(brk, a) or any(broken(r, a) for r in approach[:-1])
            or any(not 0 < b["time"]-r["time"] <= .21 for r, b in zip(rows, rows[1:]))):
        raise ValueError("Unstable entry, late detection or discontinuous trace")
    for r in rows:
        check(r, a)
    if (any(abs(r["throttle"]-a["power"]) >= .002 for r in rows[1:])
            or abs(first["elevator"]-m.clamp(brk["elevator"]-.6, -.4, .2)) >= .002
            or abs(first["aileron"]) >= .002 or abs(first["rudder"]) >= .002):
        raise ValueError("Changed power or delayed unload")
    released = next((r for r in recovery if r["stalled"] < .03 and r["alpha"] < brk["alpha"]-3.), None)
    if released is None or released != log["released"]:
        raise ValueError("No verified reattachment")
    since = None
    for r in recovery:
        since = (since or r["time"]) if r["time"] >= released["time"] and clear(r) else None
    if since is None or end["time"]-since < 2.:
        raise ValueError("Did not keep wings level and clear for two seconds")
    into, away = (max(0., max(side*r["bank"] for r in [brk, *recovery])) for side in (sign, -sign))
    tracking = max(abs(r["bank"]-bank) for r in approach)
    rate = (approach[0]["kias"]-brk["kias"])/(brk["time"]-approach[0]["time"])
    elapsed = end["time"]-brk["time"]
    returned = any(r["stalled"] >= .12 for r in recovery if r["time"] > released["time"])
    power = 100*brk["shaft_w"]/(215*745.7)
    failures = [name for name, miss in (
        ("bank tracking", tracking > 3.), ("roll", into > 60. or away > 30.),
        ("rate", not .1 <= rate <= 1.), ("time", elapsed > 15.), ("renewed separation", returned)
    ) if miss]
    if "running_s" in log.get("sample_refs", {}):
        extra.update(audit_aileron(entry, approach, a, phases[1][1] if pedals else ()))
        extra["clock"] = flight_clock.compare(rows)
        if not extra["clock"]["verified"]:
            failures.append("simulator clock")
    return dict(case=case, shaft_pct=power, kias=brk["kias"], kcas=brk["kcas"], rate=rate, bank=brk["bank"],
                peak_track_error=tracking, into=into, opposite=away, unload_s=first["time"]-brk["time"],
                attached_s=released["time"]-brk["time"], clear_s=elapsed, end_fpm=end["fpm"],
                loss_ft=max(0., brk["alt_ft"]-min(r["alt_ft"] for r in recovery)), failures=failures, **extra)


def evaluate(cards, pedals=False):
    identity, seen, results, missing = None, set(), [], set(cases(pedals))
    for name, log in cards:
        if (log["args"].get("pedal") is not None) != pedals:
            raise ValueError("Separate fixed-pedal and coordinated diagnostics")
        current = (log["acf"], log["version"], log["script_sha256"], log["pilot_sha256"],
                   bool(log["args"].get("full_aileron")), pedal_limit(log["args"]) if pedals else None)
        identity = identity or current
        signature = tuple((r["time"], r["kias"], r["bank"], r["kg"], r["throttle"])
                          for r in log["trace"] if r["phase"] != "entry")
        if identity != current or signature in seen:
            raise ValueError("Mixed trials or repeated turn trace")
        seen.add(signature)
        result = score(log)
        missing.discard(result["case"])
        results.append(dict(name=name, **result))
    return dict(identity=identity, runs=results, missing=sorted(missing),
                passed=not missing and not any(r["failures"] for r in results))


def main():
    if sys.argv[1:2] in (["review"], ["pedals"]):
        report = evaluate(((str(p), json.loads((p/"turn.json").read_bytes())) for p in map(Path, sys.argv[2:])),
                          pedals=sys.argv[1] == "pedals")
        print(json.dumps(report, indent=2, allow_nan=False))
        raise SystemExit(int(not report["passed"]))
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--acf", required=True)
    p.add_argument("--cg", choices=("fwd", "aft"), required=True)
    p.add_argument("--flaps", type=int, required=True)
    p.add_argument("--power", type=float, required=True)
    p.add_argument("--bank", type=int, required=True)
    p.add_argument("--pedal", type=int, choices=(-1, 0, 1), help="Separate fixed rudder diagnostic")
    p.add_argument("--small-offset", action="store_true",
                   help="Use 15%% travel for the fixed pedal series instead of 50%%")
    p.add_argument("--full-aileron", action="store_true",
                   help="Allow full aileron travel at the same gains after entry and pedal acquisition")
    a = p.parse_args()
    if a.small_offset and a.pedal is None:
        p.error("Select a fixed pedal for the 15% comparison")
    case = (a.cg, a.flaps, a.power, a.bank) + (() if a.pedal is None else (a.pedal,))
    if (case not in set(cases(a.pedal is not None)) or a.version < 137
            or not a.acf.startswith("Aircraft/SR20 G6 Field Trials/") or ".." in a.acf or "\\" in a.acf
            or not a.acf.endswith("/SR20_G6.acf")):
        p.error("Select a prompt turn configuration on a separate 1.37+ trial")
    a.alt, a.lead, a.offset, a.climbing, a.baseline = 6000, 0., 790., False, False
    a.weight, a.trim, a.set, a.mode, a.sample_delay = 3150, .16, None, "prompt", .005
    request = t.request(a, dict(ktas=(m.ENTRY[a.flaps]+10)*1.08))
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    log = dict(version=a.version, args=vars(a) | {"out": str(a.out)}, trace=[], request=request,
               sample_refs=m.REFS | m.GO_REFS | flight_clock.REFS, status="incomplete",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               pilot_sha256=hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest())
    if a.pedal is not None:
        log["sample_refs"].update(PEDAL_REFS)
    a.out.mkdir(parents=True)
    with (a.out/"turn.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(a.port, timeout=40, workers=18) as api:
                m.run(api, a, log, exercise=fly)
            log["summary"] = score(log)
            print(json.dumps(log["summary"]), flush=True)
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1)


if __name__ == "__main__":
    main()
