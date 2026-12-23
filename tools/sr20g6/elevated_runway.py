"""Run the four standard high-field takeoffs on alternate simulated pavement.

This dedicated diagnostic keeps KSLC 16L as the normal runway. Never merge
these starts into the regular runway series. Use a separate test session.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path

import rotation_review
import runway_gate
import runway_repeat
import runway_survey
import takeoff


ALTERNATE = runway_survey.SALT_LAKE["17"]
FIELD = ALTERNATE.airport
QNH = 1013.25


@contextmanager
def alternate():
    """Scope the alternate geometry to a single-process capture or replay."""
    original = takeoff.RUNWAYS[FIELD]
    if original[0] != "16L":
        raise ValueError("Unexpected primary runway")
    try:
        takeoff.RUNWAYS[FIELD] = (ALTERNATE.runway, ALTERNATE.threshold_latitude,
                                  ALTERNATE.threshold_longitude, ALTERNATE.heading_true_deg,
                                  ALTERNATE.elevation_ft)
        yield
    finally:
        takeoff.RUNWAYS[FIELD] = original


def capture(acf, version, weight, day):
    if (version != 138 or acf not in {f"Aircraft/SR20 G6 Field Trials/{p}/SR20_G6.acf"
                                     for p in runway_repeat.PLUGINS}
            or weight not in (2600, 3150) or day not in ("ISA", "30")):
        raise ValueError("Expected a monitored 1.38 trial and one of four original cases")
    expected = takeoff.pressure_altitude(QNH, ALTERNATE.elevation_ft)
    oat = 15 - .00198*expected if day == "ISA" else 30.
    with alternate():
        request = takeoff.request(acf, oat, QNH, FIELD)
    refs = takeoff.REFS | takeoff.GEAR_MOTION | takeoff.SCREEN_REFS | {
        key: takeoff.t.MOD+key for key in ("wheels_off", "brake_phase", "gear_contact_s", "gear_contact_peak_n")}
    return dict(status="setup_failed", version=version, field=FIELD, request=request,
                trace=[], settling=[], runup=[], trace_refs=refs, weight_lb=weight,
                qnh_hpa=QNH, expected_pa_ft=expected, requested_oat_c=oat,
                script_sha256=hashlib.sha256(Path(takeoff.__file__).read_bytes()).hexdigest(),
                pavement=dict(release_eligible=False, day=day, runway=ALTERNATE.runway,
                              sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))


def review(root):
    """Check the aircraft, every pilot command, motion and full contact history."""
    start, = runway_repeat.startup_review.review([root], require_samples=True)["sessions"]
    runway_repeat.validate_session(json.loads((root/"session.json").read_bytes()), start)
    actual = f"Aircraft/SR20 G6 Field Trials/{start['trial']}/SR20_G6.acf"
    rotations = rotation_review.review(root)["results"]
    cards = list(runway_gate.load_session(root, require_impacts=True))
    if len(cards) != 4 or set(rotations) != {name for name, _, _ in cards}:
        raise ValueError("Expected exactly four monitored takeoffs")
    for name, kind, card in cards:
        if (kind != "takeoff" or card["acf"] != actual or card["pilot_variant"]
                or card["pilot_profile"] != "later" or card["light_rotation"] != "whole"):
            raise ValueError("Flight setup mismatch")
        expected = capture(actual, card["version"], card["weight_lb"], card["pavement"]["day"])
        if any(card[key] != value for key, value in expected.items()
               if key not in ("status", "trace", "settling", "runup")):
            raise ValueError("Altered test settings or code")
    with alternate():
        report = runway_gate.evaluate(cards)
    if report["elevated"]["missing"] or len(report["runs"]) != 4:
        raise ValueError("Incomplete high-field comparison")
    for row, (name, _, card) in zip(report["runs"], cards, strict=True):
        motion = rotations[name]
        if (row["run"] != name or row["day"] != card["pavement"]["day"]
                or row["contact"]["flight_loop_departures"] != 1+motion["count_returns"]):
            raise ValueError("Condition or liftoff count mismatch")
        row.update(grade_pct=motion["measured"]["slope_pct"], verified_commands=motion["verified_commands"],
                   pitch_drop_deg=motion["pitch_drop_deg"], last_lift=motion["final_lift"])
    return dict(session=root.name, aircraft=actual, field=FIELD, runway=ALTERNATE.runway,
                release_eligible=False, runs=report["runs"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--review", type=Path, help="Offline validation of an alternate session")
    p.add_argument("--acf")
    p.add_argument("--port", type=int)
    p.add_argument("--out", type=Path)
    p.add_argument("--version", type=int)
    p.add_argument("--weight", type=int, choices=(2600, 3150))
    p.add_argument("--day", choices=("ISA", "30"))
    args = p.parse_args()
    if args.review:
        result = review(args.review)
        print(json.dumps(result, allow_nan=False, indent=2))
        return 2 if any(row["failures"] for row in result["runs"]) else 0
    if not all((args.port, args.out, args.acf, args.version, args.weight, args.day)):
        p.error("Specify port, output, trial path, version, weight and day")
    log = capture(args.acf, args.version, args.weight, args.day)
    args.baseline, args.pilot, args.light_rotation, args.qnh = False, "later", "whole", QNH
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out/"takeoff.json").open("x", encoding="utf8") as stream:
        try:
            with alternate(), takeoff.t.XPlaneApi(args.port, timeout=60, workers=24) as api:
                takeoff.run(api, args, log)
            log["frame_review"] = takeoff.check_recorder(log, "takeoff", takeoff.LIMITS["roll_ft"])
            print("Alternate pavement only", log["measured"], log["error_pct"], log["rejections"])
        except Exception as exc:
            log.update(error=repr(exc), status="rejected" if log["trace"] else "setup_failed")
            raise
        finally:
            json.dump(log, stream, indent=2)
    return 2 if (log["status"] != "within_tolerance_pending_log_review"
                 or log["frame_review"]["failures"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
