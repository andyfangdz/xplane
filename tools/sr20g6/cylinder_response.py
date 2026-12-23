"""Compare channel independence in restored simulator runs.

This is a diagnostic on readings in degrees Fahrenheit. The scale factors
are empirical, unit-dependent and unsuitable as physical coefficients.
Fit only the first cylinder-head-temperature run. Keep the other cylinder
readings, the mixture run and the native airborne EGT sweep independent.
"""
import argparse
import json
import math
from pathlib import Path
from statistics import median

from reference_circuits import simulated_warmup


def temperatures(row, sensor):
    values = tuple(row.get(f"{sensor}{i}_f", math.nan) for i in range(1, 5))
    return values if all(math.isfinite(t) and t > 0 for t in values) else None


def order(values):
    if len(set(values)) != 4:
        return None
    return tuple(i+1 for i in sorted(range(4), key=values.__getitem__))


def fit(rows):
    readings = [temperatures(row, "cht") for row in rows]
    if not readings or not all(readings):
        raise ValueError("Reference hold needs all four CHT readings")
    ratios = tuple(median(t[i]/t[0] for t in readings) for i in range(4))
    if order(ratios) is None:
        raise ValueError("No distinct reference ordering")
    return ratios


def errors(values, ratios):
    return max(abs(v-r*values[0]) for v, r in zip(values, ratios, strict=True))


def operating_point(point, ratios):
    """Evaluate a recorder window using its four separate channel medians."""
    result = {}
    for sensor in ("cht", "egt"):
        values = temperatures(point, sensor)
        if values is not None:
            result[sensor+"_profile_error_f"] = errors(values, ratios)
            result[sensor+"_profile_order"] = int(order(values) == order(ratios))
    return result


def series(readings, ratios):
    if not readings or not all(readings):
        raise ValueError("Missing comparison readings")
    residuals = [errors(v, ratios) for v in readings]
    return dict(samples=len(readings), order_matches=sum(order(v) == order(ratios) for v in readings),
                median_error_f=median(residuals), max_error_f=max(residuals),
                spread_f=[fn(max(v)-min(v) for v in readings) for fn in (min, max)])


def ground(card, mixture):
    if not card.get("hot_hold") or not card.get("warm_restart") or card.get("hot_mixture") != mixture:
        raise ValueError("Expected separate full-rich and mixture hot tests")
    simulated_warmup(card)
    return [s for s in card["trace"] if s["phase"] == "warmup" or s["phase"].startswith("thermal_")]


def reference(card):
    return fit(ground(card, False))


def compare(hold, mixture, airborne):
    for card in (mixture, airborne):
        if (card["acf"], card["version"]) != (hold["acf"], hold["version"]):
            raise ValueError("Mixed aircraft")
    if (airborne["status"] != "captured" or not airborne.get("restored")
            or not airborne.get("captures", {}).get("peaks")):
        raise ValueError("Missing airborne sweep or restoration")
    rows = ground(hold, False)
    ratios = fit(rows)
    sweep = ground(mixture, True)
    # Newer cards record both the displayed bars and native probes.
    # The independence diagnostic always examines X-Plane's values.
    native = airborne["trace"]
    if any("native_f" in r for r in native):
        if not all("native_f" in r for r in native):
            raise ValueError("Mixed native and legacy observations")
        native = [dict(r, egt_f=r["native_f"]) for r in native]
    if (not any(r["assist"] for r in native)
            or max(r["mixture"] for r in native)-min(r["mixture"] for r in native) < .05
            or any(len(r["egt_f"]) != 4 or not all(math.isfinite(v) and v > 0 for v in r["egt_f"])
                   for r in native)):
        raise ValueError("Incomplete EGT sweep")
    result = dict(ratios=ratios, ascending=order(ratios),
                  airborne_egt=series([r["egt_f"] for r in native], ratios))
    for label, trace in (("hold", rows), ("sweep", sweep)):
        for sensor in ("cht", "egt"):
            result[label+"_"+sensor] = series([temperatures(r, sensor) for r in trace], ratios)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hold", type=Path, help="Full-rich hot hold start.json")
    parser.add_argument("mixture", type=Path, help="Hot mixture sweep start.json")
    parser.add_argument("airborne", type=Path, help="Cruise lean.json")
    args = parser.parse_args()
    print(json.dumps(compare(*(json.loads(f.read_bytes()) for f in
                               (args.hold, args.mixture, args.airborne))), allow_nan=False, indent=2))
