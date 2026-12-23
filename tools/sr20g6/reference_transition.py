"""Separate an earlier pitch peak from a fast change in a one-second log.

Start at the first sample below 72 KIAS on the matched final. End at
the first sample at or below 40 kt groundspeed in the matched rollout.
This covers a later attitude change without inferring tire contact.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median

import reference_garmin as gifd
import reference_slowdown as slow


def profile(rows, index, ref, segment):
    """Measure actual one-second changes without differentiating interpolated data."""
    begin = next(i for i in range(1, len(segment))
                 if segment[i-1]["kias"] >= 72 > segment[i]["kias"])
    end = next(i for i, r in enumerate(rows[index:index+21]) if r["gs_kt"] <= 40)
    tail = rows[index:index+end+1]
    if any(not all(math.isfinite(r[k]) for k in ("pitch", "bank", "gs_kt"))
           or abs(r["bank"]) > 10 for r in tail):
        return "roll_attitude", None
    if any(b["gs_kt"] > a["gs_kt"]+3 for a, b in zip(tail, tail[1:])):
        return "roll_acceleration", None
    # segment[-1] is the first sample below 52 KIAS. Include it exactly once.
    part = segment[begin:-1] + tail
    crossing = len(segment)-1-begin
    if len(part) < 4 or crossing < 2 or part[crossing] is not rows[index]:
        return "short", None
    pitch = [r["pitch"] for r in part]
    peak = max(range(len(part)), key=pitch.__getitem__)
    lower = max(range(1, len(part)), key=lambda i: pitch[i-1]-pitch[i])
    return "retained", dict(
        seconds=len(part)-1, peak_pitch_deg=pitch[peak],
        above_approach_deg=pitch[peak]-ref["approach_deg"],
        above_roll_deg=pitch[peak]-ref["rollout_deg"],
        peak_to_52_s=crossing-peak, peak_to_lowest_deg=pitch[peak]-min(pitch[peak:]),
        largest_loss_deg=pitch[lower-1]-pitch[lower],
        largest_two_second_loss_deg=max(a-b for a, b in zip(pitch, pitch[2:])),
        loss_end_before_52_s=crossing-lower,
        at_52_above_roll_deg=pitch[crossing]-ref["rollout_deg"],
    )


def samples(rows, index, counts):
    pair = slow.paired(rows, index)
    if not pair:
        return
    ref, segment = pair
    yield "baseline", ref
    reason, change = slow.observed(segment, ref["approach_deg"], ref["rollout_deg"])
    if change is None:
        counts["excluded_"+reason] += 1
        return
    yield "slowdown", change
    reason, data = profile(rows, index, ref, segment)
    if data is None:
        counts["transition_excluded_"+reason] += 1
        return
    yield "transition", data


def windows(file, counts):
    for rows in gifd.continuous(file):
        for i, row in enumerate(rows):
            if (gifd.arrival(rows, i) and -500 <= row["pa_ft"] <= 500
                    and 17 <= row["oat_c"] <= 27):
                yield from samples(rows, i, counts)


def alignments(trace):
    """Apply only after the relevant runway or changed-pilot checks."""
    counts, data = Counter(), []
    for offset in range(25):
        rows = slow.runway.grid(trace, offset/25)
        index = next((i for i in range(1, len(rows))
                      if rows[i-1]["kias"] >= 52 > rows[i]["kias"]), None)
        if index is None:
            counts["missing_crossing"] += 1
            continue
        phases = dict(samples(rows, index, counts))
        if not phases:
            counts["unpaired"] += 1
        elif "transition" in phases:
            data.append(phases["transition"])
    if len(data) + sum(counts.values()) != 25:
        raise ValueError("Inconsistent sampling phases")
    return dict(offsets=len(data), exclusions=dict(counts),
                values={k: dict(low=min(r[k] for r in data), median=median(r[k] for r in data),
                                high=max(r[k] for r in data)) for k in data[0]} if data else {})


def simulated(card):
    slow.runway.checks("landing", card)
    return alignments(card["trace"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--roots", type=Path, nargs="+")
    group.add_argument("--sim", type=Path, nargs="+")
    args = parser.parse_args()
    output = (gifd.aggregate(args.roots, windows) if args.roots else
              [simulated(json.loads(p.read_bytes())) for p in args.sim])
    print(json.dumps(output, allow_nan=False, indent=2))
