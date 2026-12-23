"""Compare pilot timing on the same recorded departures at low elevation.

Compare both independent repeats of each pilot against the same observations
within a device, case and one-second clock offset. This cannot identify actual
weight, aircraft controls, flap position or the moment of wheel release.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import median

import reference_rotation as rot
import reference_rotation_match as matched
import rotation_rate
import rotation_transition as timing


BANDS = {11: "low_isa", 12: "low_5", 13: "low_5", 14: "low_30"}
PITCH = ("pitch_2_deg", "pitch_5_deg")


def recordings(roots):
    counts, stats, tally = Counter(), defaultdict(Counter), defaultdict(Counter)
    groups = defaultdict(lambda: defaultdict(list))
    for device, rows in rot.gifd.recordings(roots, counts, stats, tally):
        selected = defaultdict(list)
        for label, point in rot.windows(rows, stats[device]):
            if not label.endswith("_all"):
                selected[label].append(point)
        for label, points in selected.items():
            groups[device][label].append(points)
    if not stats:
        raise ValueError("No recordings")
    return dict(counts=counts, stats=stats, tally=tally, groups={n: groups[n] for n in stats})


def label(case):
    speed = {3150: 71, 2600: 63}[timing.CASES[case-1][2]]
    return f"ias{speed}_{BANDS[case]}"


def samples(trace, case):
    """Require one eligible speed crossing at every phase in the planned band."""
    result = []
    for tick in range(25):
        rows = rot.runway.grid(trace, tick/25)
        for j, row in enumerate(rows):
            row["new_run"] = j == 0
        matches = [p for band, p in rot.windows(rows, Counter()) if band == label(case)]
        if len(matches) != 1:
            raise ValueError(f"Expected one crossing in case {case}, phase {tick}")
        result.append(matches[0])
    return result


def templates(timing_sessions, rate_sessions=()):
    """Verify the original flights and retain every result, including any miss."""
    cases = {c: defaultdict(list) for c in BANDS}
    aircraft, hashes = set(), set()
    for module, roots in ((timing, timing_sessions), (rotation_rate, rate_sessions)):
        if not roots and module is rotation_rate:
            continue
        if len(roots) != 2:
            raise ValueError("Require both orders")
        sessions = [module.review(root) for root in roots]
        module.paired(*sessions)
        for root, session in zip(roots, sessions, strict=True):
            for row in session["rows"]:
                key = row["case"]
                if key not in cases:
                    continue
                raw = (root/row["name"]/"takeoff.json").read_bytes()
                trace = json.loads(raw)["trace"]
                digest = hashlib.sha256(raw).hexdigest()
                if (digest != row["capture_sha256"] or row["trace_sha256"] in hashes
                        or any(not 0 <= r["wind_mps"] <= .3 for r in trace)):
                    raise ValueError("Changed, duplicated or windy sample")
                hashes.add(row["trace_sha256"])
                aircraft.add(row["aircraft"])
                cases[key][row["profile"]].append(dict(
                    capture=digest, reverse=session["reverse"], points=samples(trace, key),
                    flags=row["failed_checks"], returns=row["count_returns"]))
    names = set(timing.PROFILES) | (set(rotation_rate.RATES) if rate_sessions else set())
    if len(aircraft) != 1 or any(set(b) != names for b in cases.values()):
        raise ValueError("Mixed installation or incomplete set")
    for pilots in cases.values():
        for repeats in pilots.values():
            repeats.sort(key=lambda r: r["reverse"])
            if [r["reverse"] for r in repeats] != [False, True]:
                raise ValueError("Missing reversal")
    return dict(aircraft=aircraft.pop(), cases=cases)


def common(points, files, rpm=True):
    """Give each file one vote after the simultaneous match on both flights."""
    if ("speed" not in points or "clock" not in points
            or any(len(pair) != 2 for pair in points.values())):
        raise ValueError("Missing pilot or repeat")
    count, per_file = 0, []
    for group in files:
        hits = [p for p in group if all(matched.match(target, [p], rpm) is not None
                                       for pair in points.values() for target in pair)]
        if hits:
            count += len(hits)
            per_file.append({k: median(p[k] for p in hits) for k in PITCH})
    summary = {}
    if per_file:
        for pilot, pair in points.items():
            summary[pilot] = {}
            for k in PITCH:
                def errors(trials, reference):
                    return [p[k]-reference[k] for p in trials]

                signed, absolute, deltas = [], [], []
                for reference in per_file:
                    gaps = errors(pair, reference)
                    baseline = errors(points["speed"], reference)
                    if not all(map(math.isfinite, [*gaps, *baseline])):
                        raise ValueError("Nonfinite pitch comparison")
                    signed.append(median(gaps))
                    absolute.append(median(map(abs, gaps)))
                    deltas.append(absolute[-1]-median(map(abs, baseline)))
                summary[pilot][k] = dict(signed_deg=median(signed), absolute_deg=median(absolute),
                                         change_from_speed_deg=median(deltas))
    return dict(files=len(per_file), events=count, estimates=summary)


def compare(inputs, groups):
    if not groups:
        raise ValueError("Missing recorder groups")
    devices = {}
    for device, by_band in groups.items():
        cases = devices[device] = {}
        for case, pilots in inputs["cases"].items():
            band = label(int(case))
            files = by_band.get(band, [])
            result = cases[case] = dict(band=band, eligible_files=len(files), eligible_events=sum(map(len, files)))
            for mode, rpm in (("speed_only", False), ("with_rpm", True)):
                result[mode] = [common({key: [r["points"][i] for r in pair] for key, pair in pilots.items()},
                                       files, rpm) for i in range(25)]
    return dict(diagnostic_only=True, simulator=inputs, devices=devices)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folders", nargs="+", type=Path, required=True)
    parser.add_argument("--timing", nargs=2, type=Path, required=True)
    parser.add_argument("--rate", nargs=2, type=Path, default=())
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    inputs = templates(args.timing, args.rate)
    data = recordings(args.folders)
    results = compare(inputs, data.pop("groups"))
    with args.out.open("x", encoding="utf8") as stream:
        json.dump(dict(results, **data), stream, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
