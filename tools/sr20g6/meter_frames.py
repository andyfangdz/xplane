"""Match meter_probe.cpp callback windows to completed warm_reversal flights.

The pilot's Web API columns can be sampled in adjacent frames. Preserve
those results separately from the simulator's simultaneous observations.
"""
import argparse
from itertools import pairwise
import json
import math
from pathlib import Path
from statistics import median
from typing import NamedTuple

import warm_reversal as wr

HEADER = "[SR20 meter] "
SAMPLE = "[SR20 fuel frame] "
FIELDS = "count crossing low high extra late bad gap max overflow sep".split()


class Frame(NamedTuple):
    index: int
    pre: int
    cycle: int
    time: float
    mp: float
    rpm: float
    ratio: float
    gph: float
    demand: float
    sfc: float


def decode(lines):
    windows = []
    for line in lines:
        if HEADER in line:
            tokens = line.split(HEADER, 1)[1].split()
            fields = dict(s.split("=", 1) for s in tokens)
            if len(tokens) != len(FIELDS) or set(fields) != set(FIELDS):
                raise ValueError("Incomplete or duplicate fuel summary fields")
            info = {k: (float if k == "max" else int)(v) for k, v in fields.items()}
            windows.append((info, []))
        elif SAMPLE in line:
            fields = line.split(SAMPLE, 1)[1].split()
            if len(fields) != len(Frame._fields) or not windows:
                raise ValueError("Unexpected fuel frame")
            windows[-1][1].append(Frame(*map(int, fields[:3]), *map(float, fields[3:])))
    return windows


def locate_exceptions(climb, frames):
    """Find unique matches for each Web API column in the saved window.

    Each channel is single precision and the two logs use different
    decimal precision. Allow for rounding, but never pick a nearest
    frame when a value occurs more than once.
    """
    out = []
    for s in climb:
        if s["meter_mp"] < 12. or s["bsfc_ratio"] <= 2.:
            continue
        mp = [f for f in frames if abs(f.mp-s["meter_mp"]) <= 1.e-6]
        scale = [f for f in frames if abs(f.ratio-s["bsfc_ratio"]) <= 2.5e-7]
        info = dict(time=s["time"], mp=s["meter_mp"], ratio=s["bsfc_ratio"],
                    mp_matches=len(mp), ratio_matches=len(scale), match="unresolved")
        if len(mp) == len(scale) == 1 and all(abs(f.time-s["time"]) <= .21 for f in (mp[0], scale[0])):
            a, b = scale[0], mp[0]
            diff = b.index-a.index
            info.update(match="same" if not diff else "adjacent" if abs(diff) == 1 else "different",
                        ratio_frame=a.index, mp_frame=b.index, mp_at_ratio=a.mp, ratio_at_mp=b.ratio,
                        seconds_apart=b.time-a.time)
        out.append(info)
    return out


def overspeed_intervals(frames):
    """Bracket each excursion above the project's 2,730 RPM screen."""
    intervals = []
    start = None
    for i, frame in enumerate(frames):
        if frame.rpm > 2730.:
            if start is None:
                start = i
        elif start is not None:
            intervals.append(dict(count=i-start, low_s=frames[i-1].time-frames[start].time,
                                  high_s=frame.time-frames[start-1].time if start else None))
            start = None
    if start is not None:
        intervals.append(dict(count=len(frames)-start, low_s=frames[-1].time-frames[start].time, high_s=None))
    return intervals


def compare(card, result, summary, frames):
    """Keep violations as observations. Reject incomplete or unmatched traces."""
    n = summary["count"]
    at = summary["crossing"]
    gap = summary["max"]
    if (not frames or summary["sep"] not in (0, 1) or not 0 < at < n <= 120000
            or summary["low"]+summary["high"] != n
            or not 0 < summary["extra"] <= summary["low"] or not 0 <= summary["late"] <= summary["high"]
            or any(summary[k] for k in ("bad", "gap", "overflow")) or not 0 < gap <= .070001):
        raise ValueError("Incomplete observer coverage")
    k = at-frames[0].index
    if (not 0 <= frames[0].index < at < frames[-1].index < n
            or any(f.pre < 0 or f.cycle-f.pre != summary["sep"] for f in frames)
            or any(b.index != a.index+1 or b.pre != a.cycle+1 or not 0 < b.time-a.time <= gap+1e-6
                   for a, b in pairwise(frames))):
        raise ValueError("Missing or repeated simulator frame")
    for f in frames:
        if (not all(map(math.isfinite, f)) or not 0 < f.mp < 35 or not 1000 < f.rpm < 3300
                or not .6 <= f.ratio <= 3. or not 0 < f.gph < 35 or not 0 < f.sfc < 1.e-6
                or not 2400 <= f.demand <= 2750):
            raise ValueError("Invalid fuel or engine observation")
    first, last = frames[k], frames[k-1]
    if (not 1.5-gap-1e-6 <= first.time-frames[0].time <= 1.500001
            or not 8.-gap-1e-6 <= frames[-1].time-first.time <= 8.000001
            or not max(f.mp for f in frames[:k]) < 12. <= min(f.mp for f in frames[k:])
            or summary["low"] < k or summary["high"] < len(frames)-k
            or sum(f.ratio > 2. for f in frames[:k]) > summary["extra"]
            or sum(f.ratio > 2. for f in frames[k:]) > summary["late"]):
        raise ValueError("Inconsistent pressure crossing")
    base = median(f.sfc/f.ratio for f in frames)
    drift = max(abs((f.sfc/f.ratio)/base-1.) for f in frames)
    if drift > 1.e-6:
        raise ValueError("Native fuel coefficient disagrees with the Field scale")
    final, climb = wr.segments(card)
    pilot = result["meter"]
    when = first.time-final[-1]["time"]
    previous, current = next((a, b) for a, b in pairwise([final[-1]]+climb) if b["meter_mp"] >= 12.)
    peak = max(f.rpm for f in frames)
    # Compare the entry, the interval spanning the crossing, and the peak.
    if (not previous["time"]-gap <= first.time <= current["time"]+gap
            or abs(when-pilot["crossing_s"]) > .22
            or abs(frames[0].mp-result["entry_map"]) > .2
            or abs(frames[0].rpm-result["entry_rpm"]) > 12.
            or abs(frames[0].ratio-pilot["initial_ratio"]) > .05
            or abs(peak-result["peak_rpm"]) > 12.):
        raise ValueError("Meter frames do not match this flight")
    return dict(case=result["case"], ramp=result["ramp"], summary=summary, saved=len(frames),
                crossing_s=when, previous_mp=last.mp, previous_ratio=last.ratio, first_mp=first.mp,
                first_ratio=first.ratio, max_after=max(f.ratio for f in frames[k:]),
                rpm_peak=peak, over_2730=overspeed_intervals(frames),
                base_sfc=base, sfc_max_relative_error=drift,
                pilot_over=pilot["over_limit"], pilot_max=pilot["max_after"],
                pilot_exceptions=locate_exceptions(climb, frames),
                within_limit=summary["late"] == 0)


def review(cards, lines):
    data = wr.review(cards, metering=True)
    windows = decode(lines)
    if (data["missing"] or len(cards) != len(windows) or len({s["sep"] for s, _ in windows}) != 1
            or not wr.meter_trial(data["identity"][1], data["identity"][0])):
        raise ValueError("Expected a complete series on a fuel observer trial")
    rows = [compare(card, result, *window)
            for card, result, window in zip(cards, data["runs"], windows, strict=True)]
    if max(r["base_sfc"] for r in rows)/min(r["base_sfc"] for r in rows) > 1.000001:
        raise ValueError("Fuel coefficient changed between flights")
    return dict(identity=data["identity"], runs=rows, within_limit=all(r["within_limit"] for r in rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("log", type=Path)
    p.add_argument("cards", type=Path, nargs="+", help="reversal.json files in flight order")
    args = p.parse_args()
    data = review([json.loads(s.read_bytes()) for s in args.cards],
                  args.log.read_text(encoding="utf8", errors="replace").splitlines())
    print(json.dumps(data, indent=2, allow_nan=False))
    return 0 if data["within_limit"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
