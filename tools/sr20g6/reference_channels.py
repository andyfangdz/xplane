"""Check simulator temperature patterns against anonymous recorder groups.

Compare the shape across four sensors at a given mean temperature. No
location, time, registration, device identity or per-file series is emitted.
The fits are diagnostics. No coefficients are written to the aircraft.
"""
import argparse
from collections import Counter, defaultdict
import itertools
import json
import math
from pathlib import Path
from statistics import fmean, median

import cylinder_response as model
import reference_garmin as g
import reference_power as power


N = 4
MIN_FILES = 10
BANDS = ("warm_hold", "climb", "level")


def four(values):
    return len(values) == N and all(math.isfinite(v) for v in values)


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b, strict=True))


def center(values):
    if not four(values):
        raise ValueError("Need four finite readings")
    m = fmean(values)
    return tuple(v-m for v in values)


def scaled(values, ratios):
    """Hold the measured mean fixed. Use the simulated shape only."""
    if not four(ratios) or any(r <= 0 for r in ratios):
        raise ValueError("Need four positive scale factors")
    return center([fmean(values)*r/fmean(ratios) for r in ratios])


def profile(observations):
    """One equal contribution per file. No absolute temperature fitted."""
    centered = [center(v) for v in observations]
    if not centered:
        raise ValueError("Missing observations")
    return center(tuple(map(median, zip(*centered, strict=True))))


def error(measured, predicted):
    return fmean(map(abs, sub(center(measured), predicted)))


def describe(rows):
    if not rows:
        return {}
    if any(row.keys() != rows[0].keys() for row in rows):
        raise ValueError("Incomplete comparisons")
    return {k: g.describe([r[k] for r in rows]) for k in rows[0]}


def score(values, ratios, other, earlier):
    """Use recorded common-mode temperature for every prediction."""
    rows = []
    for v in values:
        native = error(v, scaled(v, ratios))
        other_error = error(v, other)
        early_error = error(v, earlier)
        rows.append(dict(flat=error(v, (0.,)*N), native=native, other=other_error, early=early_error,
                         other_minus_native=other_error-native, early_minus_native=early_error-native,
                         spread=max(v)-min(v)))
    return dict(files=len(rows), statistics=describe(rows),
                other_wins=sum(r["other_minus_native"] < 0 for r in rows),
                early_wins=sum(r["early_minus_native"] < 0 for r in rows))


def transfer(groups, ratios):
    """Test the later half of each recorder against two independent fits.

    The first fit uses only other recorders, one vote per recorder. The
    second uses only earlier files for this recorder. Drop training files
    whose time range overlaps any held-out file for the same recorder.
    """
    out = {}
    if len(groups) < 3:
        raise ValueError("A held-out recorder and two training recorders are required")
    for target, files in sorted(groups.items()):
        records = sorted(files, key=lambda p: p[:2])
        cut = len(records)//2
        early = [v for _, end, v in records[:cut] if end < records[cut][0]]
        test = [v for _, _, v in records[cut:]]
        others = [[v for _, _, v in data] for key, data in sorted(groups.items()) if key != target]
        counts = dict(total=len(files), early=len(early), later=len(test), others=[len(o) for o in others])
        if min(counts["early"], counts["later"], *counts["others"]) < MIN_FILES:
            out[target] = dict(counts=counts, insufficient=True)
            continue
        # Median within one recorder. Mean across recorder templates.
        other = tuple(map(fmean, zip(*(profile(rows) for rows in others), strict=True)))
        out[target] = dict(counts=counts, test=score(test, ratios, other, profile(early)))
    return out


def temperatures(rows, sensor):
    data = [model.temperatures(r, sensor) for r in rows]
    lower, upper = (40., 500.) if sensor == "cht" else (400., 1800.)
    if not data or not all(data) or any(not lower <= x <= upper for row in data for x in row):
        return None
    return tuple(map(median, zip(*data, strict=True)))


def matched_control(run, event):
    """Nearest disjoint 31 s window in the same continuous run.

    Leave five seconds clear on each side. Match the adjacent event
    endpoint before testing any EGT readings. Inspect each possible
    start up to four minutes away, preferring the earlier in a tie.
    """
    start = event[0]["t"]-run[0]["t"]
    if start < 0 or start+31 > len(run) or run[start]["t"] != event[0]["t"]:
        return None
    for distance in range(36, 241):
        for i in (start-distance, start+distance):
            if i < 0 or i+31 > len(run):
                continue
            block = run[i:i+31]
            if (not all(map(power.airborne, block)) or power.width(block, "rpm") > 60
                    or power.width(block, "map_inhg") > .5 or power.width(block, "gph") > .2):
                continue
            edge = event[:3] if i < start else event[-3:]
            if not all(math.isfinite(r["oat_c"]) for r in edge+block):
                continue
            if all(abs(median(r[k] for r in edge)-median(r[k] for r in block)) <= limit
                   for k, limit in power.LIMITS.items()):
                return block
    return None


def change(temps, ratios):
    """Range of cylinder-specific changes across a 30-second interval."""
    if (len(temps) != 31 or any(not four(v) or not all(950 <= x <= 1690 for x in v) for v in temps)):
        raise ValueError("Incomplete airborne EGT window")
    a, b = [tuple(map(median, zip(*s, strict=True))) for s in (temps[:3], temps[-3:])]
    d = sub(b, a)
    prediction = sub(scaled(b, ratios), scaled(a, ratios))
    residual = sub(d, prediction)
    return dict(common_change=fmean(d), span=max(d)-min(d),
                expected=max(prediction)-min(prediction), residual=max(residual)-min(residual))


def response(block, ratios):
    data = [model.temperatures(r, "egt") for r in block]
    if all(data) and all(950 <= x <= 1690 for row in data for x in row):
        return change(data, ratios)


def direction(event):
    """Four individual EGT changes per US gal/h fall, for the transfer test.

    This tests a constant proportional response. It is not an injection
    flow measurement. Use only selected falling intervals, never a control.
    """
    drop = power.fall([r["gph"] for r in event])
    a, b = temperatures(event[:3], "egt"), temperatures(event[-3:], "egt")
    if len(event) != 31 or not drop or not a or not b:
        raise ValueError("Expected a resolved reduction in flow")
    return tuple(delta/drop for delta in sub(b, a))


def dynamics(event, control):
    return {**{"fall_"+k: v for k, v in event.items()},
            **{"steady_"+k: v for k, v in control.items()},
            "excess": event["residual"]-control["residual"]}


def bands(rows):
    """Retain the original longest hold and climb plus the first steady cruise."""
    found = {}
    selected = {}
    selected_run = None
    for run in g.continuous(rows):
        if "level" not in found:
            level = next(power.cruise_holds(run), None)
            if level:
                found["level"] = level
        for name, group in itertools.groupby(run, g.phase):
            if name in ("warm_hold", "climb"):
                block = list(group)
                if len(block) >= 6 and len(block) > len(found.get(name, ())):
                    found[name] = block
        previous = selected.get(30)
        power.strongest_sweeps(run, selected)
        if previous is not selected.get(30):
            selected_run = run
    if selected_run is None:
        return found, None, None
    event = selected[30][1]
    return found, event, matched_control(selected_run, event)


def analyze(roots, ratios):
    counts, stats, tally = Counter(), defaultdict(Counter), defaultdict(Counter)
    readings = defaultdict(lambda: defaultdict(list))
    moves, pairs = defaultdict(list), defaultdict(list)
    for key, rows in g.recordings(roots, counts, stats, tally):
        blocks, event, control = bands(rows)
        interval = (min(r["t"] for r in rows), max(r["t"] for r in rows))
        for label, values in blocks.items():
            stats[key][label] += 1
            for channel in ("cht", "egt"):
                temps = temperatures(values, channel)
                if temps:
                    readings[label+"_"+channel][key].append((*interval, temps))
        if event:
            stats[key]["eligible"] += 1
            observed = response(event, ratios)
            if observed:
                moves[key].append(observed)
                slopes = (*interval, direction(event))
                readings["fall"][key].append(slopes)
            if control:
                stats[key]["controls"] += 1
                baseline = response(control, ratios)
                if baseline and observed:
                    pairs[key].append(dynamics(observed, baseline))
                    readings["matched"][key].append(slopes)
    result = {}
    for label in BANDS:
        for sensor in ("cht", "egt"):
            name = label+"_"+sensor
            result[name] = transfer({key: readings[name][key] for key in stats}, ratios)
    dynamic = {k: dict(all_changes=describe(moves[k]), paired=describe(pairs[k]),
                       larger=sum(row["excess"] > 0 for row in pairs[k])) for k in stats}
    directional = {}
    for name in ("fall", "matched"):
        groups = {key: readings[name][key] for key in stats}
        tests = transfer(groups, ratios)
        for key, data in groups.items():
            residual = [sub(center(v), scaled(v, ratios)) for _, _, v in data]
            if residual:
                tests[key]["residual_per_gph"] = [
                    dict(positive=sum(x > 0 for x in vs), **g.describe(vs))
                    for vs in zip(*residual, strict=True)]
        directional[name] = tests
    return dict(counts=dict(counts), records_by_folder_and_device=dict(tally), devices=dict(stats),
                transfer=result, paired_response=dynamic, direction=directional)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--hold", type=Path, required=True, help="Full-rich hot hold start.json")
    args = parser.parse_args()
    fit = model.reference(json.loads(args.hold.read_bytes()))
    print(json.dumps(analyze(args.folders, fit), indent=2, allow_nan=False))
