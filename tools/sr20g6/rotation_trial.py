"""Separate high-field and low-field rotation sensitivity trials.

Only the runway 17 variants need the capture wrapper. The other trials
use takeoff.py with explicit pilot inputs. Replay verifies the complete
ordered set, start, unchanged control law and independent counters.
"""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path

import elevated_runway as alternate
import rotation_review
import runway_gate
import runway_repeat
import takeoff

# Preselected comparison. Identical cue and climb target per weight everywhere.
PILOT = {3150: (72., 6.), 2600: (64., 7.6)}
CASES = (
    ("KSLC", "17", 3150, 30), ("KSLC", "16L", 3150, 30),
    ("KSLC", "16L", 2600, None), ("KSLC", "17", 2600, None),
    ("KSLC", "17", 2600, 30), ("KSLC", "16L", 2600, 30),
    ("KSLC", "16L", 3150, None), ("KSLC", "17", 3150, None),
    ("KSLC", "17", 3150, 30), ("KSLC", "16L", 3150, 30),
    ("KEWR", "11", 3150, None), ("KCDW", "22", 3150, 5),
    ("KCDW", "22", 2600, 5), ("KCDW", "22", 2600, 30),
)


def inputs(field, runway, weight, temperature):
    cue, pitch = PILOT[weight]
    if (field, runway, weight, temperature) not in CASES:
        raise ValueError("Unexpected condition")
    return ["rotation_trial.py" if runway == "17" else "takeoff.py", "--field", field,
            "--pilot", "later", "--light-rotation", "whole", "--weight", str(weight),
            "--rotate-kias", str(cue), "--climb-pitch", str(pitch)] + (
                ["--oat", str(temperature)] if temperature is not None else [])


def check_conditions(card, field, runway, weight, temperature, acf):
    preset = takeoff.pilot_settings(weight, "later", "whole")
    cue, pitch = PILOT[weight]
    pa = takeoff.pressure_altitude(alternate.QNH, takeoff.RUNWAYS[field][4])
    oat = 15-.00198*pa if temperature is None else temperature
    expected = takeoff.request(acf, oat, alternate.QNH, field)
    if (card["request"] != expected or card["field"] != field
            or expected["data"]["runway_start"]["runway"] != runway
            or card["weight_lb"] != weight or card["requested_oat_c"] != oat
            or card["pilot"] != dict(preset, rotate_kias=cue, climb_pitch=pitch)
            or not card["pilot_variant"] or card["status"] not in ("diagnostic_only", "rejected")):
        raise ValueError("Unmatched request or pilot")


def review(root):
    start, = runway_repeat.startup_review.review([root], require_samples=True)["sessions"]
    runway_repeat.validate_session(json.loads((root/"session.json").read_bytes()), start)
    acf = f"Aircraft/SR20 G6 Field Trials/{start['trial']}/SR20_G6.acf"
    flights = rotation_review.review(root)["results"]
    if len(flights) != len(CASES):
        raise ValueError("Incomplete pilot trial")
    for (name, row), case in zip(flights.items(), CASES, strict=True):
        card = json.loads((root/name/"takeoff.json").read_bytes())
        field, runway, weight, temperature = case
        with alternate.alternate() if runway == "17" else nullcontext():
            check_conditions(card, *case, acf)
            faults = runway_gate.check_capture(name, "takeoff", card)
        row.update(runway=runway, failed_checks=(faults + row["rejections"]
                   + row["frame_review"]["failures"] + row["distances"]["current_misses"]))
    return dict(session=root.name, release_eligible=False, cases=flights)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--review", type=Path)
    args, extra = parser.parse_known_args()
    if args.review:
        if extra:
            parser.error("Use --review alone")
        result = review(args.review)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 2 if any(r["failed_checks"] for r in result["cases"].values()) else 0

    # Accept the original driver's complete, explicit pilot arguments.
    # Keep the real --field, request and pilot_variant in its raw capture.
    allowed = [inputs(*case)[1:] for case in CASES if case[1] == "17"]
    if (len(extra) < 8 or extra[:-8] not in allowed
            or extra[-8::2] != ["--port", "--out", "--acf", "--version"]
            or extra[-1] != "138" or extra[-3] not in {
                f"Aircraft/SR20 G6 Field Trials/{k}/SR20_G6.acf" for k in runway_repeat.PLUGINS}):
        parser.error("Use the scheduled runway 17 pilot and monitored trial")
    with alternate.alternate():
        return takeoff.main()


if __name__ == "__main__":
    raise SystemExit(main())
