"""Native TO/GA indication through takeoff or a two-stage flap retraction.

Use only the dedicated monitored 1.38 trials. A scripted pilot flies by
airspeed and attitude with no input from the bars. These records are not
runway, climb or handling acceptance cards. No director setting writes.
"""
import argparse
from contextlib import contextmanager
import json
import math
from pathlib import Path
from statistics import median
import time

import maneuvers as m
import takeoff as runway
import toga_card as g
import trial as t


TRIALS = {f"Aircraft/SR20 G6 Field Trials/r138{c}/SR20_G6.acf" for c in "kv"}
EXTRA = {k: g.REFS[k] for k in (*g.OUTPUTS, "time", "altitude_dial_ft", "autopilot_has_power",
                                "aircraft_match", "glideslope_status", "approach_status",
                                "replay", "override_autopilot", "override_flightcontrol",
                                "override_control_surfaces", "version", "enabled", "active",
                                "paused", "running", "path_override", "avionics")}
EXTRA.update(sim_rate="sim/time/sim_speed", ground_rate="sim/time/ground_speed")
PITCH, ROLL = "flight_director_pitch_deg", "flight_director_roll_deg"


def available(s):
    if (not all(math.isfinite(s[k]) for k in EXTRA)
            or s["version"] != 138 or any(s[k] != 1 for k in (
                "active", "enabled", "aircraft_match", "running", "avionics",
                "autopilot_has_power", "ground_rate", "sim_rate"))
            or any(s[k] for k in ("servos", "replay", "override_autopilot", "override_flightcontrol",
                                  "override_control_surfaces", "path_override", "paused",
                                  "glideslope_status", "approach_status"))):
        raise ValueError("Unexpected airframe, power, mode, override or clock")


def snapshot(api):
    raw = api.get_batch(EXTRA.values())
    s = {k: raw[v][0] if isinstance(raw[v], list) else raw[v] for k, v in EXTRA.items()}
    available(s)
    return s


@contextmanager
def selection(api, log, args, entry):
    ground = args.mode == "takeoff"
    card = g.e.Card(api, args, {})
    card.verify()
    available(entry)
    if (log["acf"] != args.acf or args.acf not in TRIALS
            or any(entry[k] for k in ("lateral", "vertical", "flight_director_mode"))
            or entry["lock"] != 1):
        raise ValueError("Require a verified trial with the director off and pilot in control")
    dial = log["selected_ft"] = 3000. if ground else 9000.
    log["entry"] = entry
    commands = log["commands"] = []
    try:
        api.set_dataref(g.DIAL, dial)
        first = log["before_toga"] = snapshot(api)
        if (first["altitude_dial_ft"] != dial or dial - first["height"] < 1000.
                or any(first[k] for k in ("lateral", "vertical", "flight_director_mode"))):
            raise ValueError("Unstable or invalid altitude preselection")
        card.verify()
        commands.append(g.TOGA)
        api.command(g.TOGA, .18)
        yield
    finally:
        errors = log["cleanup_errors"] = []
        if commands:
            try:
                card.verify()
                commands.append(g.OFF)
                api.command(g.OFF, .18)
                time.sleep(.35)
            except Exception as exc:
                errors.append(repr(exc))
        try:
            card.verify()
            api.set_dataref(g.DIAL, entry["altitude_dial_ft"])
            time.sleep(.16)
            row = log["after_toga"] = snapshot(api)
            if (row["altitude_dial_ft"] != entry["altitude_dial_ft"]
                    or any(row[k] for k in ("flight_director_mode", "vertical", "lateral"))):
                errors.append("Director or altitude bug did not reset")
        except Exception as exc:
            errors.append(repr(exc))
        if errors:
            raise RuntimeError(str(errors))


def climb(api, log, *, target_kias=96.):
    """Continue after the runway crossing. Leave the native AFCS alone."""
    if target_kias not in (87., 92., 96.):
        raise ValueError("Expected 87, 92 or 96 kt for the climb comparison")
    crossing = log["trace"][-1]
    pilot = m.Pilot(crossing["stick_pitch"])
    previous, clean = crossing["time"], None
    deadline = time.monotonic()+90.
    while time.monotonic() < deadline:
        time.sleep(.022)
        s = runway.read(api, log, "departure")
        runway.relative(s, log["release"])
        dt = min(.15, s["time"] - previous)
        if dt <= 0:
            continue
        previous = s["time"]
        if (s["warning"] or s["wheels"] or s["height_ft"] < 25. or s["kias"] < 74.
                or abs(s["error_deg"]) > 20. or abs(s["lateral_m"]) > 300.
                or s["throttle"] < .999 or abs(s["beta"]) > 12 or s["fpm"] < -500.):
            raise RuntimeError("Departure envelope")
        if clean is None and s["kias"] >= 85. and s["fpm"] > 0 and s["height_ft"] > 50.:
            clean = log["flaps_up"] = s
            m.send(api, flaps=0.)
        if s["height_ft"] >= 525. and s["elevation_m"]-crossing["elevation_m"] > 130.:
            return
        target = 87. if clean is None else min(target_kias, 87.+s["time"]-clean["time"])
        m.send(api, pitch=pilot.climb_speed(s, target, dt), roll=pilot.bank(s, 0., dt),
               yaw=m.clamp(-.04*s["beta"], -.4, .4))
    raise RuntimeError("Could not climb through 400 ft")


def climb_review(log):
    """Describe the automatic response. No manual arming of a lateral mode."""
    crossing, rows, clean = log["trace"][-1], log["departure"], log["flaps_up"]
    if (not rows or clean not in rows or clean["kias"] < 85. or clean["height_ft"] <= 50.
            or clean["fpm"] <= 0 or rows[-1]["height_ft"] < 525. or rows[-1]["flaps"] > .005
            or rows[-1]["elevation_m"]-crossing["elevation_m"] <= 130.):
        raise ValueError("Incomplete departure")
    previous = crossing
    history = []
    for s in rows:
        available(s)
        if (not 0 <= s["time"]-previous["time"] < .5 or s["wheels"] or s["warning"]
                or s["lock"] != 1 or s["altitude_dial_ft"] != 3000.):
            raise ValueError("Departure control or time gap")
        previous = s
        modes = {k: s[k] for k in ("vertical", "lateral", "vertical_mode", "heading_mode",
                                    "altitude_hold_armed", "flight_director_mode", "target")}
        if not history or history[-1]["modes"] != modes:
            history.append(dict(agl=s["height_ft"], modes=modes, kias=s["kias"], bug_kias=s["bug_kias"]))
    def site(ft):
        s = next(r for r in rows if r["height_ft"] >= ft)
        return {k: s[k] for k in ("time", "height_ft", "height", "kias", "flaps", "pitch", PITCH, ROLL,
                                  "target", "bug_kias", "vertical_mode", "heading_mode", "altitude_hold_armed")}
    return dict(samples=len(rows), seconds=rows[-1]["time"]-crossing["time"], changes=history,
                before=site(350), boundary=site(400), after=site(500),
                clean_at=clean["height_ft"], min_kias=min(s["kias"] for s in rows),
                max_bank=max(abs(s["bank"]) for s in rows))


def depart(api, args, log):
    def fly(api, log, origin):
        with selection(api, log, args, origin):
            time.sleep(.45)
            release = runway.read(api, log, "runup")
            if (release["wheels"] != 3 or release["groundspeed"] > .5
                    or release["applied"] < .97 or release["throttle"] < .995
                    or abs(release["flaps"]-.5) > .01):
                raise RuntimeError("Runup changed while selecting TO")
            runway.fly(api, log, release)
            climb(api, log)
    runway.controlled(api, args, log, runway.prepare, fly, lambda record: None)


def go(api, log, args):
    loop, pilot = m.Loop(api, log, 200), m.Pilot(0.)
    m.stabilize(api, log, loop, pilot, 81.)
    entry = m.approach(loop, api, pilot, 81., 30., path=3.)
    if entry["warning"] or entry["stalled"] or entry["fpm"] >= 0:
        raise RuntimeError("Need a steady descent")
    half = clean = None
    arrest = True
    with selection(api, log, args, entry):
        m.send(api, throttle=1.)
        while True:
            s, dt = loop.next("go")
            if (abs(s["bank"]) > 15 or abs(s["pitch"]) > 20 or not 72 < s["kias"] < 112
                    or s["warning"] or s["stalled"] >= .12 or not s["coupled"] or s["conflict"]):
                raise RuntimeError("Go-around envelope or linkage")
            if half is None and s["throttle"] >= .999:
                half = log["half"] = s
                m.send(api, flaps=.5)
            elif half and clean is None and m.climb_gate(s, entry):
                clean = log["clean"] = s
                m.send(api, flaps=0.)
            if s["time"] - entry["time"] >= 32.:
                break
            arrest = arrest and s["fpm"] < 0 and clean is None
            target = 81. if clean is None else min(96., 81.+s["time"]-clean["time"])
            pitch = pilot.speed(s, target, dt, .1, rate=0., damping=.04, arrest=arrest)
            m.send(api, pitch=pitch, roll=pilot.bank(s, 0., dt),
                   yaw=m.clamp(-.04*s["beta"], -.4, .4), throttle=1.)


def review(log):
    ground = log["mode"] == "takeoff"
    if (log["mode"] not in ("takeoff", "go") or log["acf"] not in TRIALS or log["version"] != 138
            or log["restore_errors"] or log["cleanup_errors"] or log["after"][t.PAUSED] != 1
            or log["commands"] != [g.TOGA, g.OFF]):
        raise ValueError("Invalid trial, command sequence or restoration")
    entry, first, last = log["entry"], log["before_toga"], log["after_toga"]
    rows = [s for s in log["trace"] if ground or s["phase"] == "go"]
    if (len(rows) < 40 or rows[-1]["time"] - rows[0]["time"] < 10.
            or any(not 0 <= b["time"] - a["time"] < .5 for a, b in zip(rows, rows[1:]))):
        raise ValueError("Short flight or time gap")
    for s in [entry, first, *rows, last]:
        available(s)
    dial = 3000. if ground else 9000.
    if (last["altitude_dial_ft"] != entry["altitude_dial_ft"] or first["altitude_dial_ft"] != dial
            or first["height"] > dial-1000 or any(s[k] for s in (entry, first, last)
            for k in ("vertical", "lateral", "flight_director_mode"))):
        raise ValueError("Bad preselection or release")
    if ground:
        if (entry["wheels"] != 3 or rows[0]["wheels"] != 3 or rows[-1]["height_ft"] < 50.
                or rows[-1]["wheels"] or any(abs(s["flaps"]-.5) > .01 for s in rows)):
            raise ValueError("No 50 ft takeoff")
        change = next(s for s in rows if not s["wheels"])
        departure = climb_review(log)
    else:
        change = log["clean"]
        if (entry["flaps"] < .995 or entry["fpm"] >= 0 or not m.climb_gate(change, entry)
                or not entry["time"] < log["half"]["time"] < change["time"] < rows[-1]["time"]
                or change not in rows or log["half"] not in rows or log["half"]["throttle"] < .999
                or rows[-1]["flaps"] > .005 or rows[-1]["fpm"] <= 0
                or rows[-1]["time"] - entry["time"] < 32.):
            raise ValueError("Incomplete two-stage go-around")
    settled = [s for s in rows if s["time"] - first["time"] >= .65]
    post = [s for s in rows if s["time"] >= change["time"]]
    if len(post) < 5 or len(settled) < 20:
        raise ValueError("Insufficient data past transition")
    if any((s["vertical"], s["lateral"], s["flight_director_mode"], s["altitude_dial_ft"],
            s["lock"]) != (2, 2, 1, dial, 1) for s in settled):
        raise ValueError("Native TO/GA or pilot control did not persist")
    return dict(departure=departure if ground else None,
                samples=len(rows), stable=len(settled), seconds=rows[-1]["time"]-entry["time"],
                change_s=change["time"]-entry["time"], targets=sorted({s["target"] for s in settled}),
                arm=sorted({s["altitude_hold_armed"] for s in settled}),
                target_after_off=last["target"], post_samples=len(post),
                end_pitch=rows[-1]["pitch"], end_indicated_ft=rows[-1]["height"],
                median_bar_after=median(s[PITCH] for s in post), peak_roll_bar=max(abs(s[ROLL]) for s in settled),
                range_bar=[op(s[PITCH] for s in settled) for op in (min, max)])


def configure(args):
    if args.acf not in TRIALS or args.version != 138:
        raise ValueError("Only the two director trials are permitted")
    args.set, args.baseline, args.pilot = None, False, "later"
    args.lead, args.climbing, args.alt, args.offset = 0, False, 6000, 790.
    args.cg, args.trim, args.weight = "aft", .16, 3150
    log = dict(mode=args.mode, version=138, weight_lb=args.weight, status="incomplete",
               script_sha256=g.sha(__file__), trace=[], sources={Path(p).name: g.sha(p) for p in
               (m.__file__, runway.__file__, g.__file__, g.e.__file__, t.__file__)})
    if args.mode == "takeoff":
        log.update(field="KCDW", qnh_hpa=1013.25, request=runway.request(args.acf), settling=[], runup=[],
                   departure=[], trace_refs=runway.REFS | EXTRA | {k: m.REFS[k] for k in
                   ("beta", "warning", "fpm", "g")} | {"bug_kias": t.REFS["bug_kias"]})
    elif args.mode == "go":
        log.update(request=t.request(args, {"ktas": 91.*1.08}), sample_refs=m.REFS | m.GO_REFS | EXTRA)
        log["request"]["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    else:
        raise ValueError("Invalid flight")
    return log


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("takeoff", "go"))
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    log = configure(args)
    args.out.mkdir(parents=True, exist_ok=False)
    with (args.out/"director-flight.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=60, workers=16) as api:
                if args.mode == "takeoff":
                    depart(api, args, log)
                else:
                    m.run(api, args, log, exercise=go)
            log["summary"] = review(log)
            log["status"] = "observation_pending_log_review"
            print(log["summary"], flush=True)
        except Exception as exc:
            log["error"] = repr(exc)
            log["status"] = "rejected"
            raise
        finally:
            json.dump(log, stream, allow_nan=False)


if __name__ == "__main__":
    main()
