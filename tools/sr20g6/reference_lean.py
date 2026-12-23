"""Evaluate the Field Edition Lean Assist detector on private, local GIFD records.

Build cargo build -p sr20g6-core --example lean first. Use one --recordings
folder per collection. Output contains only anonymous summary counts. Logged
fuel flow arms the detector through a two-position test fixture because the
flight records contain no mixture position. This cannot identify a mixture
setting, injector calibration or the original display's detection thresholds.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import median
import subprocess

import reference_garmin as g

EPS = 1e-9  # Decimal recorder thresholds can fall between binary floats.
EGT = tuple(f"egt{i}_f" for i in range(1, 5))


def eligible(row):
    return (abs(row["bank"]) <= 18 and abs(row["fpm"]) <= 500 and row["oil_f"] >= 140
            and row["kias"] >= 85 and 2350 <= row["rpm"] <= 2740
            and 15 <= row["map_inhg"] <= 31 and 6 <= row["gph"] <= 22
            and all(1100 <= row[k] <= 1650 for k in EGT))


def sweep(rows):
    """Score an uninterrupted, stable-power reduction independently of the detector."""
    flow = [r["gph"] for r in rows]
    first, last = median(flow[:4]), median(flow[-4:])
    if first-last < .75-EPS or max(flow)-first >= .35-EPS or last-min(flow) >= .35-EPS:
        return None
    low = flow[0]
    for v in flow:
        low = min(low, v)
        if v-low >= .45-EPS:
            return None
    for key, limit in (("rpm", 50), ("map_inhg", .7)):
        series = [r[key] for r in rows]
        if max(series)-min(series) > limit+EPS:
            return None
    strength = math.inf
    peaks = []
    for key in EGT:
        y = [r[key] for r in rows]
        means = [(a+b+c)/3 for a, b, c in zip(y, y[1:], y[2:])]
        peak = max(means)
        index = means.index(peak)+1
        if not 4 <= index <= len(rows)-5:
            return None
        margin = peak-max(sum(y[:4])/4, sum(y[-4:])/4)
        if margin < 6-EPS:
            return None
        strength = min(strength, margin)
        peaks.append(index)
    return dict(strength=strength, first=winner(peaks), last=winner(peaks, latest=True),
                span=max(peaks)-min(peaks), drop=first-last)


def choose(rows, span=60):
    """One window per file. Breaks, time gaps and invalid samples restart the search."""
    if span < 12:
        raise ValueError("Too short for a leaning window")
    best = None
    good = 0
    for i, row in enumerate(rows):
        if row["new_run"]:
            good = 0
        good = good+1 if eligible(row) else 0
        if good < span or (good-span) % 4:
            continue
        # Quickly discard periods with little or no change in fuel flow.
        if max(rows[j]["gph"] for j in range(i-span+1, i-span+5)) - min(
                rows[j]["gph"] for j in range(i-3, i+1)) < .75-EPS:
            continue
        group = rows[i-span+1:i+1]
        match = sweep(group)
        if match and (best is None or match["strength"] > best["strength"]):
            best = dict(match, samples=[[r["gph"], *(r[k] for k in EGT)] for r in group])
    return best


def winner(times, latest=False):
    target = (max if latest else min)(times)
    return times.index(target)+1 if times.count(target) == 1 else 0


def check_high(samples, records):
    """Audit final confirmed markers independently of peak_at.

    Use the highest raw sample per channel, including the arming sample.
    A single spike can exceed a confirmed peak, so report the difference
    separately from the two-second confirmation and ordering checks.
    """
    if not samples or len(samples) != len(records) or any(len(row) != 11 for row in records):
        raise ValueError("Rebuild the lean example with peak output")
    if any(len(x) != 5 or not all(math.isfinite(v) for v in x) for x in samples):
        raise ValueError("Invalid temperatures")
    before, now = records[-1][:3], records[-1][7:]
    if before[0] != 4:
        return dict(max_gap_f=None, above_by_five=False)
    gaps = [max(float(x[i+1]) for x in samples)-f/100 for i, f in enumerate(now)]
    if min(gaps) < -.005001:
        raise ValueError("Stored peak above every reading")
    return dict(max_gap_f=round(max(0., max(gaps)), 2), above_by_five=max(gaps) >= 4.999999)


def replay(program, cases, *, peaks=False):
    """Read the actual Rust detector result for every one-second sample."""
    lines = []
    for case in cases:
        for i, sample in enumerate(case["samples"]):
            # The simulated mixture gate is enabled after arming. Flow
            # must still fall at least 0.05 GPH below its initial value.
            lines.append(("1 0.8 " if not i else "0 0.7 ")+" ".join(map(str, sample))+"\n")
    if not lines:
        return []
    args = [str(program.resolve(strict=True))]
    if peaks:
        args.append("--peaks")
    ran = subprocess.run(args, check=True, text=True,
                         input="".join(lines), stdout=subprocess.PIPE, timeout=60)
    result = ran.stdout.splitlines()
    if len(result) != len(lines):
        raise ValueError("Missing lean detector results")
    index = 0
    out = []
    for case in cases:
        index += len(case["samples"])
        records = [list(map(int, line.split()))
                   for line in result[index-len(case["samples"]):index]]
        extra = {}
        if peaks:
            extra = check_high(case["samples"], records)
            records = [r[:7] for r in records]
        count, first, last, *times = records[-1]
        if (len(times) != 4 or not 0 <= count <= 4 or min(first, last) < 0
                or max(first, last) > 4 or min(times) < 0 or max(times) >= len(records)):
            raise ValueError("Invalid detector results")
        out.append(dict(
            complete=count == 4, first=first, last=last, **extra,
            wrong_first=count == 4 and first != winner(times),
            wrong_last=count == 4 and last != winner(times, latest=True),
            conflict=any(a == b and a for _, a, b, *_ in records),
            premature=any(n != 4 and b for n, _, b, *_ in records),
            same_time=bool(count == 4 and len(set(times)) == 1),
            tie_first=bool(count == 4 and not winner(times)),
            tie_last=bool(count == 4 and not winner(times, latest=True)),
        ))
    return out


def report(program, groups, *, peaks=False):
    summary = {}
    for key, cases in sorted(groups.items()):
        results = replay(program, cases, peaks=peaks)
        counts = {name: sum(r[name] for r in results)
                  for name in ("complete", "wrong_first", "wrong_last", "conflict",
                               "premature", "same_time", "tie_first", "tie_last")}
        if peaks:
            counts["above_by_five"] = sum(r["above_by_five"] for r in results)
            counts["max_gap_f"] = max((r["max_gap_f"] for r in results if r["complete"]), default=None)
        summary[key] = dict(files=len(cases), **counts,
                            median_peak_span_seconds=median(c["span"] for c in cases),
                            median_flow_reduction=median(c["drop"] for c in cases),
                            smoothed_first=Counter(c["first"] for c in cases),
                            smoothed_last=Counter(c["last"] for c in cases),
                            detected_first=Counter(r["first"] for r in results if r["complete"]),
                            detected_last=Counter(r["last"] for r in results if r["complete"]))
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recordings", required=True, action="append", type=Path)
    p.add_argument("--program", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--peaks", action="store_true", help="Compare final stored peaks to the recorded maxima")
    args = p.parse_args()
    if not args.program.is_file() or args.out.exists():
        p.error("Supply the compiled lean example and an unused report path")
    spans = (32, 60, 100)
    groups = {span: defaultdict(list) for span in spans}
    counts, stats, tally = Counter(), defaultdict(Counter), defaultdict(Counter)
    for key, rows in g.recordings(args.recordings, counts, stats, tally):
        for span in spans:
            if match := choose(rows, span):
                groups[span][key].append(match)
    if not any(groups.values()):
        raise ValueError("No eligible reductions")
    result = dict(inputs=counts, files=sum(i["files_with_time"] for i in stats.values()),
                  seconds=sum(i["seconds"] for i in stats.values()),
                  windows={span: report(args.program, groups[span], peaks=args.peaks) for span in spans})
    with args.out.open("x", encoding="utf8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
