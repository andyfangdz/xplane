"""Compare native main spring curves at recorded wheel positions and rates.

This is a fixed-motion sensitivity check. It cannot predict how a different
strut would change the motion. Only actual flights count for release.
"""
import argparse
import hashlib
import json
from pathlib import Path
import math

from departure_log import departures


def curve(acf):
    keys = ("strut_preload_def", "strut_max_wgt_def", "strut_preload_frc", "strut_max_wgt_frc", "damp")
    fields = {}
    for line in acf.splitlines():
        if line.startswith(("P _gear/1/_", "P _gear/2/_")):
            parts = line.split()
            if len(parts) == 3:
                fields[parts[1]] = parts[2]
    def leg(index):
        return tuple(float(fields[f"_gear/{index}/_{key}"]) for key in keys)
    values = leg(1)
    knee, end, low, high, damping = values
    if (values != leg(2) or not all(map(math.isfinite, values))
            or not (0 < knee < end and 0 < low < high and damping > 0)):
        raise ValueError("Expected a symmetric two-segment main gear curve")
    return values


def reaction(values, deflection_m, rate_mps):
    if deflection_m <= 0:
        return 0.
    knee, end, low, high, damping = values
    x = deflection_m / .3048
    spring = low * min(x / knee, 1.) + max(x - knee, 0.) * (high - low) / (end - knee)
    return max(0., spring + damping * rate_mps / .3048) * 4.448221615


def replay(event, values):
    rows = event["frames"]
    if any(r["ground"][0] for r in rows):
        return dict(bracketed=False, reason="nose wheel in measurement window")
    legs = [[reaction(values, row["def_m"][i], row["rate_mps"][i]) for i in (1, 2)]
            for row in rows]
    loads = [sum(pair) for pair in legs]
    if not loads[0] or loads[-1]:
        return dict(bracketed=False, reason="window misses loaded start or unloaded end")
    first = loads.index(0.)
    count = sum(a == 0. and b > 0. for a, b in zip(loads, loads[1:]))
    result = dict(bracketed=True, first_zero_s=rows[first]["t"], returns=count,
                  peak_after_zero_N=max(loads[first:]), observed_returns=len(event["returns"]))
    if "lift" in event:
        # Index the original first unloaded frame even if this candidate
        # changes the predicted departure. Never rescore the recorded flight.
        result["support_at_recorded_lift_N"] = loads[event["lift"]]
        result["max_wheel_error_N"] = max(abs(f - row["load_N"][i])
                                          for row, pair in zip(rows, legs)
                                          for i, f in enumerate(pair, 1))
    return result


def compare(logs, aircraft):
    cases = []
    for path in logs:
        with path.open(encoding="utf-8", errors="replace") as source:
            for i, event in enumerate(departures(source), 1):
                cases.append((path.parent.name, i, event))
    if not cases:
        raise ValueError("No departure traces")
    result = []
    for acf in aircraft:
        data = acf.read_bytes()
        values = curve(data.decode("latin1"))
        rows = []
        for name, i, event in cases:
            rows.append(dict(session=name, event=i, **replay(event, values)))
        result.append(dict(aircraft=acf.parent.name, sha256=hashlib.sha256(data).hexdigest(),
                           parameters=values, events=rows))
    return dict(diagnostic_only=True, fixed_motion=True, candidates=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, nargs="+", required=True)
    parser.add_argument("--acf", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    print(json.dumps(compare(args.log, args.acf), allow_nan=False, indent=2))
