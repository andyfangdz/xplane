"""Repeat the normal-speed departure matrix with one airspeed-based test pilot.

A reference card supplies the case identity, never the flight inputs. Rebuild
the request locally and require agreement. Pilot inputs depend only on weight
and the same cues as the speed/rate experiments. Never replace a release run.
"""
import argparse
from contextlib import contextmanager
from functools import partial
import hashlib
import json
from pathlib import Path

import departure_returns
import rotation_rate as rate
import rotation_review
import rotation_transition as timing
import runway_gate
import runway_repeat
import takeoff


PROFILES = {3150: "moderate", 2600: "speed"}


@contextmanager
def setup(weight):
    if weight not in PROFILES or takeoff.pilot is not timing.NORMAL:
        raise ValueError("Wrong loading or occupied pilot")
    profile = PROFILES[weight]
    try:
        if profile == "speed":
            takeoff.pilot = partial(timing.commands, profile="speed")
        else:
            takeoff.pilot = partial(rate.rate_command, profile=profile)
        yield
    finally:
        takeoff.pilot = timing.NORMAL


def capture(args):
    source = args.reference
    if (args.version != 138 or args.acf not in timing.TRIALS or source.name != "takeoff.json"
            or args.out.name != source.parent.name):
        raise ValueError("Expected matching trial and departure number")
    raw = source.read_bytes()
    base = json.loads(raw)
    _, field, weight, day = args.out.name.split("-")
    weight = int(weight)
    key = field, f"takeoff-{weight}", day.upper(), False, False
    if key not in runway_repeat.conditions():
        raise ValueError("Out of schedule")
    qnh = 1013.25
    pa = takeoff.pressure_altitude(qnh, takeoff.RUNWAYS[field][4])
    oat = 15-.00198*pa if day == "isa" else float(day)
    refs = takeoff.REFS | takeoff.GEAR_MOTION | takeoff.SCREEN_REFS | {
        k: takeoff.t.MOD+k for k in ("wheels_off", "brake_phase", "gear_contact_s", "gear_contact_peak_n")}
    shared = dict(version=138, field=field, trace_refs=refs, weight_lb=weight, qnh_hpa=qnh,
                  request=takeoff.request(args.acf, oat, qnh, field), expected_pa_ft=pa,
                  requested_oat_c=oat, script_sha256=timing.file_hash(takeoff.__file__))
    if (any(base[k] != v for k, v in shared.items()) or base["acf"] != args.acf
            or base["limits_pct"] != takeoff.LIMITS or base["pilot_profile"] != "later"
            or base["light_rotation"] != "whole" or base["pilot"] != takeoff.pilot_settings(weight, "later", "whole")
            or any(base.get(k) for k in ("error", "restore_errors", "pilot_variant", "perturbations",
                                         "set", "interpolate_cue", "screen", "trial_settings"))):
        raise ValueError("Not a standard reference departure")
    args.field, args.weight, args.climb_pitch = field, weight, timing.CLIMB[weight]
    args.qnh, args.oat, args.baseline = qnh, oat, False
    args.pilot, args.light_rotation = "later", "whole"
    profile = PROFILES[weight]
    return dict(shared, status="setup_failed", trace=[], settling=[], runup=[],
                rotation_matrix=dict(profile=profile, aft_per_second=rate.RATES.get(profile, .38),
                                     release_eligible=False, reference_sha256=hashlib.sha256(raw).hexdigest(),
                                     pilot_sha256=timing.file_hash(timing.__file__),
                                     rate_sha256=timing.file_hash(rate.__file__),
                                     matrix_sha256=timing.file_hash(__file__)))


def run(args):
    log = capture(args)
    with setup(args.weight):
        args.out.mkdir(parents=True, exist_ok=False)
        with (args.out/"takeoff.json").open("x", encoding="utf8") as stream:
            try:
                with takeoff.t.XPlaneApi(args.port, timeout=60, workers=24) as api:
                    takeoff.run(api, args, log)
                if not log["pilot_variant"]:
                    raise ValueError("Diagnostic flag lost")
                frame = log["frame_review"] = takeoff.check_recorder(log, "takeoff", takeoff.LIMITS["roll_ft"])
                print(log["measured"], log["error_pct"], log["rejections"], frame, flush=True)
            except Exception as exc:
                log.update(error=repr(exc), status="rejected" if log["trace"] else "setup_failed")
                raise
            finally:
                json.dump(log, stream, allow_nan=False)
    misses = runway_gate.distance.compare(log["error_pct"])["current_misses"]
    return 0 if log["status"] == "diagnostic_only" and not frame["failures"] and not misses else 2


def examine(reference, path, original, contact, acf):
    args = argparse.Namespace(reference=reference, out=path.parent, version=138, acf=acf)
    spec = capture(args)
    card = json.loads(path.read_bytes())
    pilot = takeoff.pilot_settings(args.weight, "later", "whole")
    if (any(card[k] != v for k, v in spec.items() if k not in ("status", "trace", "runup", "settling"))
            or card["acf"] != acf or card["pilot"] != pilot | {"climb_pitch": args.climb_pitch}
            or not card["pilot_variant"] or card["status"] not in ("diagnostic_only", "rejected")
            or card["limits_pct"] != takeoff.LIMITS or card["initial_pump"] != card["after"][takeoff.REFS["pump"]]
            or any(abs(card["after"][k]-v) > .01 for k, v in card["before"].items())
            or runway_repeat.request_signature(card | {"pilot": pilot}) != original["input_sha256"]
            or timing.file_hash(path) != contact["capture_sha256"] or contact["screen"]):
        raise ValueError("Inputs, controls or replay identity changed")
    with setup(args.weight):
        result = rotation_review.examine(card)
    flags = runway_gate.check_capture(path.parent.name, "takeoff", card)
    flags += result["rejections"] + result["frame_review"]["failures"] + result["distances"]["current_misses"]
    return dict(result, failed_checks=flags, contact=contact, reference=original,
                rotation_matrix=card["rotation_matrix"])


def review(reference_roots, roots):
    baseline = runway_repeat.series(reference_roots)
    acf = f"Aircraft/SR20 G6 Field Trials/{baseline['trial']}/SR20_G6.acf"
    start = runway_repeat.startup_review.review(roots, require_samples=True)["sessions"]
    if (acf not in timing.TRIALS or not baseline["startup_ok"] or not any(s["status"] == "verified" for s in start)
            or any(s["trial"] != baseline["trial"] or s["losses"]
                   or s["status"] not in ("verified", "no_reset_observed") for s in start)):
        raise ValueError("Inconsistent installation or startup")
    original = {n: v for n, v in baseline["runs"].items() if v["point"].startswith("takeoff-") and not v["screen"]}
    seen = {v["trace_sha256"] for v in baseline["runs"].values()}
    rows = {}
    for source, root in zip(reference_roots, roots, strict=True):
        contacts = departure_returns.review(root)["cases"]
        expected = sorted(n for n in original if (source/n/"takeoff.json").is_file())
        if list(contacts) != expected or sorted(p.parent.name for p in root.glob("????-*/*.json")) != expected:
            raise ValueError("Different order, extra or missing cases")
        for name, contact in contacts.items():
            if name in rows or contact["trace_sha256"] in seen:
                raise ValueError("Repeated departure")
            rows[name] = examine(source/name/"takeoff.json", root/name/"takeoff.json", original[name], contact, acf)
            seen.add(contact["trace_sha256"])
    if len(rows) != 48 or rows.keys() != original.keys():
        raise ValueError("Incomplete takeoff matrix")
    return dict(release_eligible=False, trial=baseline["trial"], starts=start, runs=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    fly = sub.add_parser("fly")
    fly.add_argument("reference", type=Path)
    fly.add_argument("--acf", choices=sorted(timing.TRIALS), required=True)
    fly.add_argument("--version", required=True, type=int)
    fly.add_argument("--port", type=int, required=True)
    fly.add_argument("--out", required=True, type=Path)
    check = sub.add_parser("review")
    check.add_argument("--reference", type=Path, nargs=2, required=True)
    check.add_argument("--sessions", type=Path, nargs=2, required=True)
    args = parser.parse_args()
    if args.action == "fly":
        return run(args)
    result = review(args.reference, args.sessions)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 2 if any(r["failed_checks"] for r in result["runs"].values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
