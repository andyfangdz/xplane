"""Measure sensitivity to initial stick rate in the airspeed-based rotation pilot.

Only aft travel is rate limited here. The unchanged speed pilot supplies
the rotation and climb references, the easing rate and the lateral inputs.
No wheel, distance, height, field or weather feedback enters the pitch cue.
"""
import argparse
from contextlib import contextmanager
from functools import partial
import hashlib
import json
from pathlib import Path

import rotation_transition as timing
import rotation_review
import rotation_repeat
import runway_gate
import runway_repeat
import takeoff


RATES = {"moderate": .32, "slow": .28}


def rate_command(s, rotating, climb_pitch, dt, crossing, feed, lift, *, profile, interpolated=False):
    if profile not in RATES or interpolated:
        raise ValueError("Unknown rotation rate or unexpected interpolation")
    out = timing.commands(s, rotating, climb_pitch, dt, crossing, feed, lift, profile="speed")
    if rotating is not None:
        out["pitch"] = min(out["pitch"], s["stick_pitch"] + RATES[profile]*max(0., min(.10, dt)))
    return out


@contextmanager
def setup(case, profile):
    if type(case) is not int or not 1 <= case <= len(timing.CASES) or profile not in RATES:
        raise ValueError("Use a scheduled rate comparison")
    with timing.setup("speed", timing.CASES[case-1][1]):
        original = takeoff.pilot
        try:
            takeoff.pilot = partial(rate_command, profile=profile)
            yield
        finally:
            takeoff.pilot = original


def schedule(reverse=False):
    for i in range(1, len(timing.CASES)+1):
        for rate in tuple(RATES)[::-1] if (i % 2 == 0) != reverse else RATES:
            yield i, rate


def metadata(profile):
    return dict(profile=profile, aft_per_second=RATES[profile],
                script_sha256=timing.file_hash(__file__), release_eligible=False)


def capture(args):
    if args.rate not in RATES:
        raise ValueError("Invalid rate profile")
    args.profile = "speed"
    log = timing.capture(args)
    log["rate_test"] = metadata(args.rate)
    return log


def run(args):
    with setup(args.case, args.rate):
        log = capture(args)
        args.out.mkdir(parents=True, exist_ok=False)
        with (args.out/"takeoff.json").open("x", encoding="utf8") as stream:
            try:
                with takeoff.t.XPlaneApi(args.port, timeout=60, workers=24) as api:
                    takeoff.run(api, args, log)
                if not log["pilot_variant"]:
                    raise ValueError("Diagnostic pilot marker lost")
                frame = log["frame_review"] = takeoff.check_recorder(log, "takeoff", takeoff.LIMITS["roll_ft"])
                print(log["measured"], log["error_pct"], log["rejections"], frame, flush=True)
            except Exception as exc:
                log.update(error=repr(exc), status="rejected" if log["trace"] else "setup_failed")
                raise
            finally:
                json.dump(log, stream, allow_nan=False)
    misses = runway_gate.distance.compare(log["error_pct"])["current_misses"]
    return 0 if log["status"] == "diagnostic_only" and not frame["failures"] and not misses else 2


def examine(name, card, aircraft):
    case, profile = card["transition"]["case"], card["rate_test"]["profile"]
    with setup(case, profile):
        if card["rate_test"] != metadata(profile):
            raise ValueError("Changed rate or pilot")
        timing.validate(card, aircraft, case, "speed")
        result = rotation_review.examine(card)
        flags = runway_gate.check_capture(name, "takeoff", card)
    flags += result["rejections"] + result["frame_review"]["failures"] + result["distances"]["current_misses"]
    rates = [s for s in card["trace"] if result["cue_time_s"] <= s["time"] <= result["lift"]["t"]]
    if len(rates) < 2:
        raise ValueError("Missing rotation ramp")
    peak = max(rates, key=lambda s: s["stick_pitch"])
    return dict(result, name=name, case=case, profile=profile, aircraft=aircraft, failed_checks=flags,
                runway=timing.CASES[case-1][1], peak_stick=peak["stick_pitch"],
                peak_after_cue_s=peak["time"]-result["cue_time_s"],
                peak_pitch_rate=max(s["Q"] for s in rates), trace_sha256=runway_repeat.digest(card["trace"]))


def review(root):
    start = runway_repeat.startup_review.session(root, require_samples=True)
    runway_repeat.validate_session(json.loads((root/"session.json").read_bytes()), start)
    acf = f"Aircraft/SR20 G6 Field Trials/{start['trial']}/SR20_G6.acf"
    if acf not in timing.TRIALS or start["status"] == "conflict":
        raise ValueError("Unexpected installation or ownership")
    extra = {}
    if rotation_review.touchdown_frames.records(root, True, takeoff_impacts=extra):
        raise ValueError("Unexpected landing in a departure session")
    rows = []
    for path, init, events in rotation_review.rebound_replay.assignments(root):
        if path.name != "takeoff.json":
            raise ValueError("Unexpected flight")
        raw = path.read_bytes()
        card = json.loads(raw)
        row = examine(path.parent.name, card, acf)
        returns = rotation_review.rebound_replay.verify_departure(card, init, events)
        if returns and not row["failed_checks"]:
            raise ValueError("Missing wheel failure")
        rows.append(dict(row, count_returns=returns, capture_sha256=hashlib.sha256(raw).hexdigest(),
                         return_impacts=extra.pop(row["name"], [])))
    order = [(r["case"], r["profile"]) for r in rows]
    if (extra or order not in (list(schedule()), list(schedule(True)))
            or len({r["trace_sha256"] for r in rows}) != len(rows)):
        raise ValueError("Missing, duplicated or out-of-order takeoff")
    return dict(session=root.name, reverse=order == list(schedule(True)), log_sha256=start["log_sha256"],
                release_eligible=False, rows=rows)


def paired(first, second):
    sessions = (first, second)
    rows = first["rows"]+second["rows"]
    if ({s["reverse"] for s in sessions} != {True, False}
            or any(s["release_eligible"] or [(r["case"], r["profile"]) for r in s["rows"]]
                   != list(schedule(s["reverse"])) for s in sessions)
            or len({r["trace_sha256"] for r in rows}) != len(rows) or len({r["aircraft"] for r in rows}) != 1):
        raise ValueError("Require independent sessions in opposite orders on the same installation")
    results = {}
    for label in RATES:
        samples = [dict(s, rows=[r for r in s["rows"] if r["profile"] == label]) for s in sessions]
        results[label] = rotation_repeat.summarize(samples)
    return dict(release_eligible=False, comparisons=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    fly = sub.add_parser("fly")
    fly.add_argument("case", type=int, choices=range(1, len(timing.CASES)+1))
    fly.add_argument("rate", choices=RATES)
    fly.add_argument("--acf", choices=sorted(timing.TRIALS), required=True)
    fly.add_argument("--version", required=True, type=int)
    fly.add_argument("--port", type=int, required=True)
    fly.add_argument("--out", required=True, type=Path)
    sub.add_parser("review").add_argument("session", type=Path)
    sub.add_parser("compare").add_argument("sessions", type=Path, nargs=2)
    args = parser.parse_args()
    if args.action == "fly":
        return run(args)
    sessions = [review(args.session)] if args.action == "review" else [review(r) for r in args.sessions]
    data = sessions[0] if len(sessions) == 1 else paired(*sessions)
    print(json.dumps(data, indent=2, allow_nan=False))
    return 2 if any(r["failed_checks"] for s in sessions for r in s["rows"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
