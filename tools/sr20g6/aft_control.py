"""Test simulated SR20 roll control at the aft elevator stop.

Separate diagnostics motivated by ACE-96-5. These use ordinary virtual
pilot commands only. They do not measure force or establish compliance.
"""
import argparse
import hashlib
from itertools import groupby, pairwise
import json
import math
from pathlib import Path
import re
import sys

from airframe import EMPTY_FS
import flight_clock
import limit_review
from maneuver_checks import check_setup, offset_m
import maneuvers as m
from release import VERSION
import trial as t
from turn_recovery import clear


def cases():
    for weight, cg, flaps in ((2600, "fwd", 100), (2400, "solo", 0), (2400, "solo", 50),
                              (2400, "solo", 100), (2500, "solo", 100), (2600, "pair", 100),
                              (2850, "pair", 100)):
        for direction in (-1, 1):
            yield weight, cg, flaps, 0., direction
    for power in (0., 1.):
        for cg in ("fwd", "aft"):
            for flaps in (0, 50, 100):
                yield 3150, cg, flaps, power, 0
        yield 2600, "aft", 100, power, 0


def identity(a):
    return tuple(a[k] for k in ("weight", "cg", "flaps", "power", "first"))


def check(r, a):
    cm = -.4 if a["flaps"] == 100 else -.25
    if (r["version"] != a["version"] or not all(math.isfinite(r[k]) for k in (
            "kcas", "kias", "alpha", "elevator", "elev_deg", "elev_right_deg", "tail_stalled", "aileron",
            "ail_l", "ail_r", "rudder", "stalled", "P", "Q", "R", "beta", "g", "fpm", "bank", "shaft_w",
            "throttle", "alt_ft", "warning")) or not all(r[k] == 1 for k in (
            "running", "lock", "active", "coupled", "prop_override", "throttle_override"))
            or any(r[k] for k in ("paused", "conflict", "servos", "path_override"))
            or not (abs(r["kg"]/t.KG-a["weight"]) < 10
                    and abs(r["cg_offset_m"]-offset_m(a["weight"], a["cg"])) < .005
                    and abs(r["flaps"]-a["flaps"]/100) < .005 and abs(r["trim"]-.16) < .002
                    and r["wind_mps"] < .5 and abs(r["elev_deg"]-r["elev_right_deg"]) < .1
                    and abs(r["flap_cm"]-cm) < .0001)):
        raise ValueError("Aircraft state, configuration, power coupling or controls changed")


def full(s):
    return s["elevator"] >= .999 and all(abs(s[k]+25.) <= .05 for k in ("elev_deg", "elev_right_deg"))


def protected(s):
    """Stop this exercise early, unload, and retain it as a failed run."""
    return (abs(s["bank"]) > 25. or abs(s["beta"]) > 12. or s["fpm"] < -3500
            or abs(s["P"]) > 45 or abs(s["R"]) > 30 or s["pa_ft"] < 4000
            or abs(s["pitch"]) > 28 or s["g"] < .25 or s["g"] > 2.5)


def follow(s, target, dt, limit=.50):
    """Bank tracking with rate damping and bounded pilot effort."""
    phi = math.radians(s["bank"])
    rate = s["P"] + math.tan(math.radians(s["pitch"]))*(s["Q"]*math.sin(phi) + s["R"]*math.cos(phi))
    roll = m.clamp(.050*(target-s["bank"]) - .020*rate, -limit, limit)
    roll = m.clamp(roll, s["aileron"]-dt, s["aileron"]+dt)
    return roll, m.clamp(-.06*s["beta"]+.10*roll, -.4, .4)


class Task:
    """Feed the same measured states to this pilot during capture and replay."""
    def __init__(self, event, direction, start, full_roll=False):
        if type(full_roll) is not bool or (full_roll and not direction):
            raise ValueError("Extra aileron travel is only for the crossover")
        self.limit = 1. if full_roll else .5
        self.first, self.phase = direction, ("out" if event == "elevator_limit" else "hold")
        self.start = start
        self.crossed = None
        self.full_since = None
        self.failure = None
        if bool(direction) != (self.phase == "out"):
            self.failure = "unexpected endpoint"

    def step(self, s, dt):
        if self.failure or protected(s):
            self.failure = self.failure or "early unload"
            return None
        if self.phase == "hold":
            if s["time"] > self.start+.25 and not full(s):
                self.failure = "lost elevator stop"
                return None
            if full(s) and self.full_since is None:
                self.full_since = s["time"]
            if self.full_since is not None and s["time"]-self.full_since >= 2.:
                return None
            target = 0.
        else:
            if not full(s):
                self.failure = "lost elevator stop"
                return None
            direction = self.first if self.phase == "out" else -self.first
            previous = self.start if self.phase == "out" else self.crossed
            if s["time"]-previous > 7.:
                self.failure = "bank not reached"
                return None
            if direction*s["bank"] >= 15.:
                if self.phase == "across":
                    return None
                self.crossed = s["time"]
                self.phase = "across"
                direction = -self.first
            target = direction*17.
        return follow(s, target, dt, self.limit)


def fly(api, log, args):
    a = log["args"]
    loop, pilot = m.Loop(api, log, 155), m.Pilot(.1)
    speed = m.ENTRY[args.flaps]
    m.stabilize(api, log, loop, pilot, speed)
    m.send(api, throttle=args.power)
    stop = start = None
    while True:
        s, dt = loop.next("approach")
        check(s, a)
        start = start or s["time"]
        elapsed = s["time"]-start
        if elapsed > 70.:
            raise RuntimeError("No endpoint")
        if m.broke(s, 1., 0.) or (elapsed > 3 and s["elevator"] >= .999 and s["stalled"] >= .12 and s["fpm"] < -800):
            log["break"] = s
            endpoint = "break"
            break
        stop = (stop or s) if m.at_aft_stop(s) else None
        if stop and s["time"]-stop["time"] >= 5.:
            log["at_stop"], log["stop_end"] = stop, s
            endpoint = "elevator_limit"
            break
        roll, yaw = m.track_turn(pilot, s, 0., dt)
        m.send(api, pitch=pilot.speed(s, speed-elapsed, dt, rate=-1.), roll=roll, yaw=yaw)
    task = Task(endpoint, args.first, s["time"], args.full_roll)
    while (inputs := task.step(s, dt)) is not None:
        m.send(api, pitch=1., roll=inputs[0], yaw=inputs[1])
        s, dt = loop.next(task.phase)
        check(s, a)
    recover(api, log, loop, s, speed)


def release_axis(args, pitch):
    """Compare retaining 20% back input with a neutral input at the same trim."""
    if args.get("neutral_unload"):
        if args["first"] or args["power"] != 1. or args.get("full_roll"):
            raise ValueError("Neutral unload diagnostic requires a powered hold")
        return 0.
    return m.clamp(pitch-.6, -.4, .2)


def recover(api, log, loop, s, speed, pitch_limit=1.):
    """Unload at fixed power and wait for two seconds of stable recovery."""
    a = log["args"]
    release, clear_start = s, None
    pilot = m.Pilot(release_axis(a, s["elevator"]))
    m.send(api, pitch=pilot.elevator, roll=0., yaw=0.)
    while True:
        s, dt = loop.next("recovery")
        check(s, a)
        if s["time"] - release["time"] > 30:
            raise RuntimeError("No sustained recovery")
        attached = s["stalled"] < .03 and s["alpha"] < release["alpha"]-3.
        if attached:
            log.setdefault("attached", s)
        if "attached" in log:
            pilot.climb_speed(s, speed, dt)
            pilot.elevator = min(pitch_limit, pilot.elevator)
            if s["alpha"] > release["alpha"]-2.:
                pilot.elevator = max(-.4, pilot.elevator-.5*dt)
        clear_start = (clear_start or s["time"]) if "attached" in log and clear(s) else None
        if clear_start and s["time"]-clear_start >= 2.:
            break
        roll = pilot.bank(s, 0., dt, .055) if "attached" in log else 0.
        m.send(api, pitch=pilot.elevator, roll=roll, yaw=m.clamp(-.05*s["beta"], -.5, .5))


def verify_unload(args, release, recovery):
    """Check every applied input up to and including the first reattached sample."""
    pitch, yaw = release_axis(args, release["elevator"]), 0.
    for s in recovery:
        if not (abs(s["elevator"] - pitch) <= .002 and abs(s["aileron"]) <= .002
                and abs(s["rudder"] - yaw) <= .002):
            raise ValueError("Unexpected unload")
        if s["stalled"] < .03 and s["alpha"] < release["alpha"]-3.:
            return s
        yaw = m.clamp(-.05*s["beta"], -.5, .5)
    raise ValueError("No reattachment")


def replay(endpoint, first, approach, held, full_roll=False):
    end = approach[-1]
    task = Task(endpoint, first, end["time"], full_roll)
    previous = approach[-2]
    for before, after in zip([end, *held], [*held, None]):
        dt = min(.15, before["time"] - previous["time"])
        command = task.step(before, dt)
        if after is None:
            if command is not None:
                raise ValueError("Early end of full-aft segment")
            break
        if (not command or after["phase"] != task.phase or
                abs(after["aileron"]-command[0]) > .002 or abs(after["rudder"]-command[1]) > .002):
            raise ValueError("Lateral task or control input differs from replay")
        previous = before
    return task


def score(card):
    a = card["args"]
    key = identity(a)
    if (key not in set(cases()) or a["set"] or card.get("settings_before")
            or not a["limit_study"] or a["version"] < 137
            or a["version"] != card["version"] or a["acf"] != card["acf"] or card["status"] != "diagnostic_only"):
        raise ValueError("Unexpected exercise")
    check_setup(card)
    parts = [(p, list(rows)) for p, rows in groupby(card["trace"], lambda r: r["phase"])]
    names = [p for p, rows in parts]
    if names[:2] != ["entry", "approach"] or names[-1] != "recovery" or len(parts[1][1]) < 50:
        raise ValueError("Incomplete exercise")
    entry, approach, recovery = parts[0][1][-1], parts[1][1], parts[-1][1]
    held = [r for _, rows in parts[2:-1] for r in rows]
    rows = approach + held + recovery
    if (entry != card["entries"][-1] or abs(entry["bank"]) >= 2. or abs(entry["beta"]) >= 2.
            or abs(entry["kias"]-m.ENTRY[a["flaps"]]) >= 2. or abs(entry["fpm"]) >= 300
            or any(not 0 < b["time"]-s["time"] <= .21 for s, b in pairwise([entry, *rows]))
            or any(abs(r["throttle"]-a["power"]) > .002 for r in rows[1:])):
        raise ValueError("Entry, power or timing invalid")
    for r in rows:
        check(r, a)
    endpoint = limit_review.event(card, approach)
    task = replay(endpoint, a["first"], approach, held, a.get("full_roll", False))
    end = approach[-1]
    release = held[-1] if held else end
    attached = verify_unload(a, release, recovery)
    if card.get("attached") != attached:
        raise ValueError("No verified reattachment after unload")
    since = None
    for s in recovery:
        since = (since or s["time"]) if s["time"] >= attached["time"] and clear(s) else None
    if since is None or recovery[-1]["time"]-since < 2.:
        raise ValueError("Recovery not sustained")
    clock = flight_clock.compare(rows)
    failures = [task.failure] if task.failure else []
    peak = max(abs(s["bank"]) for s in [end, *held])
    track = max(abs(s["bank"]) for s in approach)
    elapsed = recovery[-1]["time"]-release["time"]
    rate = (approach[0]["kias"]-end["kias"])/(end["time"]-approach[0]["time"])
    # A full-up stop with attached flow is distinct from a nose drop.
    # Keep the commanded response beyond the endpoint out of onset scoring.
    if any(not full(s) for s in held):
        failures.append("incomplete full-up travel")
    if not clock["verified"]:
        failures.append("simulator clock")
    if track > 3.:
        failures.append("entry bank")
    if not .1 <= rate <= 1.5:
        failures.append("rate")
    if not any(s["warning"] for s in approach):
        failures.append("no warning")
    if endpoint == "break" and peak > 15.:
        failures.append("bank departure")
    recovery_peak = max(recovery, key=lambda s: abs(s["bank"]))
    if abs(recovery_peak["bank"]) > 30.:
        failures.append("recovery roll")
    if elapsed > 15.:
        failures.append("recovery time")
    if any(s["stalled"] >= .12 for s in recovery if s["time"] > attached["time"]):
        failures.append("renewed separation")
    return dict(case=key, endpoint=endpoint, failures=failures, clock=clock,
                fs_in=EMPTY_FS+end["cg_offset_m"]/.0254, rate=rate, kias=end["kias"],
                shaft_pct=end["shaft_w"]*100/(215*745.7), approach_bank_deg=track,
                q_endpoint=end["Q"], g_endpoint=end["g"], pitch_endpoint=end["pitch"],
                bank_deg=peak, min_q=min(r["Q"] for r in [end, *held]),
                peak_beta=max(abs(r["beta"]) for r in [end, *held]),
                peak_aileron=max(abs(r["aileron"]) for r in [end, *held]),
                min_ail_l=min(r["ail_l"] for r in [end, *held]),
                max_ail_l=max(r["ail_l"] for r in [end, *held]),
                tail=max(r["tail_stalled"] for r in rows),
                wing=max(r["stalled"] for r in [end, *held]), release_bank=release["bank"],
                release_roll_dps=release["P"], unload_axis=recovery[0]["elevator"],
                recovery_peak_bank_deg=recovery_peak["bank"],
                recovery_peak_s=recovery_peak["time"]-release["time"],
                warning_held=all(s["warning"] for s in held),
                hold_s=release["time"]-(task.full_since or end["time"]),
                first_15_s=task.crossed-end["time"] if task.crossed else None,
                reversal_s=release["time"]-task.crossed if task.crossed and not task.failure else None,
                attached_s=attached["time"]-release["time"], clear_s=elapsed, end_fpm=recovery[-1]["fpm"],
                loss_ft=max(0., end["alt_ft"] - min(r["alt_ft"] for r in [*held, *recovery])))


def evaluate(cards):
    runs, remaining, seen, signatures = [], set(cases()), set(), set()
    mode = None
    for name, card in cards:
        settings = tuple(card["args"].get(k, False) for k in ("full_roll", "neutral_unload"))
        if mode is not None and mode != settings:
            raise ValueError("Cannot combine pilot settings")
        mode = settings
        signatures.add(tuple(card[k] for k in ("acf", "version", "pilot_sha256", "script_sha256")))
        trace = tuple((s["time"], s["kias"], s["bank"], s["elevator"]) for s in card["trace"])
        if trace in seen:
            raise ValueError("Repeated recording")
        seen.add(trace)
        result = score(card)
        remaining.discard(result["case"])
        runs.append(dict(name=name, **result))
    if len(signatures) != 1:
        raise ValueError("No recordings or incompatible trials")
    full, neutral = mode
    if full:
        remaining = {k for k in remaining if k[-1]}
    if neutral:
        remaining = {k for k in remaining if not k[-1] and k[-2] == 1.}
    return dict(identity=signatures.pop(), full_roll=full, neutral_unload=neutral,
                runs=runs, missing=sorted(remaining),
                passed=not remaining and not any(x["failures"] for x in runs))


def main():
    if sys.argv[1:2] == ["review"]:
        report = evaluate((str(d), json.loads((d/"aft.json").read_bytes())) for d in map(Path, sys.argv[2:]))
        print(json.dumps(report, indent=2, allow_nan=False))
        return 0 if report["passed"] else 2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", required=True)
    parser.add_argument("--weight", type=int, required=True)
    parser.add_argument("--cg", required=True)
    parser.add_argument("--flaps", type=int, required=True)
    parser.add_argument("--power", type=float, required=True)
    parser.add_argument("--first", type=int, choices=(-1, 0, 1), required=True,
                        help="First bank direction, or zero for the level hold")
    parser.add_argument("--full-roll", action="store_true",
                        help="Separate crossover comparison with full aileron travel available")
    parser.add_argument("--neutral-unload", action="store_true",
                        help="Return the pitch input to neutral after the separate full-power hold")
    a = parser.parse_args()
    if a.neutral_unload and (a.first or a.power != 1.):
        parser.error("Neutral unload requires a powered hold")
    if a.full_roll and not a.first:
        parser.error("Full roll comparison requires a bank direction")
    if (identity(vars(a)) not in set(cases()) or a.version < 137 or not re.fullmatch(
            rf"Aircraft/SR20 G6 Field Trials/r{a.version}[a-z]/SR20_G6\.acf", a.acf)):
        parser.error("Select a scheduled case on a separate 1.37+ trial")
    a.alt, a.lead, a.offset, a.climbing, a.baseline = 6000, 0., 790., False, False
    a.trim, a.mode, a.set, a.limit_study, a.sample_delay = .16, "aft", None, True, .005
    request = t.request(a, dict(ktas=(m.ENTRY[a.flaps]+10)*1.08))
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    log = dict(version=a.version, args=vars(a) | {"out": str(a.out)}, trace=[], request=request,
               sample_refs=m.REFS | m.GO_REFS | flight_clock.REFS, status="incomplete",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               pilot_sha256=hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest())
    a.out.mkdir(parents=True)
    with (a.out/"aft.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(a.port, timeout=40, workers=18) as api:
                m.run(api, a, log, exercise=fly)
            log["summary"] = score(log)
            print(json.dumps(log["summary"], allow_nan=False), flush=True)
            return 2 if log["summary"]["failures"] else 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
