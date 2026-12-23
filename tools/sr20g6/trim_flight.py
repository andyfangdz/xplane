"""Fly the virtual trim rocker on final and in the established climb.

Keep the scored 40-second go-around between them unchanged. No physical
joystick or FFB interface. This card runs only on a hidden Field trial.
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
import time

import flight_clock
import go_gate
from maneuver_checks import offset_m
import maneuvers as m
from release import VERSION
import rigging_card as rig
import trial as t

COMMANDS = rig.MOTORS["pitch"][:2]
EXTRA = {k: rig.READS[k] for k in ("pitch_time", "amps_pitch", "fault_pitch", "open_pitch", "interruptions",
                                   "ready", "matched")}
CASES = {(weight, cg) for weight in (3150, 2600) for cg in ("fwd", "mid", "aft")}


def relaxed(stick, old_trim, new_trim):
    """Maintain the commanded elevator as electrical trim relieves pressure."""
    old = old_trim * (.68 if old_trim >= 0. else .70)
    new = new_trim * (.68 if new_trim >= 0. else .70)
    d = stick + (1.-abs(stick))*old
    return m.clamp((d-new)/(1.-new if d >= new else 1.+new), -.8, 1.)


def available(s):
    return (s["matched"] and s["ready"] and s["coupled"] and not s["conflict"]
            and not s["fault_pitch"] and not s["open_pitch"] and abs(s["trim"]) < .95
            and 5 < s["pitch_time"] <= 20.01 and 0 <= s["amps_pitch"] < 6.)


class Rocker:
    """Pilot button presses. No trim writes after initial test setup."""
    def __init__(self, api):
        self.api = api
        self.previous = None
        self.release_after = 0.
        self.started = None
        self.pulses = 0

    def update(self, pilot, s):
        if not available(s):
            raise RuntimeError("Unexpected trim circuit state")
        if self.previous is None:
            self.started = s["time"]
        else:
            if s["interruptions"] != self.previous["interruptions"]:
                raise RuntimeError("Electrical interruption")
            pilot.elevator = relaxed(pilot.elevator, self.previous["trim"], s["trim"])
        self.previous = s
        if time.monotonic() < self.release_after or s["amps_pitch"] > .1:
            return True
        if abs(pilot.elevator) < .007:
            return False
        # Wait for the correct detent, airspeed and a quiet pitch rate.
        final = s["phase"] == "approach"
        if (s["time"]-self.started < 2. or abs(s["Q"]) > 1.5
                or abs(s["kias"]-(80. if final else 96.)) > 2. or abs(s["flaps"]-int(final)) > .005):
            return True
        sign = 1 if pilot.elevator > 0. else -1
        # Use part of the current demand, then wait for the aircraft and
        # pilot response before another pulse. Command duration is wall time.
        seconds = m.clamp(.85*abs(pilot.elevator)*s["pitch_time"], .10, 1.5)
        if abs(s["trim"]+sign*seconds*1.4/s["pitch_time"]) >= .95 or self.pulses >= 40:
            raise RuntimeError("Excessive trim demand")
        s.update(pulse=sign, duration_s=seconds, stick_request=pilot.elevator)
        rig.send_trim(self, COMMANDS[0 if sign == 1 else 1], seconds)
        self.pulses += 1
        return True


def fly(api, log, args):
    if not all("sim/flight_controls/"+name in api.commands for name in COMMANDS):
        raise RuntimeError("Missing electric trim command")
    rocker = Rocker(api)
    try:
        m.go(api, log, args, rocker=rocker)
        # Begin the separate trim task only once the regular comparison
        # has ended. Neither button is pressed during the scored portion.
        start = log["trace"][-1]
        if start["flaps"] > .005 or start["fpm"] <= 0 or not 92 < start["kias"] < 100:
            raise RuntimeError("No established climb")
        pilot = m.Pilot(start["elevator"])
        loop = m.Loop(api, log, 70)
        loop.previous = start["time"]
        rocker = Rocker(api)
        since = None
        while True:
            s, dt = loop.next("retrim")
            if s["time"]-start["time"] > 50 or s["warning"] or s["stalled"] >= .12 or s["fpm"] <= 0.:
                raise RuntimeError("Climb interrupted or trim did not settle")
            pilot.speed(s, 96., dt, .1, damping=.12)
            moving = rocker.update(pilot, s)
            m.send(api, pitch=pilot.elevator, roll=pilot.bank(s, 0., dt), yaw=m.clamp(-.04*s["beta"], -.4, .4))
            good = (not moving and abs(s["elevator"]) < .01 and abs(s["kias"]-96.) < .8
                    and abs(s["g"]-1.) < .04 and abs(s["Q"]) < .6 and abs(s["bank"]) < 2.)
            since = (since or s["time"]) if good else None
            if since and s["time"]-since >= 6.:
                break
    finally:
        rig.wait_release(rocker)


def presses(rows):
    """Reject uncommanded motion. Measure motor rate inside the long pulses."""
    commanded = [i for i, s in enumerate(rows) if "pulse" in s]
    first = commanded[0] if commanded else len(rows)-1
    if any(abs(s["trim"]-rows[0]["trim"]) > .0005 for s in rows[:first+1]):
        raise ValueError("Movement before the first press")
    pulses = []
    for i, j in zip(commanded, [*commanded[1:], len(rows)-1]):
        start = rows[i]
        sign, seconds = start["pulse"], start["duration_s"]
        if (sign not in (-1, 1) or not .10 <= seconds <= 1.5 or sign*start["stick_request"] < .007
                or rows[j]["wall_s"]-start["wall_s"] < seconds+.32):
            raise ValueError("Invalid or overlapping trim commands")
        segment = rows[i:j+1]
        moving = []
        for a, b in pairwise(segment):
            delta = (b["trim"]-a["trim"])*sign
            if abs(delta) < .0001:
                continue
            if delta < 0 or b["wall_s"]-start["wall_s"] > seconds+.29 or delta > .025:
                raise ValueError("Reversal, late movement or trim step")
            moving.append(b)
        amps = max(r["amps_pitch"] for r in segment)
        if not moving or amps < .1:
            raise ValueError("No travel or no observed motor current")
        # Exclude the intervals containing the press and release.
        rate = None
        if len(moving) >= 6:
            mid = moving[1:-1]
            if any(r["amps_pitch"] < .1 for r in mid):
                raise ValueError("Motor load lost")
            rate = sign*(mid[-1]["trim"]-mid[0]["trim"])/(mid[-1]["time"]-mid[0]["time"])
        pulses.append(dict(direction=sign, button_s=seconds, start_s=start["time"]-rows[0]["time"],
                           delta=segment[-1]["trim"]-start["trim"], rate=rate, peak_a=amps))
    return pulses


def score(card):
    args = card["args"]
    case = args["weight"], args["cg"]
    if (not args["center_entry"] or not args["arrest_sink"] or not args["electric"]
            or args["version"] < 137 or card["version"] != args["version"]
            or args["acf"] != card["acf"] or case not in CASES or card.get("settings_before")):
        raise ValueError("Expected a separate electric trim flight")
    scoring = go_gate.score(card)
    parts = [(p, list(g)) for p, g in groupby(card["trace"], lambda r: r["phase"])]
    if [p for p, _ in parts] != ["entry", "approach", "go", "retrim"]:
        raise ValueError("Missing or interrupted flight phase")
    final, go, climb = [a for _, a in parts[1:]]
    rows = final+go+climb
    clock = flight_clock.compare(rows)
    arm = offset_m(*case)
    if (any(not 0 < y["time"]-x["time"] <= .21 for x, y in pairwise(rows))
            or any("pulse" in r for r in go) or abs(final[0]["trim"]-.16) > .001
            or abs(climb[0]["trim"]-go[-1]["trim"]) > .001
            or any(not available(r) or r["interruptions"] != rows[0]["interruptions"]
                   or not all(math.isfinite(r[k]) for k in ("time", "trim", "amps_pitch", "elevator", "throttle",
                           "bank", "Q", "kg", "cg_offset_m", "fpm", "g", "kias", "flaps", "stalled", "wind_mps"))
                   or abs(r["kg"]/t.KG-case[0]) > 6. or abs(r["cg_offset_m"]-arm) >= .005 or r["wind_mps"] > .3
                   or r["version"] != card["version"] or any(r[k] != 1 for k in
                     ("running", "lock", "active", "coupled", "throttle_override", "prop_override"))
                   or any(r[k] for k in ("paused", "conflict", "servos", "path_override")) for r in rows)):
        raise ValueError("Setup, ownership, continuity or timing changed")
    stable = [s for s in climb if climb[-1]["time"]-s["time"] <= 6.]
    if (stable[-1]["time"]-stable[0]["time"] < 5.79
            or any(abs(s["elevator"]) >= .01 or abs(s["kias"]-96) >= .8 or abs(s["bank"]) >= 2.
                   or abs(s["Q"]) >= .6 or abs(s["g"]-1.) >= .04 or abs(s["trim"]-stable[0]["trim"]) > .001
                   or s["amps_pitch"] > .1 for s in stable)
            or any(s["warning"] or s["stalled"] >= .12 or s["flaps"] > .005 or s["fpm"] <= 0
                   or s["throttle"] < .999 for s in climb)):
        raise ValueError("No sustained centered climb")
    down, up = presses(final), presses(climb)
    rates = [p["rate"] for p in down+up if p["rate"] is not None]
    failures = list(scoring["failures"])
    if not clock["verified"]:
        failures.append("simulator clock")
    if not rates:
        failures.append("no measurable sustained trim pulse")
    elif not all(2/23 <= rate <= 2/17 for rate in rates):
        failures.append("electric pitch rate")
    return dict(case=case, go=scoring, clock=clock, failures=failures, final=down, climb=up,
                end_stick=stable[-1]["elevator"], end_trim=stable[-1]["trim"],
                start_stick=go[-1]["elevator"], min_climb=min(s["fpm"] for s in climb),
                climb_settle_s=stable[0]["time"]-go[-1]["time"],
                rate=median(rates) if rates else None,
                measured_pulses=len(rates), button_s=sum(x["button_s"] for x in down+up))


def evaluate(cards):
    flights, identities, seen, missing = [], set(), set(), set(CASES)
    for name, card in cards:
        identities.add(tuple(card[k] for k in ("acf", "version", "script_sha256", "pilot_sha256")))
        trace = tuple((r["time"], r["trim"], r["elevator"]) for r in card["trace"])
        if trace in seen:
            raise ValueError("Duplicate flight")
        seen.add(trace)
        s = score(card)
        missing.discard(s["case"])
        flights.append(dict(name=name, **s))
    if len(identities) != 1:
        raise ValueError("Missing or mixed aircraft or pilots")
    return dict(identity=identities.pop(), flights=flights, missing=sorted(missing),
                passed=not missing and not any(x["failures"] for x in flights))


def main():
    if sys.argv[1:2] == ["review"]:
        report = evaluate((str(d), json.loads((d/"rocker.json").read_bytes())) for d in map(Path, sys.argv[2:]))
        print(json.dumps(report, indent=2, allow_nan=False))
        return 0 if report["passed"] else 2
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--weight", type=int, required=True)
    p.add_argument("--cg", required=True)
    a = p.parse_args()
    if (a.version < 137 or (a.weight, a.cg) not in CASES or not re.fullmatch(
            rf"Aircraft/SR20 G6 Field Trials/r{a.version}[a-z]/SR20_G6\.acf", a.acf)):
        p.error("Use a supported station setup on a separate 1.37+ trial")
    a.alt, a.lead, a.offset, a.climbing, a.baseline = 6000, 0., 790., False, False
    a.trim, a.mode, a.set, a.sample_delay = .16, "go", None, .005
    a.center_entry = a.staged = a.smooth_climb = a.arrest_sink = a.electric = True
    a.flaps, a.start_flaps, a.approach_power, a.hold_kias, a.hold_power = 50, 100, 33., False, False
    a.path_deg, a.ramp, a.seconds, a.kias, a.accel, a.damping = 3., 3., 40., 80., .8, .12
    request = t.request(a, dict(ktas=90.*1.08))
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    log = dict(mode="go", version=a.version, args=vars(a) | {"out": str(a.out)}, trace=[], request=request,
               sample_refs=m.REFS | m.GO_REFS | EXTRA | flight_clock.REFS | {"wash_nm": t.MOD+"wash_nm"},
               status="incomplete", script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               pilot_sha256=hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest())
    a.out.mkdir(parents=True)
    with (a.out/"rocker.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(a.port, timeout=40, workers=18) as api:
                m.run(api, a, log, exercise=fly)
            log["review"] = score(log)
            print(json.dumps(log["review"], allow_nan=False), flush=True)
            return 2 if log["review"]["failures"] else 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
