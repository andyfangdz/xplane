"""Compare four simulated pilot choices against identical recorder observations.

Within a device, speed clock and one-second phase, require each actual
departure to match all four simulator runs. The selected files can differ
between phases. Never pool devices, count offsets as flights or infer the
real loading, control position or gear state from these comparisons.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from statistics import median

import reference_rotation_match as reference
import takeoff

CHOICES = {(0., 0.): "base", (2., 0.): "delay", (0., -2.): "lower", (2., -2.): "both"}
PITCH = ("pitch_2_deg", "pitch_5_deg")


def pilot_case(record):
    """The loading fixes the common clock even when the simulated cue moves."""
    weight = record["weight_lb"]
    nominal = takeoff.pilot_settings(weight, "later", "whole")
    pilot = record["pilot"]
    delta = (pilot["rotate_kias"]-nominal["rotate_kias"], pilot["climb_pitch"]-nominal["climb_pitch"])
    if (delta not in CHOICES or pilot["feed"] != nominal["feed"] or pilot["lift"] != nominal["lift"]
            or record["pilot_variant"] != (CHOICES[delta] != "base")):
        raise ValueError("Unexpected pilot inputs")
    return int(nominal["rotate_kias"]), CHOICES[delta]


def cases(root):
    rr = reference.rotation
    evidence = rr.rotation_review.review(root)["results"]
    samples = {71: {}, 63: {}}
    for name, checked in evidence.items():
        if checked["field"] != "KCDW":
            continue
        raw = (root/name/"takeoff.json").read_bytes()
        card = json.loads(raw)
        speed, key = pilot_case(checked)
        expected = "diagnostic_only" if checked["pilot_variant"] else "within_tolerance_pending_log_review"
        if (checked["rescored_status"] != expected or checked["oat"] != 22 or checked["count_returns"]
                or checked["rejections"] or checked["frame_review"]["failures"] or key in samples[speed]
                or any(row["wind_mps"] > .3 for row in card["trace"])):
            raise ValueError("Expected one clean, calm 22 C takeoff per loading and pilot")
        points = []
        for tick in range(25):
            grid = rr.runway.grid(card["trace"], tick/25)
            for i, row in enumerate(grid):
                row["new_run"] = i == 0
            point, = [p for band, p in rr.for_speed(grid, Counter(), speed) if band == "low_22"]
            points.append(point)
        samples[speed][key] = dict(points=points, aircraft=checked["aircraft"], weight_lb=checked["weight_lb"],
                                   pilot=checked["pilot"], sha256=hashlib.sha256(raw).hexdigest())
    if (any(set(s) != set(CHOICES.values()) for s in samples.values())
            or len({v["aircraft"] for s in samples.values() for v in s.values()}) != 1):
        raise ValueError("Require the eight pilot cases from one aircraft")
    return samples


def common(targets, files, rpm=True):
    """Select events first, then weight each file equally within this offset."""
    if set(targets) != set(CHOICES.values()):
        raise ValueError("Incomplete pilot comparison")
    per_file = []
    count = 0
    for group in files:
        matches = [r for r in group if all(reference.match(t, [r], rpm) for t in targets.values())]
        if matches:
            count += len(matches)
            per_file.append({k: median(p[k] for p in matches) for k in PITCH})
    summary = {}
    if per_file:
        for label, target in targets.items():
            summary[label] = {}
            for k in PITCH:
                def gap(t, f):
                    return t[k]-f[k]

                summary[label][k] = dict(
                    signed_deg=median(gap(target, f) for f in per_file),
                    absolute_deg=median(abs(gap(target, f)) for f in per_file),
                    change_in_absolute_deg=median(abs(gap(target, f))-abs(gap(targets["base"], f))
                                                  for f in per_file))
    return dict(events=count, files=len(per_file), estimates=summary)


def compare(samples, groups):
    if not groups:
        raise ValueError("No recorder groups")
    results = {}
    for device, flights in groups.items():
        by_speed = results[device] = {}
        for speed, trials in samples.items():
            files = flights.get(speed, [])
            by_speed[speed] = {
                label: [common({k: v["points"][i] for k, v in trials.items()}, files, use_rpm)
                        for i in range(25)]
                for label, use_rpm in (("speed_only", False), ("with_rpm", True))}
    return dict(diagnostic_only=True, templates=samples, devices=results)


def analyze(roots, session):
    trials = cases(session)
    rotation = reference.rotation
    counts = Counter()
    stats = defaultdict(Counter)
    tally = defaultdict(Counter)
    groups = defaultdict(lambda: defaultdict(list))
    for device, rows in rotation.gifd.recordings(roots, counts, stats, tally):
        selected = defaultdict(list)
        for name, point in rotation.windows(rows, stats[device]):
            if name in ("ias63_low_22", "ias71_low_22"):
                selected[int(name[3:5])].append(point)
        for speed, records in selected.items():
            groups[device][speed].append(records)
    if set(stats) != set(groups):
        raise ValueError("One or more devices have no matching speed windows")
    return compare(trials, groups) | dict(counts=dict(counts), statistics=dict(stats),
                                          records_by_folder_and_device=dict(tally))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folders", nargs="+", type=Path, required=True)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    output = analyze(args.folders, args.session)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(output, f, indent=1, allow_nan=False)
