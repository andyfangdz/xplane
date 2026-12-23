"""Replay the 40 s staged go-around comparison. Simulator test pilots only."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

from airframe import EMPTY_FS
from maneuver_checks import centered_entry, check_setup, offset_m
from maneuvers import LOADS, c, climb_gate, climb_reference, height_dip, path_angle, t


def score(card):
    a = card["args"]
    if (card["mode"] != "go" or card["status"] != "observation_pending_log_review"
            or a["set"] or not a["staged"] or a["hold_power"] or a["hold_kias"]
            or (a["path_deg"], a["ramp"], a["seconds"], a["kias"], a["accel"], a["trim"])
            != (3, 3, 40, 80, .8, .16)):
        raise ValueError("Expected the nominal staged go-around at default aircraft settings")
    check_setup(card)
    weight, cg = a["weight"], a["cg"]
    entry = card["entries"][-1]
    if a.get("center_entry") and centered_entry(card, 80.) != entry:
        raise ValueError("Go-around started away from the trimmed entry")
    trim = entry["trim"] if a.get("center_entry") else .16
    rows = [entry] + [r for r in card["trace"] if r["phase"] == "go"]
    if (not 40 <= rows[-1]["time"]-entry["time"] < 40.25
            or any(not 0 < b["time"]-r["time"] <= .21 for r, b in zip(rows, rows[1:]))):
        raise ValueError("Incomplete go-around or trace gap")
    if any(not math.isfinite(r[k]) for r in rows for k in (
            "alt_ft", "fpm", "kias", "tas_mps", "throttle", "flaps", "rpm", "g", "bank",
            "trim", "kg", "cg_offset_m", "stalled", "wind_mps", "elevator")):
        raise ValueError("Non-finite go-around measurement")
    expected_cg = offset_m(weight, cg)
    if any(r["version"] != card["version"] or r["kg"] <= 0 or abs(r["kg"]/t.KG - weight) > 5.
           or abs(r["cg_offset_m"] - expected_cg) >= .005
           or abs(r["trim"]-trim) > .001 or r["wind_mps"] > .3
           or any(r[k] != 1 for k in ("running", "lock", "active", "coupled",
                                      "throttle_override", "prop_override"))
           or any(r[k] != 0 for k in ("paused", "servos", "conflict", "path_override")) for r in rows):
        raise ValueError("Unexpected weight, trim, wind or control ownership")
    if (abs(entry["kias"] - 80.) > .8 or entry["tas_mps"] <= 0 or abs(path_angle(entry)+3.) > .05
            or abs(entry["bank"]) >= 2. or abs(entry["flaps"]-1.) > .005):
        raise ValueError("Unstable or misconfigured entry")
    half = next((i for i, r in enumerate(rows) if r["throttle"] >= .999), None)
    clean = next((i for i, r in enumerate(rows) if climb_gate(r, entry)), None)
    retracted = next((i for i, r in enumerate(rows) if r["flaps"] <= .005), None)
    if (None in (half, clean, retracted) or not 0 < half < clean < retracted
            or not 2.98 <= rows[half]["time"] - entry["time"] <= 3.42
            or any(r["throttle"] < .999 for r in rows[half:])
            or any(r["flaps"] < .995 for r in rows[:half+1])
            or any(b["flaps"] > r["flaps"] + .001 for r, b in zip(rows, rows[1:]))
            or any(r["flaps"] > .005 for r in rows[retracted:])):
        raise ValueError("Power and flap sequence invalid")
    for i, label in ((half, "half_at_s"), (clean, "clean_at_s")):
        if not math.isclose(rows[i]["time"]-entry["time"], card["summary"][label], abs_tol=1.e-5):
            raise ValueError("Recorded command disagrees with flown sequence")
    arrest = a.get("arrest_sink", False)
    smooth = a["smooth_climb"]
    if (arrest and not smooth) or a["damping"] != (.12 if smooth else .04):
        raise ValueError("Expected original, smooth, or smooth with sink arrest")
    active = arrest
    for i, r in enumerate(rows[1:], 1):
        active = active and r["fpm"] < 0 and i < clean
        target, rate = 81., 0.
        if smooth:
            target, rate = climb_reference(r["time"]-rows[retracted]["time"], .8)
        elif i >= clean:
            target = min(96., 81. + .8*(r["time"]-rows[clean]["time"]))
        if (r.get("arrest_sink", False) != active or r["damping"] != (.04 if i < clean else a["damping"])
                or not math.isclose(r["target_kias"], target, abs_tol=.001)
                or not math.isclose(r["target_rate_kt_s"], rate, abs_tol=.001)):
            raise ValueError("Pilot schedule differs from selected technique")
    early = rows[:clean+1]
    # The indicated vertical speed can lag the elevation minimum.
    # Keep both timestamps relative to power application.
    bottom = min(early, key=lambda r: r["alt_ft"])
    loss = entry["alt_ft"] - bottom["alt_ft"]
    speed = min(r["kias"] for r in early)
    later = rows[clean:]
    dip = height_dip(later)
    minimum = min(r["fpm"] for r in later)
    end = rows[-1]
    rpm = max(r["rpm"] for r in rows)
    load = max(r["g"] for r in rows)
    failures = [name for name, failed in (
        ("initial loss", loss > 15.), ("entry speed", speed < 77.),
        ("secondary descent", dip > 0. or minimum <= 0.),
        ("final speed", not 94. <= end["kias"] <= 98.),
        ("stall or warning", any(r["warning"] or r["stalled"] >= .12 for r in rows)),
        ("governor", rpm >= 2710.), ("peak load", load > 1.3)) if failed]
    return dict(pilot="arrest" if arrest else "smooth" if smooth else "original",
                weight_lb=weight, cg=cg, entry_arm_in=EMPTY_FS+entry["cg_offset_m"]/.0254,
                initial_loss_ft=loss, initial_min_kias=speed, entry_trim=trim, entry_stick=entry["elevator"],
                initial_bottom_s=bottom["time"]-entry["time"], indicated_at_bottom_fpm=bottom["fpm"],
                first_climb_s=next(r["time"]-entry["time"] for r in rows if r["fpm"] > 0),
                dip_ft=dip, clean_min_fpm=minimum, end_kias=end["kias"], end_fpm=end["fpm"],
                peak_rpm=rpm, peak_g=load, stick_change=max(abs(r["elevator"]-entry["elevator"]) for r in rows),
                failures=failures)


def evaluate(cards):
    """Require both controls, four loadings and a repeat. Keep every result."""
    identity, results, seen, traces = None, [], set(), set()
    for name, card in cards:
        key = (card["acf"], card["version"], card["script_sha256"], card["args"].get("center_entry", False))
        identity = identity or key
        if key != identity or name in seen:
            raise ValueError("Duplicate run or mixed aircraft, version or script")
        seen.add(name)
        results.append(dict(run=name, **score(card)))
        trace = tuple((r["time"], r["kias"], r["alt_ft"], r["bank"], r["throttle"], r["kg"])
                      for r in card["trace"] if r["phase"] == "go")
        if trace in traces:
            raise ValueError("Duplicate go-around trace")
        traces.add(trace)
    required = Counter({("original", 3150, "aft"): 1, ("smooth", 3150, "aft"): 1,
                        ("arrest", 3150, "aft"): 2, ("arrest", 3150, "mid"): 1,
                        ("arrest", 2600, "mid"): 1, ("arrest", 2600, "aft"): 1})
    observed = Counter((r["pilot"], r["weight_lb"], r["cg"]) for r in results)
    missing = list((required-observed).elements())
    return dict(identity=identity, missing=missing, runs=results,
                arrest_series_passed=not missing and not any(
                    r["failures"] for r in results if r["pilot"] == "arrest"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cards", nargs="+", type=Path, help="Staged maneuver.json files")
    args = parser.parse_args()
    try:
        report = evaluate((p.parent.name, json.loads(p.read_bytes())) for p in args.cards)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, IndexError, TypeError, ArithmeticError) as exc:
        parser.error(f"Invalid go-around evidence ({exc})")
    raise SystemExit(int(not report["arrest_series_passed"]))
