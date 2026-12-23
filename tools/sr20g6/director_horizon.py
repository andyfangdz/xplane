"""Measure roll cue alignment in the fixed pilot-view TO/GA captures.

Compare two features painted in one paused frame. The visible horizon may
lag body attitude when the test aircraft is rolling with the servos off.
"""
import argparse
from itertools import groupby, product
import json
import math
from pathlib import Path
from statistics import mean

from PIL import Image

import director_pixels as dp

# Two 50-column strips between the tapes and the ends of the V-bars.
STRIPS = (range(406, 456), range(718, 768))
CENTRE = 586.5


def candidates(frame, x):
    """Return centres of thin, pale segments. Ignore broad white fills."""
    def white(y):
        colour = frame.getpixel((x, y))[:3]
        return min(colour) > 140 and max(colour)-min(colour) < 95

    result = []
    for hit, rows in groupby(range(236, 354), white):
        if hit:
            segment = list(rows)
            if len(segment) <= 4:
                result.append(mean(segment))
    return result


def horizon(frame):
    """Fit one continuous line without consulting bar position or datarefs."""
    if frame.size != (1296, 759) or frame.mode not in ("RGB", "RGBA"):
        raise ValueError("Use a full-size director capture")
    bands = [{x-CENTRE: candidates(frame, x) for x in window} for window in STRIPS]
    # Seed from three columns per side, avoiding dependence on any one pixel.
    seeds = [[(x, y) for x, ys in list(b.items())[5::19] for y in ys] for b in bands]

    def agree(m, b):
        rows = []
        for band in bands:
            start = len(rows)
            for x, ys in band.items():
                predicted = m*x+b
                if ys:
                    best = min(ys, key=lambda v: abs(v-predicted))
                    if abs(best-predicted) <= 1.25:
                        rows.append((x, best))
            if len(rows)-start < 45:
                return []
        return rows

    valid = []
    for (x1, y1), (x2, y2) in product(*seeds):
        m = (y2-y1)/(x2-x1)
        b = y1-m*x1
        if abs(m) > .18 or not 275 <= b <= 305:
            continue
        points = agree(m, b)
        if not points:
            continue
        points = agree(*dp.fit(points))
        if not points:
            continue
        m, b = dp.fit(points)
        rms = math.sqrt(mean((y-m*x-b)**2 for x, y in points))
        if rms <= .55 and 275 <= b <= 305 and abs(m) <= .18:
            valid.append((len(points), rms, m, b))
    if not valid:
        raise ValueError("Missing or discontinuous horizon")
    count, rms, m, b = min(valid, key=lambda z: (-z[0], z[1]))
    if any(abs(u-m)*180+abs(v-b) > 1.25 for _, _, u, v in valid):
        raise ValueError("Ambiguous horizon")
    return dict(horizon_deg=-math.degrees(math.atan(m)), centre_row=b,
                columns=count, rms_px=rms)


def review(folder):
    """Require matching bracketed telemetry and the original screenshot."""
    bars = dp.review(folder)
    with Image.open(folder/"director.png") as frame:
        fitted = horizon(frame)
    bar = bars["angle_to_horizontal"]
    return dict(fitted, bars_deg=bar, horizon_minus_bars_deg=fitted["horizon_deg"]-bar)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    for root in parser.parse_args().folders:
        print(root.name, json.dumps(review(root), allow_nan=False))
