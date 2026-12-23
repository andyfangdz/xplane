"""Compare direct X-Plane travel with a predicted unit-axis TelemFFB limit.

Simulator inputs only. No hardware connection, profile writes, or claim
about actual stick travel. Keep these diagnostics out of the stall gate.
"""
import argparse
import hashlib
from itertools import groupby, pairwise
import json
from pathlib import Path
import re
import sys

import aft_control as aft
import flight_clock
from forces.telemffb_profile import pitch_offset
import maneuvers as m
from maneuver_checks import check_setup
from release import VERSION
import rigging_card as rig
import stall_gate
import trial as t
from turn_recovery import clear

TRIM = .16
# At +0.16 the installed curve has an explicit point. Off-grid trims
# require interpolation and are not part of this comparison.
CAP = {"direct": 1., "profile": 1.-round(pitch_offset(TRIM), 7)}


def cases():
    for w, cg, flap, power in (
            (2600, "fwd", 0, 0.), (2600, "fwd", 100, 0.), (3150, "fwd", 0, 0.),
            (3150, "fwd", 50, 0.), (3150, "fwd", 100, 0.), (2600, "aft", 100, 0.),
            (3150, "aft", 100, 0.), (3150, "aft", 100, 1.)):
        for mode in CAP:
            yield w, cg, flap, power, mode


def key(a):
    return tuple(a[k] for k in ("weight", "cg", "flaps", "power", "travel"))


class Endpoint:
    def __init__(self, mode):
        self.limit = CAP[mode]
        self.angle = rig.expected({"pitch": self.limit}, {"pitch": TRIM})[0]
        self.at_limit = None

    def step(self, s, elapsed):
        if not -1.001 <= s["elevator"] <= self.limit+.002:
            raise ValueError("Pitch command outside the selected axis range")
        reached = (abs(s["elevator"]-self.limit) <= .001
                   and all(abs(s[k]-self.angle) <= .05 for k in ("elev_deg", "elev_right_deg")))
        self.at_limit = (self.at_limit or s) if reached else None
        if aft.protected(s):
            return "early unload"
        if m.broke(s, 1., 0.):
            return "break"
        if reached and elapsed > 3. and s["stalled"] >= .12 and s["fpm"] < -800:
            return "separation and sink"
        if self.at_limit and s["time"]-self.at_limit["time"] >= 5.:
            return "travel limit"
        return None


def fly(api, log, args):
    loop, pilot = m.Loop(api, log, 155), m.Pilot(.1)
    speed = m.ENTRY[args.flaps]
    m.stabilize(api, log, loop, pilot, speed)
    m.send(api, throttle=args.power)
    stop, start = Endpoint(args.travel), None
    while True:
        s, dt = loop.next("approach")
        aft.check(s, log["args"])
        start = start or s["time"]
        elapsed = s["time"]-start
        if elapsed > 70.:
            raise RuntimeError("No endpoint")
        event = stop.step(s, elapsed)
        if event:
            log["endpoint"] = event
            break
        roll, yaw = m.track_turn(pilot, s, 0., dt)
        pitch = min(stop.limit, pilot.speed(s, speed-elapsed, dt, rate=-1.))
        m.send(api, pitch=pitch, roll=roll, yaw=yaw)
    aft.recover(api, log, loop, s, speed, stop.limit)


def score(card):
    a = card["args"]
    if (key(a) not in set(cases()) or a["trim"] != TRIM or a["set"] or card.get("settings_before")
            or a["mode"] != "grip" or not a["limit_study"] or a["version"] < 137
            or a["version"] != card["version"] or a["acf"] != card["acf"]
            or card["status"] != "diagnostic_only"):
        raise ValueError("Unrecognized travel comparison")
    check_setup(card)
    parts = [(p, list(g)) for p, g in groupby(card["trace"], lambda r: r["phase"])]
    if [p for p, _ in parts] != ["entry", "approach", "recovery"]:
        raise ValueError("Incomplete travel exercise")
    entry, rows, recovery = parts[0][1][-1], parts[1][1], parts[2][1]
    all_rows = rows+recovery
    if (entry != card["entries"][-1] or abs(entry["bank"]) >= 2 or abs(entry["beta"]) >= 2
            or abs(entry["kias"]-m.ENTRY[a["flaps"]]) >= 2 or abs(entry["fpm"]) >= 300
            or len(rows) < 50 or any(not 0 < b["time"]-s["time"] <= .21 for s, b in pairwise([entry, *all_rows]))
            or any(abs(s["throttle"]-a["power"]) > .002 for s in all_rows[1:])):
        raise ValueError("Invalid entry, timing or power")
    stop = Endpoint(a["travel"])
    for s in all_rows:
        aft.check(s, a)
        if s["elevator"] > stop.limit+.002:
            raise ValueError("Pitch exceeded test limit")
    end = rows[-1]
    for s in rows:
        elapsed = s["time"]-rows[0]["time"]
        event = stop.step(s, elapsed)
        if event:
            if s != end or event != card["endpoint"]:
                raise ValueError("Wrong endpoint")
            break
    else:
        raise ValueError("No endpoint")
    attached = aft.verify_unload(a, end, recovery)
    since = None
    if not attached or attached != card.get("attached"):
        raise ValueError("No reattachment")
    for s in recovery:
        since = (since or s["time"]) if s["time"] >= attached["time"] and clear(s) else None
    if not since or recovery[-1]["time"]-since < 2. or not flight_clock.compare(all_rows)["verified"]:
        raise ValueError("Missing recovery or clock verification")
    warning = next((s for s in rows if s["warning"]), None)
    return dict(case=key(a), endpoint=event, limit=stop.limit, predicted_deg=stop.angle,
                peak_axis=max(r["elevator"] for r in rows), most_up_deg=min(r["elev_deg"] for r in rows),
                warning_kias=warning["kias"] if warning else None, end_kias=end["kias"],
                min_kias=min(s["kias"] for s in rows), end_sink_fpm=-end["fpm"],
                separation=max(s["stalled"] for s in rows), max_bank=max(abs(s["bank"]) for s in rows),
                time_at_limit_s=end["time"]-stop.at_limit["time"] if stop.at_limit else 0.,
                clear_s=recovery[-1]["time"]-end["time"],
                loss_ft=max(0., end["alt_ft"]-min(s["alt_ft"] for s in recovery)))


def evaluate(cards):
    remaining = set(cases())
    identity, results, seen = None, [], set()
    for name, card in cards:
        current = tuple(card[k] for k in ("acf", "version", "script_sha256", "pilot_sha256", "recovery_sha256"))
        identity = identity or current
        data = score(card)
        signature = tuple((r["time"], r["kias"], r["elevator"]) for r in card["trace"])
        if current != identity or data["case"] not in remaining or signature in seen:
            raise ValueError("Mixed or repeated evidence")
        seen.add(signature)
        remaining.remove(data["case"])
        results.append(dict(card=name, **data))
    return dict(identity=identity, runs=results, missing=sorted(remaining))


def screen(cards):
    """Compare observed pitch commands to the predicted limit before the break."""
    identity, results, seen = None, [], set()
    for name, card in cards:
        current = card["acf"], card["version"], card["script_sha256"]
        identity = identity or current
        if identity != current:
            raise ValueError("Mixed versions or pilots")
        result = stall_gate.score(card, envelope=True)
        rows = [r for r in card["trace"] if r["phase"] == "approach"]
        signature = tuple((r["time"], r["kias"], r["elevator"]) for r in rows)
        if (not rows or signature in seen or any(not -1.002 <= r["elevator"] <= 1.002
                                                or abs(r["trim"]-TRIM) > .0001 for r in rows)):
            raise ValueError("Missing, invalid or duplicate approach")
        seen.add(signature)
        excess = max(r["elevator"] for r in rows)-CAP["profile"]
        first = next((s for s in rows if s["elevator"]-CAP["profile"] > .002), None)
        results.append(dict(card=name, case=result["case"], failures=result["failures"],
                            required_grip=1.+excess, exceeds=bool(first),
                            seconds_to_break=rows[-1]["time"]-first["time"] if first else None))
    if not results:
        raise ValueError("No approaches")
    return dict(identity=identity, approaches=len(results), exceeds=sum(r["exceeds"] for r in results),
                limit=CAP["profile"], runs=results)


def main():
    if sys.argv[1:2] == ["screen"]:
        result = screen((d.name, json.loads((d/"maneuver.json").read_bytes())) for d in map(Path, sys.argv[2:]))
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    if sys.argv[1:2] == ["review"]:
        result = evaluate((d.name, json.loads((d/"grip.json").read_bytes())) for d in map(Path, sys.argv[2:]))
        print(json.dumps(result, indent=2, allow_nan=False))
        return 2 if result["missing"] or any(r["endpoint"] == "early unload" for r in result["runs"]) else 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", required=True)
    parser.add_argument("--weight", type=int, required=True)
    parser.add_argument("--cg", required=True)
    parser.add_argument("--flaps", type=int, required=True)
    parser.add_argument("--power", type=float, required=True)
    parser.add_argument("--travel", choices=tuple(CAP), required=True)
    a = parser.parse_args()
    if (key(vars(a)) not in set(cases()) or a.version < 137 or not re.fullmatch(
            rf"Aircraft/SR20 G6 Field Trials/r{a.version}[a-z]/SR20_G6\.acf", a.acf)):
        parser.error("Use a scheduled case with a separate joystick-disabled trial")
    a.alt, a.lead, a.offset, a.climbing, a.baseline = 6000, 0., 790., False, False
    a.trim, a.mode, a.set, a.limit_study, a.sample_delay = TRIM, "grip", None, True, .005
    request = t.request(a, dict(ktas=(m.ENTRY[a.flaps]+10)*1.08))
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    log = dict(version=a.version, args=vars(a) | {"out": str(a.out)}, trace=[], request=request,
               sample_refs=m.REFS | m.GO_REFS | flight_clock.REFS, status="incomplete",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               pilot_sha256=hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest(),
               recovery_sha256=hashlib.sha256(Path(aft.__file__).read_bytes()).hexdigest())
    a.out.mkdir(parents=True)
    with (a.out/"grip.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(a.port, timeout=40, workers=18) as api:
                m.run(api, a, log, exercise=fly)
            log["summary"] = score(log)
            print(json.dumps(log["summary"], allow_nan=False), flush=True)
            return 2 if log["summary"]["endpoint"] == "early unload" else 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
