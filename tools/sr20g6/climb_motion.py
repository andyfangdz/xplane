"""Compare indicated climb with independent height changes on the same samples.

Keep the original POH score. This diagnostic checks whether lag, temperature
or changes in true airspeed could explain part of a systematic difference.
"""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
from statistics import mean

import matrix_review as review


def rate(rows, fn):
    """Least-squares slope in ft/min for heights in feet and time in seconds."""
    times = [s["time"] for s in rows]
    values = [fn(s) for s in rows]
    if (len(rows) != 15 or not all(map(math.isfinite, times+values))
            or not 10 <= times[-1]-times[0] <= 25
            or any(not .35 <= b-a <= 2. for a, b in zip(times, times[1:]))):
        raise ValueError("Unusable climb clock or height")
    x, y = mean(times), mean(values)
    return 60.*sum((t-x)*(v-y) for t, v in zip(times, values, strict=True))/sum((t-x)**2 for t in times)


def measure(card):
    rows = card["samples"]
    expected = card["comparison"]["expected"]["fpm"]
    # Geometric and pressure altitude can diverge on a nonstandard day.
    height = rate(rows, lambda r: r["elevation_m"]/.3048)
    pressure = rate(rows, lambda r: r["pa_ft"])
    kinetic = rate(rows, lambda r: r["tas_mps"]**2/(2.*9.80665*.3048))
    indicated = mean(r["fpm"] for r in rows)
    if (card["comparison"]["metric"] != "fpm" or not all(20. < r["tas_mps"] < 100. for r in rows)
            or not math.isfinite(indicated) or not math.isfinite(expected)):
        raise ValueError("Missing climb signal")
    return dict(indicated=indicated, height=height, pressure=pressure, kinetic=kinetic, reference=expected,
                height_difference=height-indicated, pressure_difference=pressure-indicated,
                indicated_error=indicated-expected, height_error=height-expected, pressure_error=pressure-expected)


def smooth(x):
    u = min(1., max(0., x))
    return u*u*(3.-2.*u)


def shares(j):
    """Frozen G and the proposed continuous extension, in fractions of thrust."""
    low = .17*(1.-smooth((j-.302)/(.495-.302)))
    residual = .015*(1.-smooth((j-.65)/.10))
    if low >= 2.*residual:
        return low, low
    return low, residual+low*low/(4.*residual)


def estimate(card):
    """First-order excess-power change at the original measured operating point."""
    samples = card["samples"]
    impacts = []
    for r in samples:
        if not (300 < r["rpm"] < 4000 and 0 < r["thrust_n"] < 20000
                and 900 < r["kg"] < 1500 and 20. < r["tas_mps"] < 100.):
            raise ValueError("Invalid running sample")
        j = r["tas_mps"]/(r["rpm"]*1.8796/60.)
        old, candidate = shares(j)
        unit_speed = r["tas_mps"]*r["thrust_n"]*60/(r["kg"]*9.80665*.3048)
        impacts.append((j, .01*unit_speed, (candidate-old)*unit_speed))
    j, one, delta = (mean(values) for values in zip(*impacts))
    return dict(j=j, fpm_per_pct=one, loss_fpm=delta, projected_error=card["comparison"]["delta"]-delta)


def fit(runs):
    """Least-squares estimate from the five original climb fit points only."""
    if len(runs) != 5 or any(r["result"] == "rejected" for r in runs):
        raise ValueError("Require all five reference climbs")
    return (sum(r["fpm_per_pct"]*r["indicated_error"] for r in runs)
            / sum(r["fpm_per_pct"]**2 for r in runs))


def analyze(paths):
    targets = [c for c in review.matrix.CARDS+review.matrix.COVERAGE
               if c["name"].startswith("cl")]
    data = [(p.parent.parent.parent.name, p.parent.name.split("__")[0], json.loads(p.read_bytes()))
            for p in paths]
    result = review.review(data, targets)
    # Do not let a second accepted attempt quietly increase a group's weight.
    if (result["missing"] or len(data) != len(targets)
            or any(r["result"] == "rejected" for r in result["attempts"])):
        raise ValueError("Require one valid observation, including any miss, for every climb")
    by_group = defaultdict(list)
    for (source, name, card), attempt in zip(data, result["attempts"], strict=True):
        args = card["args"]
        group = f"{args['weight']}_{args['flaps']}" if not args["isa"] else "nonstandard"
        values = measure(card)
        if abs(values["indicated_error"]-attempt["delta"]) > .001:
            raise ValueError("Indicated comparison changed")
        by_group[group].append(dict(name=name, source=source, result=attempt["result"], isa_c=args["isa"],
                                     alt_ft=args["alt"], **values))
        if result["identity"][0].endswith("/r137g/SR20_G6.acf"):
            by_group[group][-1].update(estimate(card))
    baseline = [r for g in by_group.values() for r in g if "fpm_per_pct" in r
                and review.matrix.BY_NAME[r["name"]]["group"] == "fit"]
    return dict(identity=result["identity"], passed=result["passed"], groups=dict(by_group),
                approximate_pct=fit(baseline) if baseline else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="All climb trial.json paths from one build")
    print(json.dumps(analyze(parser.parse_args().files), indent=2, allow_nan=False))
