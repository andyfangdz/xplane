"""Plan and review handling-only roundout trials using the surveyed threshold.

Use the centre of the loaded runway at station zero. Field elevation and
departure weather inputs stay independent of the approach height reference.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from types import SimpleNamespace

import arrival_surface
from flare_transition import verify_commands, TRIAL
import landing
import landing_conditions
import landing_envelope
import runway_repeat
import runway_survey
import startup_review
import touchdown_frames
import wheel_spin


FIELDS = ("KHPN", "KCDW", "KEWR")
HEIGHTS = (50, 40, 35, 45)


def schedule(reverse=False):
    rows = [(site, h) for i, h in enumerate(HEIGHTS)
            for site in (FIELDS if i % 2 == 0 else FIELDS[::-1])]
    return rows[::-1] if reverse else rows


def threshold(profiles, field):
    """The landing driver blends to radar height shortly before the threshold."""
    if field not in FIELDS:
        raise ValueError("Unscheduled runway")
    rw = landing_conditions.RUNWAYS[field]
    profile = profiles[field]
    lanes = profile["lanes_ft"]
    values = lanes[0] if 0 in lanes else lanes["0"]
    if (profile["runway"] != rw.runway or not values or not math.isfinite(values[0])
            or abs(values[0]-rw.elevation_ft) > 50):
        raise ValueError("Wrong runway or missing threshold measurement")
    seed = round(values[0], 2)
    if seed == 173.7 and field != "KCDW":
        raise ValueError("Height collides with the driver's default value")
    return seed


def profiles_from(survey):
    if survey["version"] != 138 or survey.get("field", "KCDW") != "KCDW":
        raise ValueError("Use the local three-airport survey on 1.38")
    return runway_survey.review(survey)["profiles"]


def plan(survey, reverse=False):
    """Return driver arguments before the harness-supplied port, build and destination."""
    profiles = profiles_from(survey)
    for field, ft in schedule(reverse):
        yield ["landing.py", "--envelope", "--pilot", "later", "--maximum",
               "--brake-profile", "gradual", "--field", field, "--weight", "3150", "--cg", "mid",
               "--crosswind-kt", "0", "--roundout-ft", str(ft),
               "--runway-ft", f"{threshold(profiles, field):.2f}"]


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def configured(card, profiles):
    field, height = card["field"], card["roundout_ft"]
    seed = threshold(profiles, field)
    args = SimpleNamespace(field=field, acf=TRIAL, runway_ft=seed, offset=0.)
    if ((field, height) not in schedule() or card["acf"] != TRIAL or card["version"] != 138
            or not card["envelope"] or card["weight_lb"] != 3150 or card["cg"] != "mid"
            or card["crosswind_kt"] or card["requested_oat_c"] is not None or card["qnh_hpa"] is not None
            or card["isa_dev_c"] or card["runway_ft"] != seed or card["request"] != landing.request(args)
            or card["pilot_variant"] != (height != landing.roundout_height("later", 100))
            or card["script_sha256"] != file_sha(landing.__file__)
            or card["conditions_sha256"] != file_sha(landing_conditions.__file__)
            or not card["started"] < card["finished"]
            or any(s["sim_rate"] != 1 or s["ground_rate"] != 1 for s in card["trace"])):
        raise ValueError("Unexpected setup, speed, driver or approach reference")
    return field, height


def score(name, card, impact, profiles):
    field, height = configured(card, profiles)
    pilot = landing.Pilot(1., False, landing.APPROACH[100], True, height,
                          landing.pressure_rate(100, "gradual"), False)
    count = verify_commands(card["trace"], pilot)
    replay = card.copy()
    result = landing_envelope.evaluate(name, replay, impact)
    for key in ("status", "gate", "threshold", "touchdown", "stop", "comparison",
                "handling", "measurement_rejections", "braking"):
        if card[key] != replay[key]:
            raise ValueError("Changed measurement "+key)
    if landing.landing_contact(replay) != card["frame_review"]:
        raise ValueError("Changed wheel contact record")
    wheel = wheel_spin.evidence(card["trace"], impact)
    if wheel["samples"] != len(result["skid_history"]["events"]):
        raise ValueError("Inconsistent wheel flags")
    quick = {k: v for k, v in wheel.items() if k != "events"}
    approach = landing_envelope.approach_reference(replay, profiles[field])
    surface = arrival_surface.arrival(replay, impact, profiles)
    if abs(result["corrected_sink_fpm"]-surface["corrected_sink_fpm"]) > 1e-5:
        raise ValueError("Independent frame motion mismatch")
    gate_time = card["gate"]["time"]
    main = card["touchdown"]
    flare = [s for s in card["trace"] if gate_time <= s["time"] <= main["time"]]
    peak = max(flare, key=lambda s: s["pitch"])
    # Report the last fully airborne sample separately from the frame at contact.
    prev = next(s for s in reversed(flare) if s["time"] < impact["t"] and not any(s["gear"]))
    return dict(name=name, field=field, height=height, commands=count,
                flags=result["failures"], wheel=quick, returns=result["wheel_returns"],
                approach=approach, surface=surface, frames=result["frames"],
                kias=main["kias"], stick=prev["pitch_in"], pitch=main["pitch"], throttle=main["throttle"],
                peak_deg=peak["pitch"], peak_s=peak["time"]-impact["t"],
                peak_agl=peak["agl"], last_airborne_fpm=prev["fpm"],
                gate_to_main_s=impact["t"]-gate_time, trace_sha256=runway_repeat.digest(card["trace"]))


def review(root, survey_path):
    survey = survey_path.read_bytes()
    profiles = profiles_from(json.loads(survey))
    start = startup_review.session(root, require_samples=True)
    runway_repeat.validate_session(json.loads((root/"session.json").read_bytes()), start)
    if start["trial"] != "q138v" or start["status"] == "conflict":
        raise ValueError("Unexpected aircraft or controls")
    cases = []
    for name, impact in touchdown_frames.records(root, required=True).items():
        raw = (root/name/"landing.json").read_bytes()
        cases.append(dict(sha256=hashlib.sha256(raw).hexdigest(), **score(name, json.loads(raw), impact, profiles)))
    order = [(r["field"], r["height"]) for r in cases]
    if order not in (schedule(), schedule(True)) or len({r["trace_sha256"] for r in cases}) != len(order):
        raise ValueError("Missing flight, unexpected order or duplicate trace")
    return dict(session=root.name, survey_sha256=hashlib.sha256(survey).hexdigest(), reversed=order == schedule(True),
                log_sha256=start["log_sha256"], cases=cases, release_eligible=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("survey", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--plan", action="store_true")
    group.add_argument("--session", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.plan:
        print(json.dumps(list(plan(json.loads(args.survey.read_bytes()), args.reverse)), indent=1))
        return 0
    if args.reverse:
        parser.error("The review reads order from the flown series")
    result = review(args.session, args.survey)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 2 if any(c["flags"] for c in result["cases"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
