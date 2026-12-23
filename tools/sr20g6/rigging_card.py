"""Stationary simulated control stops, spring offsets, electric trim and breakers.

Requires a disposable, joystick-disabled Field harness. No USB, force,
device or profile writes. These are commanded input ratios and surface
angles, not measured grip positions or forces.
"""
import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys
import time

from breaker_shot import EYE, HEAD, SPOTS
import capture
import controls as c
import electrical_card as e
from forces.telemffb_profile import pitch_offset, settings
from release import VERSION
import trial as t

TRIM = dict(pitch=t.REFS["trim"], roll="sim/cockpit2/controls/aileron_trim",
            yaw="sim/cockpit2/controls/rudder_trim")
MOTORS = dict(pitch=("pitch_trim_up_elec", "pitch_trim_down_elec", "elv"),
              roll=("aileron_trim_right", "aileron_trim_left", "ail"))
READS = {key: c.REFS[key] for key in ("time", "running", "version", "matched", "paused", "servos",
         "path_override", "lock", "elevator", "aileron", "rudder")}
READS.update(gs=t.POS+"groundspeed", rate="sim/time/sim_speed", ready=t.MOD+"electrics_ready",
             interruptions=t.MOD+"electrics_interruptions", active=t.MOD+"active",
             brake="sim/cockpit2/controls/parking_brake_ratio", rpm=t.MOD+"rpm",
             tach=t.REFS["tach_rad_s"], throttle=t.THROTTLE,
             pitch_time="sim/aircraft/controls/acf_elev_trim_time",
             roll_time="sim/aircraft/controls/acf_ailn_trim_time")
READS.update({"input_"+key: ref for key, ref in c.YOKE.items()})
READS.update({"trim_"+key: ref for key, ref in TRIM.items()})
for name, (_, _, code) in MOTORS.items():
    READS["fault_"+name] = "sim/operation/failures/rel_trim_"+code
    READS["open_"+name] = t.MOD+"cb_"+name+"_trim_open"
    READS["amps_"+name] = t.MOD+"cb_"+name+"_trim_amps"
READS.update({"foreign_"+str(i): ref for i, ref in enumerate(c.FOREIGN)})
YOKES = {k: "sim/cockpit2/controls/total_"+k+"_ratio" for k in ("pitch", "roll")}
SWITCHES = {"switch_pitch": t.MOD+"pitch_rocker", "switch_roll": t.MOD+"roll_rocker",
            "switch_disconnect": t.MOD+"disconnect_held"}


def offset(axis, trim):
    if axis == "pitch":
        return pitch_offset(trim)
    return float(settings()["joystick_trim_follow_gain_physical_x"])*trim


def expected(axes, trim):
    """Static rigging at the selected input and trim in simulator sign conventions."""
    pitch, roll, yaw = (axes.get(k, 0.) for k in ("pitch", "roll", "yaw"))
    p, a = trim.get("pitch", 0.), trim.get("roll", 0.)
    pitch += p*(1-abs(pitch))*(17/25 if p >= 0 else 10.5/15)
    el = pitch*(-25 if pitch >= 0 else -15)
    # The +.010 tab at neutral fades out linearly on the way to either
    # trim stop. At the stops X-Plane gives exactly +/-6 degrees.
    left = 12.5*(roll + (.01*(1-abs(a)) + .48*a)*(1-abs(roll)))
    return [el, el, left, -left, 20*yaw]


def sample(card, phase):
    refs = card.log["sample_refs"]
    data = card.api.get_batch(refs.values())
    s = {k: data[v] for k, v in refs.items()}
    s["surfaces"] = s.pop("elevator")[8:10] + s.pop("aileron")[4:6] + [s.pop("rudder")[10]]
    for k in ("running", "path_override", "tach", "throttle"):
        if isinstance(s[k], list):
            s[k] = s[k][0]
    card.log["trace"].append(dict(phase=phase, **s))
    check(s, card.args.version, card.args.engine, card.log["settled_interruptions"])
    return s


def check(s, version, engine, interruptions):
    if (s["version"] != version or not s["matched"] or not 0 <= s["gs"] <= .5 or s["running"] != engine
            or (engine and (s["brake"] < .99 or abs(s["throttle"]) > .005 or not 500 < s["rpm"] < 1000))
            or s["rate"] != 1 or s["paused"] or s["lock"] != 1 or not s["ready"] or s["servos"]
            or s["interruptions"] != interruptions or not s["active"]
            or s["path_override"] or any(v for k, v in s.items() if k.startswith("foreign_"))
            or len(s["surfaces"]) != 5 or not all(math.isfinite(x) for x in s["surfaces"])
            or not all(math.isfinite(s[k]) for k in READS if k not in ("elevator", "aileron", "rudder"))):
        raise RuntimeError("Stationary controls, configuration or ownership lost")


def poses(extra=False):
    yield {}, {}, "neutral"
    for axis in TRIM:
        for side in (-1, 1):
            yield {axis: side}, {}, f"{axis} stop {side}"
        if axis == "yaw":
            continue
        for value in (-1., -.75, -.5, -.25, .25, .5, .75, 1.):
            yield {}, {axis: value}, f"{axis} trim {value}"
            yield {axis: -offset(axis, value)}, {axis: value}, f"{axis} counter {value}"
    if extra:
        yield {}, {"pitch": .16}, "fixed approach trim"
        for n, (p, r) in enumerate(itertools.product((-.7, .5), (-.35, .6))):
            yield {"pitch": p, "roll": r}, {"pitch": -.5*p, "roll": -.5*r}, f"combined {n}"
    yield {}, {}, "recentered"


def yoke_error(row):
    """Compare the inputs to all three animated objects with both left surfaces."""
    position = row["animated"]
    if set(position) != set(YOKES) or not all(-1.001 <= x <= 1.001 for x in position.values()):
        raise ValueError("Invalid animation sample")
    elevator, _, aileron, *_ = row["surfaces"]
    return {"pitch": abs(position["pitch"]+elevator/(25 if elevator < 0 else 15)),
            "roll": abs(position["roll"]-aileron/12.5)}


def grip_views(label):
    """Named, repeatable cockpit views. Camera positions are aircraft object metres."""
    if label == "neutral":
        yield "panel", EYE, 0., -14., 0
    if label in ("neutral", "fixed approach trim", "pitch stop -1", "pitch stop 1",
                 "roll stop -1", "roll stop 1", "combined 0", "combined 3"):
        prefix = label.replace(" ", "_")
        for side, sign in (("left", -1), ("right", 1)):
            eye = (.32*sign, 1.67, -.24)
            yield prefix+"_"+side, eye, sign*16., -20., 0
            if label in ("neutral", "combined 3"):
                yield prefix+"_"+side+"_spots", eye, sign*16., -20., 1


def photograph(card, label):
    api, log = card.api, card.log
    plan = list(grip_views(label))
    if not plan:
        return
    names = [*HEAD, SPOTS]
    api.require_datarefs(names)
    card.verify()
    before = api.get_batch(names)
    record = log.setdefault("views", {})[label] = dict(before=before, frames={})
    log.setdefault("captures", {})
    try:
        for name, eye, yaw, pitch, spots in plan:
            card.verify()
            pos = [before[k]+v-origin for k, v, origin in zip(HEAD[:3], eye, EYE)]
            for k, v in zip(names, [*pos, yaw, pitch, 0., spots], strict=True):
                api.set_dataref(k, v)
            time.sleep(.6)
            frame = api.get_batch([*names, *YOKES.values()])
            record["frames"][name] = frame
            if frame[SPOTS] != spots or any(
                    abs(frame[ref]-log["trace"][-1]["animated"][axis]) > .002
                    for axis, ref in YOKES.items()):
                raise RuntimeError("Unexpected click spots or moving yoke during "+name)
            capture.screenshot(api, card.args.shots/"Output"/"screenshots", card.args.out,
                               name, log, paused=False)
    finally:
        card.verify()
        for k in names:
            try:
                api.set_dataref(k, before[k])
            except Exception as exc:
                log["errors"].append("restore "+k+" "+repr(exc))
        time.sleep(.3)
        after = record["after"] = api.get_batch(names)
        if any(not abs(after[k]-before[k]) <= .002 for k in names):
            raise RuntimeError("Camera restoration failed")


def review_views(log, folder=None):
    if "views" not in log and "captures" not in log:
        return 0
    plan = {s["phase"]: s["animated"] for s in log["trace"] if list(grip_views(s["phase"]))}
    if not log["engine"] or plan.keys() != log["views"].keys():
        raise ValueError("Incomplete set of photographed poses")
    names = {*HEAD, SPOTS}
    shots = set()
    for label, axes in plan.items():
        rec = log["views"][label]
        if (rec["before"].keys() != names or rec["after"].keys() != names
                or any(not abs(rec["before"][k]-rec["after"][k]) <= .002 for k in names)):
            raise ValueError("Missing camera restoration at "+label)
        required = {name: spots for name, *_, spots in grip_views(label)}
        if rec["frames"].keys() != required.keys():
            raise ValueError("Missing yoke views at "+label)
        for name, spots in required.items():
            frame = rec["frames"][name]
            if (frame[SPOTS] != spots or not all(math.isfinite(frame[k]) for k in HEAD)
                    or any(not abs(frame[v]-axes[k]) <= .002 for k, v in YOKES.items())):
                raise ValueError("Click spots, camera or control mismatch at "+name)
        shots.update(required)
    if log["captures"].keys() != shots:
        raise ValueError("Missing yoke screenshots")
    if folder:
        for name in shots:
            actual = hashlib.sha256((folder/(name+".png")).read_bytes()).hexdigest()
            if log["captures"][name]["sha256"] != actual:
                raise ValueError("Screenshot hash mismatch at "+name)
    return len(shots)


def geometry(card):
    errors, centers = [], {}
    observe = card.log.get("yokes", False)
    if observe:
        card.log["yoke_refs"] = YOKES
        card.api.require_datarefs(YOKES.values())
    def probe(axes, trim, label):
        card.verify()
        for axis in TRIM:
            card.api.set_dataref(TRIM[axis], trim.get(axis, 0.))
            card.api.set_dataref(c.YOKE[axis], axes.get(axis, 0.))
        time.sleep(.4)
        s = sample(card, label)
        if observe:
            raw = card.api.get_batch(YOKES.values())
            card.log["trace"][-1]["animated"] = {k: raw[v] for k, v in YOKES.items()}
        if any(abs(s[p+k]-d.get(k, 0.)) > .002 for k in TRIM
               for p, d in (("trim_", trim), ("input_", axes))):
            raise RuntimeError("Commanded positions not established")
        wanted = expected(axes, trim)
        if max(abs(a-b) for a, b in zip(s["surfaces"], wanted, strict=True)) > .05:
            errors.append(label+" surface mismatch")
        if observe and getattr(card.args, "shots", None):
            photograph(card, label)
        return s["surfaces"]
    for axes, trim, label in poses(observe):
        surface = probe(axes, trim, label)
        if label == "neutral":
            neutral = surface
        if " counter " in label:
            centers[label] = max(abs(x-y) for x, y in zip(surface, neutral, strict=True))
    card.log.update(centers_delta_from_neutral_deg=centers)
    card.log["roll_offset_over_0_4_deg"] = [key for key, value in centers.items()
                                          if key.startswith("roll") and value >= .4]
    return errors

def response(rows, axis, side, open_cb):
    field = "trim_"+axis
    errors = []
    if (len(rows) < 18 or any(not 0 < b["time"]-a["time"] <= .2 for a,b in zip(rows, rows[1:]))
            or rows[-1]["time"]-rows[0]["time"] < 2.65):
        raise ValueError("Insufficient trim samples")
    active = [r for r in rows if .3 <= r["time"]-rows[0]["time"] <= 2.15]
    rate = (active[-1][field]-active[0][field])/(active[-1]["time"]-active[0]["time"])
    distance = rows[-1][field]-rows[0][field]
    peak = max(r["amps_"+axis] for r in rows)
    if any(r["open_"+axis] != int(open_cb) or r["fault_"+axis] != 6*int(open_cb) for r in rows):
        errors.append("breaker or failure state")
    if "switch_pitch" in rows[0]:
        other = "roll" if axis == "pitch" else "pitch"
        if any(r["switch_"+axis] != side or r["switch_"+other] or r["switch_disconnect"] for r in active):
            errors.append("incorrect rocker animation")
    if open_cb:
        if max(abs(s[field]-rows[0][field]) for s in rows) > .001 or peak > .05:
            errors.append("movement or current without power")
    else:
        if rate*side < .04 or distance*side < .09 or peak < .1:
            errors.append("no directional motor response or load")
        if axis == "pitch" and not 2/23 <= rate*side <= 2/17:
            errors.append("pitch trim rate")
    return dict(rate_per_s=rate, extrapolated_s=2/abs(rate) if abs(rate) > .001 else None,
                travel=distance, peak_a=peak, errors=errors)


def send_trim(card, command, seconds):
    # X-Plane REST duration is limited to 10 seconds per activation.
    if not 0 < seconds <= 10:
        raise ValueError("Invalid motor pulse")
    card.release_after = time.monotonic()+seconds+.4
    card.api.command("sim/flight_controls/"+command, seconds)
    card.release_after = time.monotonic()+seconds+.4


def wait_release(card):
    # The REST call returns immediately. Do not recenter a trim while
    # its command may still be held, including in the abort handler.
    remaining = getattr(card, "release_after", 0.)-time.monotonic()
    if remaining > 0:
        time.sleep(remaining)


def motors(card):
    result, errors = {}, []
    for axis, (positive, negative, _) in MOTORS.items():
        for phase, sign, pulled in (("up", 1, False), ("down", -1, False), ("open", 1, True),
                                    ("restored", 1, False)):
            label = axis+"_"+phase
            card.verify()
            if phase in ("open", "restored"):
                card.send(t.MOD+"cb_"+axis+"_trim")
                time.sleep(.6)
            rows = [sample(card, label)]
            send_trim(card, positive if sign > 0 else negative, 2.5)
            limit = time.monotonic()+6
            while rows[-1]["time"]-rows[0]["time"] < 2.7:
                if time.monotonic() > limit:
                    raise TimeoutError("Stalled simulator during trim check")
                time.sleep(.04)
                rows.append(sample(card, label))
            wait_release(card)
            result[label] = response(rows, axis, sign, pulled)
            errors.extend(label+" "+fault for fault in result[label]["errors"])
            print(label, result[label], flush=True)
            if abs(rows[-1]["trim_"+axis]) > .85:
                raise RuntimeError("Unexpected approach to trim stop")
    card.log["motors"] = result
    return errors


def travel(rows, sign):
    """Bound the stop-to-stop interval using the samples bracketing each end."""
    step = lambda r: sign*r["trim_pitch"]
    if (len(rows) < 100 or step(rows[0]) > -.999 or step(rows[-1]) < .999
            or any(s["open_pitch"] or s["fault_pitch"] for s in rows)
            or any(not 0 < b["time"]-a["time"] <= .2 or step(b) < step(a)-.001
                   for a, b in zip(rows, rows[1:]))):
        raise ValueError("Missing stops, bad timing or reversal during trim")
    first = next(i for i, r in enumerate(rows) if step(r) > -.999)
    last = next(i for i, r in enumerate(rows) if step(r) >= .999)
    if first >= last or not first:
        raise ValueError("Missing trim movement")
    lo = rows[last-1]["time"]-rows[first]["time"]
    hi = rows[last]["time"]-rows[first-1]["time"]
    # Confirm a continuous input. In particular, a renewal must produce
    # neither a second motor nor a gap visible in the intermediate rates.
    checkpoints = [next(r for r in rows if step(r) >= n/10) for n in range(-9, 10)]
    spans = [b["time"]-a["time"] for a, b in zip(checkpoints, checkpoints[1:])]
    if (not all(.75*hi/20 < d < 1.25*hi/20 for d in spans)
            or not all(s["amps_pitch"] > .1 for s in checkpoints)):
        raise ValueError("Interrupted trim motion")
    return dict(lower_s=lo, upper_s=hi, passed=17 <= lo <= hi <= 23, segment_s=spans)


def full_stroke(card):
    """Run both electric rocker commands, starting at the nose-down stop."""
    errors = []
    card.verify()
    card.api.set_dataref(TRIM["pitch"], -1.)
    time.sleep(.6)
    record = card.log["pitch_travel"] = {}
    for command, sign, label in zip(MOTORS["pitch"][:2], (1, -1), ("stop_up", "stop_down")):
        card.verify()
        rows = [sample(card, label)]
        if rows[0]["trim_pitch"]*sign > -.999:
            raise ValueError("Did not begin at a trim stop")
        start = rows[0]["time"]
        end = time.monotonic() + 52
        until = wall_until = 0.
        while sign*rows[-1]["trim_pitch"] < .999:
            if time.monotonic() > end or rows[-1]["time"]-start > 48:
                raise TimeoutError("No opposite pitch stop")
            if wall_until <= time.monotonic() or until <= rows[-1]["time"]:
                # REST activations have independent timers. Renew the same
                # held direction shortly before expiry. Shorten the final
                # activation near the stop. Never command opposite directions.
                rate = abs(card.log["motors"]["pitch_up"]["rate_per_s"])
                if not .035 < rate < .14:
                    raise RuntimeError("Unexpected pitch motor rate")
                duration = min(10., (1-sign*rows[-1]["trim_pitch"])/rate+1.)
                wall_until = time.monotonic()+duration-.45
                until = rows[-1]["time"]+duration-.45
                send_trim(card, command, duration)
            time.sleep(.04)
            rows.append(sample(card, label))
        wait_release(card)
        result = record[label] = travel(rows, sign)
        if not result["passed"]:
            errors.append(label+" outside AMM pitch time")
        print(label, result, flush=True)
    return errors


def startup(card):
    # The air-start harness can reload scenery after a parked flight
    # request. Log the initial settle separately without moving a control.
    refs = {k: READS[k] for k in ("time", "ready", "active", "interruptions", "version",
                                 "running", "gs", "paused", "lock", "path_override", "rate")}
    refs.update(tach="sim/flightmodel/engine/ENGN_tacrad", mixture="sim/flightmodel/engine/ENGN_mixt",
                kg=t.REFS["kg"], ias=t.REFS["kias"], tas=t.REFS["tas_mps"])
    card.api.require_datarefs(refs.values())
    history = card.log["loading"] = []
    deadline = time.monotonic()+35
    while time.monotonic() < deadline:
        raw = card.api.get_batch(refs.values())
        row = {k: raw[v][0] if isinstance(raw[v], list) else raw[v] for k, v in refs.items()}
        history.append(row)
        if (row["version"] != card.args.version or row["gs"] > .5 or row["rate"] != 1
                or row["running"] != card.args.engine
                or any(row[k] for k in ("lock", "paused", "path_override"))):
            raise RuntimeError("Bad initial stationary condition")
        if row["time"] >= 23:
            if not all(s["active"] and s["ready"] and s["interruptions"] == row["interruptions"]
                       for s in history if row["time"]-s["time"] < 4):
                raise RuntimeError("Power model did not stabilize before trim test")
            card.log["settled_interruptions"] = row["interruptions"]
            print("Load interruptions", row["interruptions"], flush=True)
            return
        time.sleep(.04)
    raise TimeoutError("Loading never settled")


DISC = "sim/autopilot/ap_disc_trim_interrupt"


def interrupt_cases():
    """Command delay and duration are wall seconds, phases sampled in sim time."""
    for i, side in enumerate(("up", "down")):
        rocker = "sim/flight_controls/"+MOTORS["pitch"][i]
        yield side+"_normal", [(0., rocker, 1.75)]
        yield side+"_inhibit", [(0., DISC, 3.3), (.55, rocker, 1.75)]
        yield side+"_stop", [(0., rocker, 3.2), (.75, DISC, 3.5)]
        yield side+"_restored", [(0., rocker, 1.75)]


def interrupt_test(card):
    for axis in TRIM:
        card.api.set_dataref(c.YOKE[axis], 0.)
    card.log["switches"] = {}
    for phase, plan in interrupt_cases():
        card.verify()
        for axis in TRIM:
            card.api.set_dataref(TRIM[axis], 0.)
        time.sleep(.4)
        events = card.log["switches"][phase] = []
        initial = time.monotonic()
        while True:
            sample(card, phase)
            row = card.log["trace"][-1]
            row["wall"] = time.monotonic()-initial
            if abs(row["trim_pitch"]) > .6:
                raise RuntimeError("Excess pitch trim during interrupt check")
            if len(events) < len(plan) and row["wall"] >= plan[len(events)][0]:
                _, command, duration = plan[len(events)]
                card.release_after = max(getattr(card, "release_after", 0.), time.monotonic()+duration+.5)
                card.api.command(command, duration)
                card.release_after = max(card.release_after, time.monotonic()+duration+.5)
                events.append(dict(command=command, duration=duration, before=row["wall"],
                                   after=time.monotonic()-initial, time=row["time"]))
            if len(events) == len(plan) and time.monotonic() >= card.release_after:
                break
            if row["wall"] > 6:
                raise TimeoutError("Long switch test")
            time.sleep(.035)
        print(phase, "final trim", row["trim_pitch"], flush=True)
    return []


def switch_response(phase, plan, events, rows):
    if (len(events) != len(plan) or not rows or abs(rows[0]["trim_pitch"]) > .002
            or any(not 0 < b[k]-a[k] <= .21 for a, b in zip(rows, rows[1:]) for k in ("time", "wall"))
            or any(not math.isfinite(r["wall"]) or r["open_pitch"] or r["open_roll"]
                   or r["fault_pitch"] or r["fault_roll"] or abs(r["trim_roll"]) > .002
                   or any(abs(r["input_"+k]) > .002 for k in TRIM) for r in rows)):
        raise ValueError("Pitch trim switch trace or circuit lost")
    for event, (delay, cmd, duration) in zip(events, plan, strict=True):
        if (event["command"] != cmd or event["duration"] != duration
                or not delay <= event["before"] <= event["after"] <= delay+.25
                or event["after"]-event["before"] > .12
                or not any(r["time"] == event["time"] and r["wall"] == event["before"] for r in rows)
                or rows[-1]["wall"] < event["after"]+duration+.35):
            raise ValueError("Missing or late switch activation")
    up = 1 if phase.startswith("up_") else -1
    begin = events[0]["after"]
    errors = []
    normal = phase.endswith(("_normal", "_restored"))
    stopping = phase.endswith("_stop")
    if "switch_pitch" in rows[0]:
        for s in rows:
            if (s["switch_pitch"] not in (0, up) or s["switch_roll"] != 0
                    or s["switch_disconnect"] not in (0, 1)):
                errors.append("unexpected switch direction")
                break
        overlap = [s for s in rows if s["wall"] > events[-1]["after"]+.2
                   and s["wall"] < min(e["before"]+e["duration"] for e in events)-.5]
        if len(overlap) < 5 or any(s["switch_pitch"] != up or s["switch_disconnect"] != int(not normal)
                                  for s in overlap):
            errors.append("missing switch overlap")
        if any(rows[-1][k] for k in SWITCHES):
            errors.append("switch still pressed")
    reference = rows[0]["trim_pitch"]
    if stopping:
        prior = [s for s in rows if s["wall"] <= events[-1]["before"]]
        reference = prior[-1]["trim_pitch"]
        if (up*(reference-rows[0]["trim_pitch"]) < .015
                or max(s["amps_pitch"] for s in prior) < .1):
            errors.append("trim not running before interrupt")
    if normal:
        selected = [r for r in rows if begin+.20 <= r["wall"] <= begin+1.55]
    elif stopping:
        selected = [r for r in rows if r["wall"] >= events[-1]["after"]+.2]
    else:
        selected = rows
    if len(selected) < 7 or selected[-1]["time"]-selected[0]["time"] < .8:
        raise ValueError("Short response interval")
    peak = max(s["amps_pitch"] for s in selected)
    travel = max(abs(s["trim_pitch"]-selected[0]["trim_pitch"]) for s in selected)
    delta = selected[-1]["trim_pitch"]-selected[0]["trim_pitch"]
    if normal:
        if delta*up < .035 or peak < .1:
            errors.append("trim did not move under power")
    else:
        if travel > .001 or abs(selected[0]["trim_pitch"]-reference) > .02:
            errors.append("trim ran while interrupted")
        if peak > .05:
            errors.append("current during interrupt")
    return dict(peak_amps=peak, travel=travel, start=reference, final=rows[-1]["trim_pitch"], errors=errors)


def switch_review(log, groups, compare):
    results, errors = {}, []
    for phase, plan in interrupt_cases():
        key, rows = next(groups, (None, []))
        if key != phase:
            raise ValueError("Unexpected switch sequence")
        result = switch_response(phase, plan, log["switches"][phase], rows)
        results[phase] = result
        errors.extend(phase+" "+error for error in result["errors"])
    if next(groups, None) is not None or set(log["switches"]) != set(results):
        raise ValueError("Unexpected switch events")
    if compare and (log["errors"] != errors or (log["status"] == "miss") != bool(errors)):
        errors.append("recorded score differs from replay")
    return dict(switches=results, errors=errors)


def run(api, args, log):
    t.load(api, args, log)
    card = e.Card(api, args, log)
    card.verify()
    api.require_datarefs(set(log["sample_refs"].values()) | set(e.REFS.values()))
    names = [*TRIM.values(), *c.YOKE.values(), c.LOCK]
    before = log["before"] = api.get_batch(names)
    if (before[c.LOCK] or any(api.get_scalar(k) for k in c.FOREIGN)
            or api.get_scalar(t.MOD+"version") != args.version or not api.get_scalar(t.PAUSED)):
        raise RuntimeError("Wrong trial, active controls or pause missing")
    if args.engine:
        api.set_dataref(READS["brake"], 1.)
        api.set_dataref(t.THROTTLE, 0.)
    t.pause(api, False, 120)
    acquired = False
    try:
        card.read("idle" if args.engine else "cold", 3.)
        if args.engine:
            card.send(e.BAT+"1_on", e.BAT+"2_on", e.GEN+"1_on", e.GEN+"2_on")
        else:
            card.send(e.BAT+"1_on", e.BAT+"2_on")
        if card.read("powered")["breakers_open"] or api.get_scalar(c.LOCK):
            raise RuntimeError("Initial control or breaker state")
        startup(card)
        api.set_dataref(c.LOCK, 1)
        acquired = True
        if args.interrupt:
            log["errors"] += interrupt_test(card)
        else:
            log["errors"] += geometry(card)
            if not args.yokes:
                log["errors"] += motors(card)
                log["errors"] += full_stroke(card)
    finally:
        try:
            wait_release(card)
            card.verify()
            if acquired:
                for name in names:
                    try:
                        api.set_dataref(name, before[name])
                    except Exception as exc:
                        log["errors"].append("restore "+name+" "+repr(exc))
                restored = log["after"] = api.get_batch(names)
                for name in names:
                    if abs(restored[name]-before[name]) > .002:
                        log["errors"].append("restore "+name)
        finally:
            e.restore(card)
    log["errors"] += log["restore_errors"]


def review(log, *, compare=True, folder=None):
    """Read only. Rebuild the geometry, motor and circuit scores from individual simulator samples."""
    trace = log["trace"]
    path = log["request"]["data"]["aircraft"]["path"]
    required = {c.LOCK, *TRIM.values(), *c.YOKE.values()}
    if (not path.startswith("Aircraft/SR20 G6 Field Trials/") or not path.endswith("/SR20_G6.acf")
            or ".." in path or "\\" in path or log["version"] < 137 or log["acf"] != path
            or log["status"] not in ("pass_pending_log_review", "miss")
            or log["sample_refs"] != (READS | SWITCHES if log["version"] >= 138 else READS)
            or log["restore_errors"] or set(log["before"]) != required or log["before"][c.LOCK]
            or set(log["after"]) != required
            or any(not abs(log["before"][k]-log["after"][k]) <= .002 for k in required)
            or any(b["time"] <= a["time"] for a, b in zip(trace, trace[1:]))):
        raise ValueError("Missing aircraft, restoration or monotonic time evidence")
    for r in trace:
        check(r, log["version"], log["engine"], log["settled_interruptions"])
        if log["version"] >= 138 and not all(math.isfinite(r[k]) for k in SWITCHES):
            raise ValueError("Missing animation telemetry")
    groups = iter((k, list(g)) for k, g in itertools.groupby(trace, lambda r: r["phase"]))
    if log.get("interrupt"):
        return switch_review(log, groups, compare)

    def take(phase):
        actual, rows = next(groups, (None, []))
        if actual != phase:
            raise ValueError(f"Expected {phase} but received {actual}")
        return rows

    errors = []
    static = 0.
    dynamic = 0.
    centers = dict(pitch=0., roll=0.)
    observe = log.get("yokes", False)
    for axes, trim, name in poses(observe):
        row, = take(name)
        if any(abs(row[p+k]-values.get(k, 0.)) > .002 for k in TRIM
               for p, values in (("trim_", trim), ("input_", axes))):
            raise ValueError("Missing commanded position at " + name)
        static = max(static, max(abs(x-y) for x, y in zip(row["surfaces"], expected(axes, trim), strict=True)))
        if name == "neutral":
            neutral = row["surfaces"]
        if " counter " in name:
            axis = name.split()[0]
            residual = max(abs(x-y) for x, y in zip(row["surfaces"], neutral, strict=True))
            centers[axis] = max(centers[axis], residual)
    if static > .05:
        errors.append("static surface mismatch")
    if observe:
        if next(groups, None) is not None or log["yoke_refs"] != YOKES:
            raise ValueError("Unexpected animation trace or bindings")
        worst = {k: max(yoke_error(r)[k] for r in trace) for k in YOKES}
        # The aerodynamic roll tab contributes up to 1% of travel even
        # at neutral grip. Its inclusion in the animation may vary by host.
        if worst["pitch"] > .002 or worst["roll"] > .012:
            errors.append("yoke and surface disagree")
        if compare and (log["errors"] != errors or (log["status"] == "miss") != bool(errors)):
            errors.append("recorded score differs from replay")
        return dict(samples=len(trace), peak_static_deg=static, max_center_offset_deg=centers,
                    worst_fraction=worst, screenshots=review_views(log, folder), errors=errors)
    motors, strokes = {}, {}
    for axis in MOTORS:
        for phase, sign, opened in (("up", 1, False), ("down", -1, False), ("open", 1, True),
                                    ("restored", 1, False)):
            label = axis+"_"+phase
            m = motors[label] = response(take(label), axis, sign, opened)
            errors.extend(label+" "+e for e in m["errors"])
    for name, sign in (("stop_up", 1), ("stop_down", -1)):
        stroke = travel(take(name), sign)
        if not stroke["passed"]:
            errors.append(name+" outside AMM pitch time")
        strokes[name] = {key: stroke[key] for key in ("lower_s", "upper_s")}
    if next(groups, None) is not None:
        raise ValueError("Unexpected extra rigging trace")
    for r in trace:
        if r["phase"] in motors or r["phase"] in strokes:
            # Readbacks may straddle a physics frame as the trim moves.
            # Compare each surface with the actual trim at that time.
            if any(abs(r["input_"+k]) > .002 for k in TRIM):
                raise ValueError("Axis command during the motor test")
            predicted = expected({}, {k: r["trim_"+k] for k in TRIM})
            dynamic = max(dynamic, max(abs(x-y) for x, y in zip(r["surfaces"], predicted, strict=True)))
    if dynamic > .1:
        errors.append("surface mismatch during trim movement")
    if any(r["roll_time"] != 10 or r["pitch_time"] != (20 if log["version"] == 137 else 10) for r in trace):
        errors.append("aircraft trim setting")
    if compare and (log["errors"] != errors or (log["status"] == "miss") != bool(errors)):
        errors.append("recorded score differs from replay")
    return dict(samples=len(trace), stationary_idle=log["engine"], peak_static_deg=static,
                peak_dynamic_deg=dynamic, max_center_offset_deg=centers, motors=motors,
                pitch_travel=strokes, errors=errors)


def main():
    if sys.argv[1:2] == ["review"]:
        p = argparse.ArgumentParser(description="Offline control geometry and trim review")
        p.add_argument("recording", type=Path, help="Recorded rigging.json")
        recording = p.parse_args(sys.argv[2:]).recording
        result = review(json.loads(recording.read_bytes()), folder=recording.parent)
        print(json.dumps(result, indent=1))
        return 2 if result["errors"] else 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--version", type=int, default=VERSION)
    parser.add_argument("--acf", required=True)
    parser.add_argument("--engine", action="store_true",
                        help="Compare at stationary idle, isolated from stopped-engine recoil")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--interrupt", action="store_true",
                       help="Isolated AP DISC test with the pitch switch before, during and after activation")
    group.add_argument("--yokes", action="store_true",
                       help="Compare the animated yoke positions to trim and the moving surfaces")
    parser.add_argument("--shots", type=Path, help="Simulator root for optional yoke screenshots")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.shots and not (args.yokes and args.engine):
        parser.error("--shots requires --engine --yokes")
    if (args.version < 137 or not args.acf.startswith("Aircraft/SR20 G6 Field Trials/")
            or ".." in args.acf or not args.acf.endswith("/SR20_G6.acf")):
        parser.error("Use a separate, joystick-disabled trial")
    args.baseline = False
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", version=args.version, trace=[], errors=[],
               sample_refs=READS | SWITCHES if args.version >= 138 else READS,
               engine=args.engine, interrupt=args.interrupt, yokes=args.yokes,
               request=e.scene(args.acf, args.engine),
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"rigging.json").open("x", encoding="utf8") as output:
        try:
            with t.XPlaneApi(args.port, timeout=60, workers=16) as api:
                run(api, args, log)
            log["status"] = "miss" if log["errors"] else "pass_pending_log_review"
            audit = review(log, compare=False, folder=args.out)
            log["errors"].extend(e for e in audit["errors"] if e not in log["errors"])
            if log["errors"]:
                log["status"] = "miss"
            print(log["status"], log["errors"])
            return 2 if log["errors"] else 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, output, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
