"""Sensitivity to deceleration time and earlier pitch change.

Only retain the per-file groups of three anonymous numbers in memory.
No counts of individual seconds as independent flights. Compare the
64 to 56 KIAS pitch change, which is withheld from both match filters.
"""
from collections import Counter, defaultdict
import math
from statistics import median

import reference_garmin as gifd
import reference_slowdown as slow


DURATION = "duration_s"
EARLY = "rise_72_64_deg"
LATE = "rise_64_56_deg"
KEYS = (DURATION, EARLY, LATE)


def triplet(observation):
    values = tuple(observation[k] for k in KEYS)
    if not all(map(math.isfinite, values)) or values[0] <= 0:
        raise ValueError("Need a positive duration and finite pitch changes")
    return values


def recordings(roots, baseline):
    """Preserve file boundaries through filtering and confirm the source distributions."""
    groups, stats, tally = defaultdict(list), defaultdict(Counter), defaultdict(Counter)
    counts = Counter()
    for device, rows in gifd.recordings(roots, counts, stats, tally):
        entries = [triplet(s) for k, s in slow.windows(rows, stats[device]) if k == "slowdown"]
        if entries:
            groups[str(device)].append(entries)
    if counts != baseline["counts"] or set(groups) != set(baseline["devices"]):
        raise ValueError("Unexpected source files or recorder set")
    for k, files in groups.items():
        original = baseline["devices"][k]
        if sum(map(len, files)) != original["counts"]["slowdown_windows"]:
            raise ValueError("Mismatch in original windows")
        for n, key in enumerate(KEYS):
            values = [median(e[n] for e in file) for file in files]
            if gifd.describe(values) != original["phases"]["slowdown"][key]:
                raise ValueError("Mismatch in original distribution")
    return dict(groups)


def offsets(card):
    """Use only after separately reviewing the aircraft, pilot, weather and stop."""
    points = []
    for n in range(25):
        rows = slow.runway.grid(card["trace"], n/25)
        i = next((i for i in range(1, len(rows)) if rows[i-1]["kias"] >= 52 > rows[i]["kias"]), None)
        group = slow.paired(rows, i) if i is not None else None
        if group is not None:
            ref, segment = group
            _, change = slow.observed(segment, ref["approach_deg"], ref["rollout_deg"])
            if change:
                points.append(triplet(change))
    return points


def matches(sim, files, *, earlier):
    """Filter events before taking the median for each contributing file."""
    if (len(sim) != 3 or not all(map(math.isfinite, sim)) or sim[0] <= 0
            or not files or any(not events for events in files)):
        raise ValueError("Invalid simulation or missing recordings")
    values, total = [], 0
    for events in files:
        selected = []
        for duration, early, late in events:
            if not all(map(math.isfinite, (duration, early, late))) or duration <= 0:
                raise ValueError("Invalid recording")
            if abs(duration-sim[0]) <= 1 and (not earlier or abs(early-sim[1]) <= 1):
                selected.append(late)
        if selected:
            values.append(median(selected))
            total += len(selected)
    gaps = [sim[2]-v for v in values]
    return dict(events=total, files=len(values), lower=sum(v < 0 for v in gaps),
                close=sum(abs(v) <= 1 for v in gaps), gap=gifd.describe(gaps) if gaps else None)


def compare(points, groups):
    """Report the range across the sampling clock. Preserve zero-match phases."""
    if not groups or not 1 <= len(points) <= 25:
        raise ValueError("Expected at least one recorder and 1 to 25 offsets")
    out = {}
    for label, files in groups.items():
        out[label] = {}
        for key in ("duration", "duration_and_early"):
            data = [matches(p, files, earlier=key == "duration_and_early") for p in points]
            summary = {k: [op(r[k] for r in data) for op in (min, median, max)]
                       for k in ("events", "files", "lower", "close")}
            gaps = [r["gap"]["median"] for r in data if r["files"]]
            summary.update(nonempty=len(gaps),
                           gap=[op(gaps) for op in (min, median, max)] if gaps else None)
            out[label][key] = summary
    return dict(phases=len(points), devices=out)
