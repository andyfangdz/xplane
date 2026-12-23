"""Review single flap changes from actual control, speed and surface histories.

Keep fixed-stick and speed-tracking results separate. Staged approaches have
a different pilot and are scored by go_gate.py.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

from maneuver_checks import EMPTY_FS, check_setup, offset_m, t
from maneuvers import height_dip, path_angle, rpm_response

MOMENT = t.MOD + "tune/flap_moment_half"


def cases():
    for name, cg, speed in (("first", "aft", 95), ("second", "mid", 95), ("both", "mid", 100),
                            ("path", "mid", 80), ("fixed", "mid", 81)):
        yield name, 3150, cg, speed
    for weight in (3150, 2600):
        for cg in ("fwd", "mid", "aft"):
            for name in ("fixed", "tracking"):
                yield name, weight, cg, 85


def extensions():
    """Each detent at six distinct station loads, including a pilot."""
    for weight, presets in ((3150, ("fwd", "mid", "aft")), (2600, ("pair", "rear", "bags"))):
        for cg in presets:
            for name in ("first", "second"):
                yield name, weight, cg, 95


def configuration(card, *, moment_test=False):
    a = card["args"]
    if card["mode"] == "free":
        options = {(0, 50): ("first", 8), (50, 100): ("second", 14), (0, 100): ("both", 9)}
        label, seconds = options[a["start_flaps"], a["flaps"]]
        start, end = a["start_flaps"]/100., a["flaps"]/100.
    elif card["mode"] == "go" and not a.get("staged") and not a.get("hold_power") and not a.get("ramp"):
        if a["start_flaps"] == 50 and not a["flaps"] and a.get("path_deg") is None:
            label = "tracking" if a.get("hold_kias") else "fixed"
            start, end, seconds = .5, 0., 10
        elif not a["flaps"] and not a["start_flaps"] and a.get("path_deg") == 3 and not a.get("hold_kias"):
            label, start, end, seconds = "path", 1., 0., 12
        else:
            raise ValueError("Unexpected retraction")
    else:
        raise ValueError("Expected a single flap command")
    case = (label, a["weight"], a["cg"], a["kias"])
    if case not in set(cases()).union(extensions()) or a["trim"] != .16 or a["seconds"] != seconds:
        raise ValueError("Incorrect setup or duration")
    if moment_test:
        if (label != "path" or card["status"] != "diagnostic_only" or a["set"] != [MOMENT+"=-0.22"]
                or set(card["settings_before"]) != {MOMENT}
                or not abs(card["settings_before"][MOMENT]+.25) < .0001
                or not abs(card["settings"][MOMENT]+.22) < .0001):
            raise ValueError("Expected the isolated half-flap moment diagnostic")
    elif card["status"] != "observation_pending_log_review" or a.get("set") or card.get("settings_before"):
        raise ValueError("Unexpected tuning or recording state")
    return case, start, end


def score(card, *, moment_test=False):
    case, start, end = configuration(card, moment_test=moment_test)
    check_setup(card)
    label, weight, cg, speed = case
    entry = card["entries"][-1]
    rows = [r for r in card["trace"] if r["phase"] == card["mode"]]
    duration = rows[-1]["time"] - entry["time"]
    steps = list(zip([entry] + rows, rows))
    if (not card["args"]["seconds"] <= duration <= card["args"]["seconds"]+.25
            or any(not 0 <= b["time"]-a["time"] <= .25 for a, b in steps)):
        raise ValueError("Incomplete flap observation")
    if (abs(entry["kias"]-speed) > 1.1 or abs(entry["flaps"]-start) > .005
            or abs(entry["bank"]) >= 2 or label == "path" and abs(path_angle(entry)+3.) > .06):
        raise ValueError("Invalid entry")
    expected = offset_m(weight, cg)
    for r in [entry]+rows:
        if (not all(math.isfinite(r[k]) for k in ("kias", "g", "fpm", "alt_ft", "pitch", "Q", "flaps", "rpm",
                                                  "elevator", "throttle", "trim", "time", "bank", "stalled"))
                or any(not r[k] for k in ("running", "active", "lock", "coupled", "prop_override", "throttle_override"))
                or any(r[k] for k in ("paused", "servos", "path_override", "conflict"))
                or not (r["version"] == card["version"] and r["wind_mps"] <= .3
                        and abs(r["trim"]-.16) < .002 and abs(r["cg_offset_m"]-expected) < .005
                        and abs(r["kg"]/t.KG-weight) <= 5.)):
            raise ValueError("Control ownership, trim or aircraft changed")
    change = max(abs(r["elevator"] - entry["elevator"]) for r in rows)
    if label != "tracking" and change > .002:
        raise ValueError("Stick changed during release")
    if any(abs(r["throttle"]-(entry["throttle"] if end else 1.)) > .002
           for r in rows if r["time"]-entry["time"] >= .25):
        raise ValueError("Power changed during flap movement")
    if (any((b["flaps"]-a["flaps"])*(end-start) < -.001 for a, b in steps)
            or not abs(rows[-1]["flaps"]-end) <= .005):
        raise ValueError("Unexpected flap direction or incomplete travel")
    completed = next(r for r in rows if abs(r["flaps"]-end) <= .005)
    at_six = next(r for r in rows if r["time"]-entry["time"] >= 6.)
    peak = max(rows, key=lambda s: s["pitch"])
    climb = min(r["fpm"] for r in rows)
    flags = []
    if any(r["warning"] or r["stalled"] >= .12 for r in rows):
        flags.append("warning or separation")
    if label == "tracking" and climb <= 0:
        flags.append("lost positive climb with speed feedback")
    # Compare at the same instants, retaining the original first-sample
    # six-second measurement for the historical regression.
    pitch = {}
    if card["mode"] == "free":
        for second in (2, 6, 7):
            t0 = entry["time"] + second
            a, b = next((a, b) for a, b in steps if a["time"] < t0 <= b["time"])
            fraction = (t0-a["time"])/(b["time"]-a["time"])
            pitch[str(second)] = a["pitch"] + fraction*(b["pitch"]-a["pitch"]) - entry["pitch"]
    low = min([entry]+rows, key=lambda r: r["alt_ft"])
    return dict(case=case, entry_kias=entry["kias"], entry_fpm=entry["fpm"],
                bottom_s=low["time"]-entry["time"], peak_rpm=max(r["rpm"] for r in rows),
                entry_arm_in=EMPTY_FS+entry["cg_offset_m"]/.0254,
                entry_q=entry["Q"], interpolated_pitch_change_deg=pitch,
                flap_s=completed["time"]-entry["time"], pitch6_deg=at_six["pitch"]-entry["pitch"],
                peak_pitch_deg=peak["pitch"]-entry["pitch"], peak_at_s=peak["time"]-entry["time"],
                peak_g=max(r["g"] for r in rows), peak_Q=max(r["Q"] for r in rows),
                end_pitch_deg=rows[-1]["pitch"]-entry["pitch"], end_kias=rows[-1]["kias"],
                max_speed_error=max(abs(r["kias"]-speed) for r in rows),
                end_fpm=rows[-1]["fpm"], min_fpm=climb, dip_ft=height_dip([entry]+rows),
                end_ft=rows[-1]["alt_ft"]-entry["alt_ft"], correction_pp=100.*change,
                governor=rpm_response(entry, rows) if not end else None, flags=flags)


def compare_moment(tuned, control):
    """Separate sensitivity check. Never include the altered run in the regression."""
    if any(tuned[k] != control[k] for k in ("acf", "version", "script_sha256")) or control["version"] < 137:
        raise ValueError("Expected matching 1.37+ recordings")
    results = []
    for card, half in ((tuned, -.22), (control, -.25)):
        r = score(card, moment_test=card is tuned)
        if r["case"][0] != "path":
            raise ValueError("Expected direct retraction on the three-degree path")
        entry = card["entries"][-1]
        rows = [entry] + [s for s in card["trace"] if s["phase"] == "go"]
        for s in rows:
            # Coefficients are applied before the next flight-model update.
            # Allow a small sampling offset through travel, then require
            # the commanded plateau to be present throughout the clean hold.
            f = max(0., 2.*s["flaps"]-1.)
            tolerance = .004 if s["flaps"] >= .48 else .0001
            if (not abs(s["flap_cm"]-(half+(-.40-half)*f)) < tolerance
                    or not abs(s["flap_cd"]-(.044+.018*f)) < .0006):
                raise ValueError("Flap moment or drag schedule mismatch")
        results.append(dict(half=half, entry_stick=entry["elevator"], **r))
    first, second = [c["entries"][-1] for c in (tuned, control)]
    if any(not abs(first[k]-second[k]) < tol for k, tol in
           (("kias", .25), ("fpm", 25.), ("pitch", .2), ("elevator", .01), ("throttle", .01))):
        raise ValueError("Entries differ")
    return dict(diagnostic_only=True, runs=results,
                additional_loss_ft=results[1]["dip_ft"]-results[0]["dip_ft"])


def evaluate(cards, *, matched=False):
    observations, identity, seen = [], None, set()
    required = Counter(extensions() if matched else cases())
    for name, card in cards:
        current = card["acf"], card["version"], card["script_sha256"]
        if identity and current != identity:
            raise ValueError("Mixed aircraft or scripts")
        identity = current
        result = score(card)
        if result["case"] not in required:
            raise ValueError("Unexpected case for the selected comparison")
        trace = tuple((r["time"], r["pitch"], r["kias"], r["flaps"], r["elevator"])
                      for r in card["trace"] if r["phase"] == card["mode"])
        if trace in seen:
            raise ValueError("Duplicate flight trace")
        seen.add(trace)
        observations.append(dict(card=name, **result))
    counts = Counter(row["case"] for row in observations)
    return dict(identity=identity, runs=observations, missing=list((required-counts).elements()),
                flags=[r["card"] for r in observations if r["flags"]])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--matched", action="store_true", help="Score the twelve matched 95 KIAS extensions only")
    mode.add_argument("--moment", action="store_true", help="Compare altered and restored path records in that order")
    p.add_argument("files", type=Path, nargs="+", help="Non-staged maneuver.json files")
    args = p.parse_args()
    if args.moment:
        if len(args.files) != 2:
            p.error("Supply the -0.22 diagnostic and then the nominal -0.25 recording")
        print(json.dumps(compare_moment(*(json.loads(p.read_bytes()) for p in args.files)), indent=2, allow_nan=False))
        raise SystemExit(0)
    results = evaluate(((path.parent.name, json.loads(path.read_bytes())) for path in args.files),
                       matched=args.matched)
    print(json.dumps(results, indent=2, allow_nan=False))
    raise SystemExit(int(bool(results["flags"] or results["missing"])))
