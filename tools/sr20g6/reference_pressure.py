"""Check stopped-engine MAP against the recorder's own pressure altitude.

This is a consistency check only. Both channels are indications. An
engine-off residual cannot calibrate the sensor at low manifold pressure.
"""
from itertools import groupby
from statistics import median
import argparse
import json
from pathlib import Path

import reference_garmin as gar
import reference_idle as idle


def pressure(pa_ft):
    # Invert the pressure-altitude relation in reference_garmin.
    return 29.92126*(1-pa_ft/145442.2)**(1/.190263)


def ground(row):
    return (-500 <= row["pa_ft"] <= 1500 and 0 <= row["gs_kt"] < 4
            and row["kias"] < 20 and 0 < row["map_inhg"] < 40)


def stopped(r):
    return ground(r) and abs(r["rpm"]) <= 1 and abs(r["oil_psi"]) <= 5


def levels(rows):
    return dict(map_inhg=median(r["map_inhg"] for r in rows),
                ambient_inhg=median(pressure(r["pa_ft"]) for r in rows),
                offset_inhg=median(r["map_inhg"]-pressure(r["pa_ft"]) for r in rows))


def prior_low(run, start):
    """Last steady warm low RPM in the same minute before a shutdown."""
    if start < 6:
        return
    for i in range(start-1, max(4, start-61), -1):
        r = run[i]
        if not ground(r) or not -1 <= r["rpm"] <= 1000:
            return
        low = run[i-5:i+1]
        if (idle.level(low, 650, 800) and all(ground(p) and 158 <= p["oil_f"] <= 245
                                              and 650 <= p["rpm"] <= 800 for p in low)
                and run[start]["t"]-r["t"] <= 60):
            return low


def windows(rows, counts):
    for run in gar.continuous(rows):
        start = 0
        for off, chunk in groupby(run, stopped):
            n = sum(1 for _ in chunk)
            if off and n >= 12:
                band = run[start+6:start+12]
                v = levels(band)
                yield "stopped", v
                low = prior_low(run, start)
                if low:
                    z = levels(low)
                    yield "before_stop", dict(v, low_inhg=z["map_inhg"],
                                              low_rpm=median(r["rpm"] for r in low),
                                              relative_inhg=z["offset_inhg"]-v["offset_inhg"])
            start += n


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(gar.aggregate(args.folders, windows), indent=2, allow_nan=False))
