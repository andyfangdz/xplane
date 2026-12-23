"""Compare two pitch transitions in a matched, diagnostic-only takeoff series.

Keep the aircraft and rotation cues fixed. Change when the pilot transitions
to the climb reference. Each pair uses identical pitch settings. Never use
the runway, distance, height, elapsed ground roll or wheel signals as cues.
"""
import argparse
from contextlib import contextmanager, nullcontext
from functools import partial
import hashlib
import json
import math
from pathlib import Path
from statistics import median

import elevated_runway
import rotation_repeat
import rotation_review
import rotation_trial
import runway_gate
import runway_repeat
import takeoff


PROFILES = ("clock", "speed")
TRIALS = {f"Aircraft/SR20 G6 Field Trials/q138{c}/SR20_G6.acf" for c in "vu"}
CASES = rotation_trial.CASES
CLIMB = {3150: 5.4, 2600: 7.2}
NORMAL = takeoff.pilot


def blend(profile, elapsed, speed, crossing):
    if (profile not in PROFILES or not all(math.isfinite(v) for v in (elapsed, speed, crossing))
            or elapsed < 0 or crossing not in (75., 81.)):
        raise ValueError("Unexpected pitch handover")
    if profile == "clock":
        return takeoff.smoothstep((elapsed-1.9)/1.5)
    # Both POH points give approximately 6 kt from liftoff to the obstacle.
    return takeoff.smoothstep((speed-(crossing-6.-1.5))/3.)


def commands(s, rotating, climb_pitch, dt, crossing, feed, lift, *, profile, interpolated=False):
    if interpolated or profile not in PROFILES:
        raise ValueError("Use the scheduled sample-triggered pilot")
    out = NORMAL(s, rotating, climb_pitch, dt, crossing, feed, lift)
    if rotating is None:
        return out
    elapsed = s["time"]-rotating
    fraction = blend(profile, elapsed, s["kias"], crossing)
    rotation = min(4.5, 1.55 + 1.3*elapsed)
    climb = climb_pitch + takeoff.clamp(.48*(s["kias"]-crossing), 1.25 if crossing == 81 else 1.5)
    goal = rotation + (climb-rotation)*fraction
    # Both pilots use the same gradual motion, command limits and pitch-rate feedback.
    target = takeoff.smoothstep((elapsed+.04)/.65)*(
        feed + lift*(1-fraction) + .045*(goal-s["pitch"]) - (.025-.007*fraction)*s["Q"])
    pitch = s["stick_pitch"] + takeoff.clamp(target-s["stick_pitch"], .38*max(0., min(.10, dt)))
    out["pitch"] = takeoff.clamp(pitch, .9)
    return out


@contextmanager
def setup(profile, runway):
    """Limit the experimental pilot and runway selection to one capture or review."""
    if (profile not in PROFILES or takeoff.pilot is not NORMAL
            or runway not in {c[1] for c in CASES}):
        raise ValueError("Unexpected or occupied transition trial")
    with elevated_runway.alternate() if runway == "17" else nullcontext():
        try:
            takeoff.pilot = partial(commands, profile=profile)
            yield
        finally:
            takeoff.pilot = NORMAL


def schedule(reverse=False):
    """Counterbalance the order. Repeat both hot heavy conditions."""
    for index in range(1, len(CASES)+1):
        for profile in PROFILES[::-1] if (index % 2 == 0) != reverse else PROFILES:
            yield index, profile


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def capture(args):
    if (args.version != 138 or args.acf not in TRIALS or args.profile not in PROFILES
            or not 1 <= args.case <= len(CASES)):
        raise ValueError("Use a monitored V or U copy and a named diagnostic case")
    field, runway, weight, day = CASES[args.case-1]
    site = takeoff.RUNWAYS[field]
    if site[0] != runway:
        raise ValueError("Runway mismatch")
    qnh = elevated_runway.QNH
    expected = takeoff.pressure_altitude(qnh, site[4])
    oat = 15-.00198*expected if day is None else float(day)
    refs = takeoff.REFS | takeoff.GEAR_MOTION | takeoff.SCREEN_REFS | {
        k: takeoff.t.MOD+k for k in ("wheels_off", "brake_phase", "gear_contact_s", "gear_contact_peak_n")}
    args.field, args.weight, args.climb_pitch = field, weight, CLIMB[weight]
    args.qnh, args.oat, args.baseline = qnh, oat, False
    args.pilot, args.light_rotation = "later", "whole"
    return dict(status="setup_failed", version=args.version, field=field,
                request=takeoff.request(args.acf, oat, qnh, field), trace=[], settling=[], runup=[],
                trace_refs=refs, weight_lb=weight, qnh_hpa=qnh, expected_pa_ft=expected,
                requested_oat_c=oat, script_sha256=file_hash(takeoff.__file__),
                transition=dict(case=args.case, profile=args.profile, runway=runway, release_eligible=False,
                                pilot_sha256=file_hash(__file__), schedule_sha256=file_hash(rotation_trial.__file__),
                                geometry_sha256=file_hash(elevated_runway.__file__)))


def run(args):
    with setup(args.profile, CASES[args.case-1][1]):
        log = capture(args)
        args.out.mkdir(parents=True, exist_ok=False)
        with (args.out/"takeoff.json").open("x", encoding="utf8") as stream:
            try:
                with takeoff.t.XPlaneApi(args.port, timeout=60, workers=24) as api:
                    takeoff.run(api, args, log)
                if not log["pilot_variant"]:
                    raise ValueError("Variant flag lost")
                log["frame_review"] = takeoff.check_recorder(log, "takeoff", takeoff.LIMITS["roll_ft"])
                print(log["measured"], log["error_pct"], log["rejections"], log["frame_review"])
            except Exception as exc:
                log.update(error=repr(exc), status="rejected" if log["trace"] else "setup_failed")
                raise
            finally:
                json.dump(log, stream, allow_nan=False)
    distances = runway_gate.distance.compare(log["error_pct"])
    return 0 if (log["status"] == "diagnostic_only" and not log["frame_review"]["failures"]
                 and not distances["current_misses"]) else 2


def validate(card, acf, index, profile):
    args = argparse.Namespace(version=138, case=index, acf=acf, profile=profile)
    expected = capture(args)
    pilot = takeoff.pilot_settings(args.weight, "later", "whole") | {"climb_pitch": args.climb_pitch}
    if (any(card[k] != v for k, v in expected.items() if k not in ("status", "trace", "runup", "settling"))
            or card["acf"] != acf or card["pilot"] != pilot or not card["pilot_variant"]
            or card["status"] not in ("diagnostic_only", "rejected")
            or card["limits_pct"] != takeoff.LIMITS or card["initial_pump"] != card["after"][takeoff.REFS["pump"]]
            or any(abs(card["after"][k]-v) > .01 for k, v in card["before"].items())):
        raise ValueError("Wrong input, verdict or restoration in pitch transition test")


def review(root):
    start = runway_repeat.startup_review.session(root, require_samples=True)
    runway_repeat.validate_session(json.loads((root/"session.json").read_bytes()), start)
    acf = f"Aircraft/SR20 G6 Field Trials/{start['trial']}/SR20_G6.acf"
    if start["status"] == "conflict" or acf not in TRIALS:
        raise ValueError("Incorrect trial identity or startup")
    extra = {}
    if rotation_review.touchdown_frames.records(root, True, takeoff_impacts=extra):
        raise ValueError("Unexpected arrival")
    rows, seen = [], set()
    for path, init, events in rotation_review.rebound_replay.assignments(root):
        raw = path.read_bytes()
        card = json.loads(raw)
        name = path.parent.name
        index, profile = card["transition"]["case"], card["transition"]["profile"]
        if type(index) is not int or not 1 <= index <= len(CASES) or path.stem != "takeoff":
            raise ValueError("Unknown transition capture")
        runway = CASES[index-1][1]
        with setup(profile, runway):
            validate(card, acf, index, profile)
            result = rotation_review.examine(card)
            faults = runway_gate.check_capture(name, "takeoff", card)
        count = rotation_review.rebound_replay.verify_departure(card, init, events)
        faults += result["rejections"] + result["frame_review"]["failures"] + result["distances"]["current_misses"]
        digest = runway_repeat.digest(card["trace"])
        if digest in seen or count and not faults:
            raise ValueError("Repeated takeoff or lost wheel failure")
        seen.add(digest)
        rows.append(dict(result, case=index, profile=profile, name=name, aircraft=acf, runway=runway,
                         failed_checks=faults, count_returns=count, return_impacts=extra.pop(name, []),
                         trace_sha256=digest, capture_sha256=hashlib.sha256(raw).hexdigest()))
    ordered = [(r["case"], r["profile"]) for r in rows]
    if extra or ordered not in (list(schedule()), list(schedule(True))):
        raise ValueError("Incomplete or disordered comparison")
    return dict(session=root.name, log_sha256=file_hash(root/"Log.txt"), release_eligible=False,
                reverse=ordered == list(schedule(True)), rows=rows)


def paired(first, second):
    """Require a second session in reverse order. Keep all failures."""
    trials = first, second
    rows = [r for s in trials for r in s["rows"]]
    if ({s["reverse"] for s in trials} != {False, True}
            or any(s["release_eligible"] or [(r["case"], r["profile"]) for r in s["rows"]]
                   != list(schedule(s["reverse"])) for s in trials)
            or len({r["trace_sha256"] for r in rows}) != len(rows)
            or len({r["aircraft"] for r in rows}) != 1):
        raise ValueError("Use independent counterbalanced sessions on the same aircraft")
    summary = {}
    for profile in PROFILES:
        series = [dict(s, rows=[r for r in s["rows"] if r["profile"] == profile]) for s in trials]
        group = rotation_repeat.summarize(series)
        summary[profile] = dict(totals=group["totals"], conditions=group["conditions"])
    differences = []
    for s in trials:
        for i in range(0, len(s["rows"]), 2):
            a, b = sorted(s["rows"][i:i+2], key=lambda r: PROFILES.index(r["profile"]))
            differences.append(dict(case=a["case"], session=s["session"], clock=a["name"], speed=b["name"],
                                    drop_deg=b["pitch_drop_deg"]-a["pitch_drop_deg"],
                                    returns=b["count_returns"]-a["count_returns"],
                                    **{k: b["measured"][k]-a["measured"][k] for k in
                                       ("liftoff_kias", "crossing_kias", "roll_ft", "total_ft")}))
    changes = {}
    for weight in CLIMB:
        subset = [r for r in differences if CASES[r["case"]-1][2] == weight]
        changes[weight] = {k: median(r[k] for r in subset) for k in
                           ("drop_deg", "liftoff_kias", "crossing_kias", "roll_ft", "total_ft")}
    return dict(release_eligible=False, summaries=summary, speed_minus_clock=differences,
                paired_medians=changes, sessions=trials)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(required=True, dest="action")
    fly = sub.add_parser("fly", allow_abbrev=False)
    fly.add_argument("case", type=int, choices=range(1, len(CASES)+1))
    fly.add_argument("profile", choices=PROFILES)
    fly.add_argument("--acf", choices=sorted(TRIALS), required=True)
    fly.add_argument("--version", type=int, choices=[138], required=True)
    fly.add_argument("--port", type=int, required=True)
    fly.add_argument("--out", type=Path, required=True)
    sub.add_parser("review").add_argument("root", type=Path)
    sub.add_parser("compare").add_argument("roots", type=Path, nargs=2)
    args = parser.parse_args()
    if args.action == "fly":
        return run(args)
    if args.action == "compare":
        result = paired(*(review(root) for root in args.roots))
        print(json.dumps(result, indent=2, allow_nan=False))
        return 2 if any(r["failed_checks"] for s in result["sessions"] for r in s["rows"]) else 0
    result = review(args.root)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 2 if any(r["failed_checks"] for r in result["rows"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
