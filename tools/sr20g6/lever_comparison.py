"""Count joint changes in dip and timing error for matched lever inputs.

Offline only. Supply the private recorder folders in the original order and
the paired rolling.json traces. The report contains anonymous file counts
and summaries. Each file contributes once per screen on its own recorder.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import median

import reference_garmin as gar


SCREENS = ("dwell", "dwell_rpm")
METRICS = ("dip", "to_high_s")
OUTCOMES = ("closer", "equal", "farther")


def direction(change):
    if not math.isfinite(change):
        raise ValueError("Missing comparison")
    if abs(change) < 1e-8:
        return "equal"
    return "closer" if change < 0 else "farther"


def difference(event, metric):
    """Pair errors within a single recorded advance, before aggregation."""
    measured, continuous, held = (
        event[name+"_"+metric] for name in ("recorded", "continuous", "held"))
    if not all(math.isfinite(v) and v >= 0 for v in (measured, continuous, held)):
        raise ValueError("Invalid lever comparison")
    change = abs(held-measured)-abs(continuous-measured)
    if not math.isclose(change, event["absolute_error_change_"+metric], rel_tol=0., abs_tol=1e-8):
        raise ValueError("Inconsistent paired change")
    return change


def classify(events):
    """Count one file even when it has several eligible power advances."""
    if not events:
        raise ValueError("No eligible advances")
    changes = {k: median(difference(event, k) for event in events) for k in METRICS}
    return {"windows": len(events), **changes}


def summarize(files):
    if not files:
        raise ValueError("No eligible files")
    groups = Counter(tuple(direction(record[k]) for k in METRICS) for record in files)
    return dict(files=len(files), windows=sum(record["windows"] for record in files),
                repeated=sum(record["windows"] > 1 for record in files),
                joint={dip: {time: groups[dip, time] for time in OUTCOMES} for dip in OUTCOMES},
                changes={k: gar.describe([record[k] for record in files]) for k in METRICS})


def compare(roots, pairs):
    """Use the original pressure and speed filters and both RPM screens."""
    if not pairs or any(len(pair) != 2 for pair in pairs):
        raise ValueError("Continuous and paused inputs required")
    counts = Counter()
    stats, folders = defaultdict(Counter), defaultdict(Counter)
    groups = defaultdict(lambda: defaultdict(list))
    for recorder, rows in gar.recordings(roots, counts, stats, folders):
        group = defaultdict(list)
        for run in gar.continuous(rows):
            for name, obs in gar.events(run, stats[recorder], pairs=pairs):
                if name in SCREENS:
                    group[name].append(obs)
        if len(group["dwell_rpm"]) > len(group["dwell"]):
            raise ValueError("RPM filter increased eligibility")
        for key in SCREENS:
            if group[key]:
                groups[recorder][key].append(classify(group[key]))
    if not groups:
        raise ValueError("No matching departures")
    return dict(counts=dict(counts), records_by_folder_and_device=dict(folders),
                devices={recorder: {k: summarize(v) for k, v in scores.items()}
                         for recorder, scores in groups.items()}, detent_pairs=pairs)


def verify(result, baseline):
    """Compare JSON reports. Fail on a different input set or changed screen."""
    for k in ("counts", "records_by_folder_and_device", "detent_pairs"):
        if result[k] != baseline[k]:
            raise ValueError("Mismatched paired report "+k)
    if set(result["devices"])-set(baseline["devices"]):
        raise ValueError("Unknown recorder")
    for recorder, data in baseline["devices"].items():
        for screen in SCREENS:
            current = result["devices"].get(recorder, {}).get(screen)
            earlier = data["phases"].get(screen)
            if current is None and earlier is None:
                continue
            if not current or not earlier:
                raise ValueError("Missing screen")
            matrix = current["joint"]
            cells = [matrix[a][b] for a in OUTCOMES for b in OUTCOMES]
            if (any(type(i) is not int or i < 0 for i in cells)
                    or sum(cells) != current["files"]
                    or current["windows"] != data["counts"][screen+"_windows"]
                    or not 0 <= current["repeated"] <= min(current["files"], current["windows"]-current["files"])):
                raise ValueError("Inconsistent file or event count")
            for k in METRICS:
                target = earlier["absolute_error_change_"+k]
                if current["changes"][k] != target or current["files"] != target["n"]:
                    raise ValueError("Mismatched absolute error changes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--detent", action="append", required=True, type=Path)
    parser.add_argument("--reference", type=Path, help="Cross-check the corresponding reference_garmin report")
    args = parser.parse_args()
    pairs = gar.dwell_pairs(json.loads(path.read_bytes()) for path in args.detent)
    result = json.loads(json.dumps(compare(args.folders, pairs), allow_nan=False))
    if args.reference:
        verify(result, json.loads(args.reference.read_bytes()))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
