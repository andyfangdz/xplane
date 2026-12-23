"""Independent, diagnostic-only roundout and post-contact landing comparison.

Change just the height scale on the established flare cue and the minimum
aft command after first main contact. Preserve the ordinary pilot and limit
tables so these flights cannot enter a release series.
"""
import argparse
from contextlib import redirect_stdout
import hashlib
import io
import json
import math
import time
from pathlib import Path
from types import SimpleNamespace

import landing
import reference_transition
import rollout_response as rollout
import runway_gate
import runway_limits
import runway_repeat
import startup_review
import touchdown_frames


TRIAL = "Aircraft/SR20 G6 Field Trials/q138v/SR20_G6.acf"
HEIGHTS = (50, 40, 35, 45)
PROFILES = ("original", "full")


def schedule(reverse=False):
    """Cross each height scale and contact pilot at both temperatures."""
    rows = []
    for i, ft in enumerate(HEIGHTS):
        for j, temp in enumerate((22, 30) if i % 2 == 0 else (30, 22)):
            for profile in (PROFILES if (i+j) % 2 == 0 else PROFILES[::-1]):
                rows.append((ft, temp, profile))
    return rows[::-1] if reverse else rows


def configure(args):
    if (args.acf != TRIAL or args.version != 138
            or (args.height, args.temp, args.profile) not in schedule()):
        raise ValueError("Expected a scheduled full-flap condition on the monitored V copy")
    log = rollout.configure(args)
    args.oat = float(args.temp)
    log.update(request=landing.request(args), requested_oat_c=args.oat, roundout_ft=float(args.height),
               isa_dev_c=args.oat-(15-.00198*args.runway_ft), rollout_sha256=log["script_sha256"],
               script_sha256=rollout.digest(__file__), experiment="flare-response")
    return log


def fly(args):
    log = configure(args)
    args.out.mkdir(parents=True, exist_ok=False)
    with (args.out/"landing.json").open("x", encoding="utf8") as stream:
        try:
            with rollout.use_pilot(args.profile), landing.t.XPlaneApi(args.port, timeout=45, workers=24) as api:
                landing.run(api, args, log)
            log["frame_review"] = landing.check_recorder(log, "landing", landing.LIMITS["roll_ft"])
        except Exception as exc:
            log.update(error=repr(exc), status="rejected")
            raise
        finally:
            log["finished"] = time.time()
            json.dump(log, stream, allow_nan=False)
    flags = log["frame_review"]["failures"]
    distances = runway_limits.compare(log["comparison"]["error_pct"], log["frame_review"].get("roll_error_pct"))
    print(log["status"], flags, distances, flush=True)
    return 0 if log["status"] == "diagnostic_only" and not flags and not distances["current_misses"] else 2


def replay(log):
    """Replay decisions against the captured observations with the named height."""
    pilot = rollout.PostContact(1., False, landing.APPROACH[100], True, log["roundout_ft"],
                                landing.pressure_rate(100, "gradual"), False, profile=log["post_contact"])
    return verify_commands(log["trace"], pilot)


def verify_commands(trace, pilot):
    """Mirror landing.fly_loop timing, including ignored duplicate clock reads."""
    count, last = 0, 0.
    for s in trace:
        dt = s["time"]-last
        if dt <= 0 and "command" not in s:
            continue
        if dt <= 0 or not math.isfinite(dt) or "command" not in s or (count and dt > .18):
            raise ValueError("Unexpected pilot clock or cadence")
        want = pilot.step(s.copy(), min(dt, .15))
        if len(s["command"]) != len(want) or any(not abs(a-b) < 1e-7 for a, b in zip(s["command"], want)):
            raise ValueError("Roundout pilot replay mismatch")
        count += 1
        last = s["time"]
    if not count or pilot.contact is None or pilot.nose is None:
        raise ValueError("Missing main or nose contact")
    return count


def check_setup(log):
    args = SimpleNamespace(acf=log["acf"], version=log["version"], height=log["roundout_ft"],
                           temp=log["requested_oat_c"], profile=log["post_contact"])
    conf = configure(args)
    if any(log[k] != v for k, v in conf.items() if k not in ("status", "trace", "started")):
        raise ValueError("Changed rollout configuration")
    if (log["status"] not in ("diagnostic_only", "rejected") or log.get("error")
            or log["started"] >= log["finished"] or log.get("envelope") or log["restore_errors"]
            or log["set"] or log["perturbations"] or log["pump_before"] != log["pump_after"]
            or any(not abs(log["after"][k]-v) <= .01 for k, v in log["before"].items())
            or any(s.get("sim_rate", 1) != 1 or s.get("ground_rate", 1) != 1 for s in log["trace"])):
        raise ValueError("Invalid run, speed or restoration")
    return args.height, args.temp, args.profile


def score(name, log, impact):
    key = check_setup(log)
    count = replay(log)
    faults = runway_gate.check_capture(name, "landing", log) + runway_gate.check_skid(log, "gradual")
    copy = log.copy()
    with redirect_stdout(io.StringIO()):
        landing.score(copy)
    frame = landing.check_recorder(copy, "landing", landing.LIMITS["roll_ft"])
    if (any(log[k] != copy[k] for k in ("status", "comparison", "measurement_rejections",
                                      "gate", "threshold", "touchdown", "stop"))
            or frame != log["frame_review"] or log["comparison"]["limit_pct"] != landing.LIMITS):
        raise ValueError("Saved score and replay disagree")
    errors = copy["comparison"]["error_pct"]
    onboard = frame.get("roll_error_pct")
    if (not all(math.isfinite(errors[k]) for k in landing.LIMITS)
            or onboard is None and "incomplete frame recorder" not in frame["failures"]):
        raise ValueError("Invalid runway comparison")
    distances = runway_limits.compare(errors, onboard)
    faults.extend(copy["measurement_rejections"] + frame["failures"] + distances["current_misses"])
    trace = log["trace"]
    obs = touchdown_frames.compare(trace, impact)
    if not math.isfinite(obs["peak_g"]) or obs["peak_g"] > touchdown_frames.LIMIT_G:
        faults.append("flight-loop load")
    if any(not s["mains"] for s in impact["trace"]):
        faults.append("both mains airborne")
    td = next(i for i, s in enumerate(trace) if any(s["gear"][1:]))
    main = trace[td]
    nose = next(s for s in trace[td:] if s["gear"][0])
    peak = max((s for s in trace[:td+1] if s["time"] >= log["gate"]["time"]), key=lambda s: s["pitch"])
    alignments = reference_transition.alignments(trace)
    return dict(condition=list(key), commands=count, distance_eligible=False,
                flags=list(dict.fromkeys(faults)), error_pct=errors, onboard_pct=onboard, distances=distances,
                touchdown_kias=main["kias"], pitch_deg=main["pitch"], throttle=main["throttle"],
                peak_pitch_deg=peak["pitch"], peak_time_s=peak["time"]-impact["t"],
                nose_s=nose["time"]-main["time"], input=main["pitch_in"], first_demand=main["command"][0],
                air_ft=main["along"]-log["gate"]["along"], sink_fpm=obs["sink_fpm"], peak_g=obs["peak_g"],
                frames=impact["frames"], offsets=alignments["offsets"],
                transition={k: v["median"] for k, v in alignments["values"].items()} if alignments["offsets"] else {})


def review(root):
    startup = startup_review.session(root, require_samples=True)
    runway_repeat.validate_session(json.loads((root/"session.json").read_bytes()), startup)
    if startup["trial"] != "q138v" or startup["status"] == "conflict":
        raise ValueError("Unverified build or ownership")
    cases = []
    for name, impact in touchdown_frames.records(root, True).items():
        raw = (root/name/"landing.json").read_bytes()
        log = json.loads(raw)
        cases.append(dict(name=name, sha256=hashlib.sha256(raw).hexdigest(),
                          trace_sha256=runway_repeat.digest(log["trace"]), **score(name, log, impact)))
    order = [tuple(r["condition"]) for r in cases]
    if (order not in (schedule(), schedule(True)) or len({r["trace_sha256"] for r in cases}) != len(cases)):
        raise ValueError("Wrong order or duplicated flight")
    return dict(session=root.name, reversed=order == schedule(True), cases=cases, log_sha256=startup["log_sha256"],
                release_eligible=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    capture = sub.add_parser("fly")
    capture.add_argument("height", type=int, choices=HEIGHTS)
    capture.add_argument("temp", type=int, choices=(22, 30))
    capture.add_argument("profile", choices=PROFILES)
    capture.add_argument("--port", type=int, required=True)
    capture.add_argument("--acf", required=True)
    capture.add_argument("--version", type=int, required=True)
    capture.add_argument("--out", type=Path, required=True)
    sub.add_parser("review").add_argument("session", type=Path)
    args = parser.parse_args()
    if args.action == "fly":
        return fly(args)
    data = review(args.session)
    print(json.dumps(data, allow_nan=False, indent=2))
    return 2 if any(c["flags"] for c in data["cases"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
