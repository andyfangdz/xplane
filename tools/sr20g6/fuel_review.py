"""Replay both sides of one mixture comparison and keep any reversals.

Use --low-map on the seven-pressure series. The first four-pressure
baseline lacks the extra fuel sensors and is still useful for paired
engine flow, shaft power, speed and RPM. The candidate needs all sensors.
"""
import argparse
import hashlib
from itertools import pairwise
import json
import math
from pathlib import Path

import approach_power as p
import meter_balance


def span(samples):
    values = list(samples)
    if not values or not all(map(math.isfinite, values)):
        raise ValueError("Missing or nonfinite comparison")
    return dict(n=len(values), low=min(values), high=max(values))


def changes(points, levels):
    """Use rich minus lean and higher minus lower pressure. Keep zero steps."""
    checks = {"mixture": [], "pressure": []}
    for case in p.CASES:
        for pressure in levels:
            for a, b in pairwise(p.MIXTURES):
                amount = points[case, a, pressure]["gph"]-points[case, b, pressure]["gph"]
                checks["mixture"].append(dict(case=case, pressure=pressure, start=a, end=b, drop_gph=amount))
        for mixture in p.MIXTURES:
            for a, b in pairwise(levels):
                amount = points[case, mixture, a]["gph"]-points[case, mixture, b]["gph"]
                checks["pressure"].append(dict(case=case, mixture=mixture, start=a, end=b, drop_gph=amount))
    return {name: dict(span(row["drop_gph"] for row in rows),
                       exceptions=[row for row in rows if row["drop_gph"] <= 0.])
            for name, rows in checks.items()}


def series(cards, low_map, *, require_balance):
    cards = list(cards)
    checked = p.review(cards, mixture=True, low_map=low_map)
    if checked["missing"]:
        raise ValueError("Incomplete pressure series")
    levels = p.LOW_MAP if low_map else p.LEVELS
    points = {}
    fuel = []
    for card, run in zip(cards, checked["runs"], strict=True):
        if "result" in card and card["result"] != json.loads(json.dumps(run)):
            raise ValueError("Stored score disagrees with raw observations")
        if [pt["target"] for pt in run["points"]] != list(levels):
            raise ValueError("Pressure schedule changed")
        for pt in run["points"]:
            if not math.isfinite(pt["gph"]) or pt["gph"] <= 0:
                raise ValueError("Invalid delivered flow")
            points[run["case"], run["mix_test"], pt["target"]] = pt
        if "fuel_balance" in run:
            rows = [r for r in card["trace"] if r["phase"].startswith("map-")]
            fuel.append(dict(case=run["case"], mixture=run["mix_test"],
                             raw=run["fuel_balance"], aligned=meter_balance.compare(rows)))
    if (require_balance or fuel) and len(fuel) != len(cards):
        raise ValueError("Missing fuel instrumentation")
    out = dict(identity=checked["identity"], holds=len(points), **changes(points, levels))
    if fuel:
        out.update(tanks=fuel, indication_error=span(
            v["indicated_gph"]-v["gph"] for v in points.values()),
            peak_median_scale=max(v["bsfc_ratio"] for v in points.values()))
    return out, points


def compare(reference, candidate, *, low_map=False):
    old, before = series(reference, low_map, require_balance=low_map)
    new, after = series(candidate, low_map, require_balance=True)
    a, b = old["identity"], new["identity"]
    # Same flight pilot and segment guard. The older four-step card
    # predates the instrumentation, so its script hash differs.
    if (a[0] == b[0] or a[1] != b[1] or a[3:] != b[3:] or before.keys() != after.keys()
            or ("tanks" in old and a[2] != b[2])):
        raise ValueError("Expected two distinct trials with the same version, pilot and profile")
    fields = ("rpm", "gph", "pa_ft", "oat_c", "kias", "shaft_w", "thrust_n", "map_inhg", "fpm")
    delta = {key: span(after[k][key]-v[key] for k, v in before.items()) for key in fields}
    return dict(low_map=low_map, reference=old, candidate=new, delta=delta,
                ordered=all(not new[key]["exceptions"] for key in ("mixture", "pressure")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for role in ("reference", "candidate"):
        parser.add_argument("--"+role, nargs="+", type=Path, required=True)
    parser.add_argument("--low-map", action="store_true")
    args = parser.parse_args()
    hashes = {}

    def load(role):
        for f in getattr(args, role):
            raw = f.read_bytes()
            hashes.setdefault(role, []).append(hashlib.sha256(raw).hexdigest())
            yield json.loads(raw)

    data = compare(load("reference"), load("candidate"), low_map=args.low_map)
    print(json.dumps(dict(data, observations=hashes), indent=2, allow_nan=False))
    return 0 if data["ordered"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
