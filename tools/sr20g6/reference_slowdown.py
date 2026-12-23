"""Compare pitch changes during deceleration using one-second observations.

Anchor each approach to its own preceding stable pitch, then compare
descending IAS crossings. No contact flag, inferred touchdown time or
load estimate. The simulator provides 25 sampling phases per exercise.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median

import reference_garmin as gifd
import reference_runway as runway


SPEEDS = (72, 68, 64, 60, 56)


def observed(segment, initial, roll):
    """Interpolate only between adjacent one-second readings bracketing IAS."""
    if len(segment) < 2 or not math.isfinite(initial) or not math.isfinite(roll):
        raise ValueError("Invalid pitch reference")
    if (not all(math.isfinite(r[k]) for r in segment for k in ("kias", "bank", "pitch", "gs_kt"))
            or any(abs(r["bank"]) > 10 for r in segment)):
        return "attitude", None
    prior = segment[0]["kias"]
    for a, b in zip(segment, segment[1:]):
        if b["kias"] > prior+3.:
            return "accelerating", None
        if a["kias"] - b["kias"] > 6.:
            return "coarse", None
        prior = min(prior, b["kias"])
    times, pitch = {}, {}
    for speed in SPEEDS:
        for i, (a, b) in enumerate(zip(segment, segment[1:])):
            if a["kias"] >= speed > b["kias"]:
                f = (a["kias"]-speed)/(a["kias"]-b["kias"])
                times[speed] = i+f
                pitch[speed] = (1-f)*a["pitch"]+f*b["pitch"]
                break
        else:
            return "missing", None
    if any(times[a] >= times[b] for a, b in zip(SPEEDS, SPEEDS[1:])):
        return "order", None
    data = {"approach_deg": initial, "roll_deg": roll, "approach_minus_roll_deg": initial-roll,
            "duration_s": times[56]-times[72], "rise_72_64_deg": pitch[64]-pitch[72],
            "rise_64_56_deg": pitch[56]-pitch[64]}
    for speed in SPEEDS:
        data[f"pitch_{speed}_deg"] = pitch[speed]
        data[f"rise_{speed}_deg"] = pitch[speed]-initial
        data[f"above_roll_{speed}_deg"] = pitch[speed]-roll
    return "retained", data


def paired(rows, i):
    """Reuse the original final and rollout windows before any new filters."""
    span = rows[i-45:i-6]
    if i < 45 or sum(75 <= r["kias"] <= 85 and -800 <= r["fpm"] <= -160
                     and abs(r["bank"]) <= 10 for r in span) < 5:
        return None
    hold = gifd.approach_hold(span)
    if not hold:
        return None
    ref = gifd.landing_change(gifd.point(hold), rows[i:i+21])
    if not ref:
        return None
    start = next(n for n in range(i-45, i-6) if rows[n] is hold[-1])
    return ref, rows[start:i+1]


def windows(file, counts):
    for rows in gifd.continuous(file):
        for i, row in enumerate(rows):
            if (not gifd.arrival(rows, i) or not -500 <= row["pa_ft"] <= 500
                    or not 17 <= row["oat_c"] <= 27):
                continue
            original = paired(rows, i)
            if not original:
                continue
            ref, segment = original
            yield "baseline", ref
            flag, change = observed(segment, ref["approach_deg"], ref["rollout_deg"])
            if change:
                yield "slowdown", change
            else:
                counts["excluded_"+flag] += 1


def simulated(card):
    runway.checks("landing", card)
    profiles = []
    counts = Counter()
    for n in range(25):
        rows = runway.grid(card["trace"], n/25)
        i = next((i for i in range(1, len(rows)) if rows[i-1]["kias"] >= 52 > rows[i]["kias"]), None)
        original = paired(rows, i) if i is not None else None
        if not original:
            counts["unpaired"] += 1
            continue
        ref, segment = original
        flag, change = observed(segment, ref["approach_deg"], ref["rollout_deg"])
        counts[flag] += 1
        if change:
            profiles.append(change)
    return dict(weight_lb=card.get("weight_lb", 3150), cg=card.get("cg", "standard"),
                counts=dict(counts), phases=len(profiles),
                readings={k: dict(median=median(p[k] for p in profiles), low=min(p[k] for p in profiles),
                                  high=max(p[k] for p in profiles)) for k in profiles[0]} if profiles else {})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sources = p.add_mutually_exclusive_group(required=True)
    sources.add_argument("--roots", nargs="+", type=Path)
    sources.add_argument("--sim", nargs="+", type=Path)
    args = p.parse_args()
    if args.roots:
        data = gifd.aggregate(args.roots, windows)
    else:
        data = [simulated(json.loads(path.read_bytes())) for path in args.sim]
    print(json.dumps(data, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
