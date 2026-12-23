"""Select the same 15 seconds and the same POH cruise case across builds.

Use three complete simulator matrices. Only summaries by recording device
are returned. Nothing is written to the aircraft or to the input files.
"""
import argparse
from itertools import groupby
import json
from pathlib import Path
from statistics import median

import reference_power as p


def indexed(paths):
    """Retain the case name for exact matching between replayed simulator inputs."""
    indices = []
    identities = []
    for group in paths:
        flights = list(group)
        points = p.cruise_points(flights)
        names = [path.parent.name.split("__")[0] for path in flights]
        indices.append(dict(zip(names, points, strict=True)))
        cards = [json.loads(path.read_bytes()) for path in flights]
        identities.append({card["acf"] for card in cards})
    if (len(indices) != 3 or len(indices[0]) != 51 or any(s.keys() != indices[0].keys() for s in indices)
            or any(len(group) != 1 for group in identities) or len(set.union(*identities)) != 3):
        raise ValueError("Use three distinct and complete sets of 51 cruise points")
    return [(name, [s[name] for s in indices]) for name in sorted(indices[0])]


def blocks(rows):
    """Retain the original boundaries. Add a separate check after 45 stable seconds."""
    for run in p.g.continuous(rows):
        for use, group in groupby(run, p.cruise):
            if not use:
                continue
            level = list(group)
            for i in range(0, len(level)-14, 15):
                block = level[i:i+15]
                if not next(p.cruise_holds(block), None):
                    continue
                prior = level[i-45:i+15] if i >= 45 else []
                sustained = (len(prior) == 60 and max(abs(s["fpm"]) for s in prior) <= 100
                             and p.width(prior, "map_inhg") <= .6 and p.width(prior, "rpm") <= 45
                             and p.width(prior, "gph") <= .5)
                yield block, sustained


def scores(block, cases):
    """Each case must meet every condition in every build."""
    center = {k: median(r[k] for r in block) for k in p.LIMITS}
    for name, sims in cases:
        if abs(sims[0]["pa_ft"]-center["pa_ft"]) > p.LIMITS["pa_ft"]:
            continue
        offsets = [{k: s[k]-center[k] for k in center} for s in sims]
        width = max(abs(d[k])/v for d in offsets for k, v in p.LIMITS.items())
        if width <= 1.:
            distances = [sum((d[k]/v)**2 for k, v in p.LIMITS.items()) for d in offsets]
            yield max(distances), name, width, list(zip(distances, sims, offsets, strict=True))


def measure(block, matches):
    """Outcomes are read after selection. Never replace an incomplete winner."""
    points = [p.power_pair(block, match) for match in matches]
    if not all(points):
        return None
    result = dict(indicated_pct=points[0]["indicated_pct"], fpm=median(r["fpm"] for r in block))
    for field, unit in [("delta_pp", "pp"), ("delta_ktas", "ktas")]:
        if not all(field in point for point in points):
            continue
        first, second, last = (point[field] for point in points)
        result.update({"first_"+unit: first, "second_"+unit: second, "last_"+unit: last,
                       "last_minus_first_"+unit: last-first, "last_minus_second_"+unit: last-second,
                       "max_change_"+unit: max(first, second, last)-min(first, second, last),
                       "abs_last_"+unit: abs(last), "abs_first_"+unit: abs(first),
                       "abs_error_change_"+unit: abs(last)-abs(first)})
    return result


def windows(rows, counts, cases):
    best = {}
    for j, (block, sustained) in enumerate(blocks(rows)):
        counts["steady_cruise"] += 1
        counts["sustained"] += int(sustained)
        for score, name, width, matches in scores(block, cases):
            # The tie break uses the earlier window and then the case name.
            rank = score, j, name
            for key, use in (("common", True), ("tight", width <= .5), ("sustained", sustained)):
                if use and (key not in best or rank < best[key][0]):
                    best[key] = rank, block, matches
    for key, (_, block, matches) in best.items():
        data = measure(block, matches)
        if data is None:
            counts[key+"_unusable"] += 1
        else:
            yield key, data


def analyze(roots, groups):
    cases = indexed(groups)
    return p.g.aggregate(roots, lambda rows, counts: windows(rows, counts, cases), extra=p.EXTRA)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    for label in ("first", "second", "last"):
        parser.add_argument("--"+label, type=Path, action="append", required=True)
    args = parser.parse_args()
    report = analyze(args.folders, (args.first, args.second, args.last))
    print(json.dumps(report, indent=2, allow_nan=False))
