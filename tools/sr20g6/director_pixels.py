"""Read the FD bar angle against the pitch ladder in a fixed simulator view.

Only the paused 1296 x 759 pilot popup used by director_response.py is
supported. Body pitch is a coarse search hint for ladder ticks. The pitch
setting and commanded FD values play no part in the optical measurement.
"""
import argparse
import json
import math
from pathlib import Path
from statistics import mean, median

from PIL import Image

import director_response

# Centreline is between columns 586 and 587. Use the two wings separately
# to avoid both the transparent centre tip and the squared outer ends.
CX = 587
NOMINAL = 11.16
LADDER = ((10., 50), (7.5, 10), (5., 20), (2.5, 10), (0., 48),
          (-2.5, 10), (-5., 20), (-7.5, 10))


def fit(points):
    mx, my = map(mean, zip(*points))
    slope = sum((x-mx)*(y-my) for x, y in points)/sum((x-mx)**2 for x, _ in points)
    return slope, my-slope*mx


def tip(pixel, right):
    def magenta(r, g, b):
        return r > 170 and g < 88 and b > 175

    points = []
    for d in range(40, 91):
        col = CX+d if right else CX-1-d
        rows = [y for y in range(149, 361) if magenta(*pixel(col, y))]
        if rows and max(rows)-min(rows) < 15:
            points.append((d+.5, mean(rows)))
    if len(points) < 45:
        raise ValueError("Missing magenta wing")
    slope, peak = fit(points)
    if not -.16 <= slope <= .48 or max(abs(y-peak-slope*x) for x, y in points) > 1.5:
        raise ValueError("Unexpected command bar shape")
    return slope, peak


def locate(pixel, x, y, side):
    """Read one point along a banked ladder in the original screenshot."""
    return pixel(round(586.5+x*math.cos(side)+(y-295)*math.sin(side)),
                 round(295-x*math.sin(side)+(y-295)*math.cos(side)))


def tick(pixel, level, half, pitch, side):
    expected = round(295+(pitch-level)*NOMINAL)
    if not 178 <= expected <= 380:
        return None

    def near_white(colour):
        return min(colour) > 128 and max(colour)-min(colour) < 96

    rows = [(mean(near_white(locate(pixel, x+.5, y, side)) for x in range(-half, half)), y)
            for y in range(expected-10, expected+11)]
    best = max(rows)[0]
    if best <= .55:
        return None
    return mean(y for value, y in rows if value > .55 and best-value < .17)

def angle(frame, pitch):
    if (frame.size != (1296, 759) or frame.mode not in ("RGB", "RGBA")
            or not math.isfinite(pitch) or abs(pitch) >= 12.):
        raise ValueError("Unexpected pitch or view")

    def pixel(x, y):
        return frame.getpixel((x, y))[:3]

    (ml, bl), (mr, br) = tip(pixel, False), tip(pixel, True)
    if not .28 <= ml+mr <= .4:
        raise ValueError("The two wings disagree")
    # Intersect the two measured centre lines. Their angles give the
    # tilt of the wings-level command bars in the popup.
    side = .5*(math.atan(ml)-math.atan(mr))
    x = (bl-br)/(ml+mr)
    y = mr*x+br
    apex = x*math.sin(side)+(y-295)*math.cos(side)+295
    miss = x*math.cos(side)-(y-295)*math.sin(side)
    if abs(miss) > 8:
        raise ValueError("Bar and pitch ladder axes disagree")
    # Remove partial ticks, synthetic terrain lines and runway markings
    # by consistency with the rest of the pitch scale.
    marks = [(level, y) for level, half in LADDER
             if (y := tick(pixel, level, half, pitch, side)) is not None]
    if len(marks) < 4:
        raise ValueError("Missing pitch ladder")
    centre = median(y+level*NOMINAL for level, y in marks)
    valid = [(level, y) for level, y in marks if abs(y+level*NOMINAL-centre) < 1.35]
    if len(valid) < 4 or valid[0][0]-valid[-1][0] < 7.5:
        raise ValueError("Insufficient reliable pitch marks")
    slope, zero = fit(valid)
    if abs(slope+NOMINAL) > .16 or max(abs(y-zero-slope*x) for x, y in valid) > 1.2:
        raise ValueError("Incorrect pitch scale")
    return dict(angle_deg=(apex-zero)/slope, pixels_per_degree=-slope, zero_row=zero,
                bar_row=apex, marks=len(valid), angle_to_horizontal=math.degrees(side), centre_error_px=miss)


def review(folder):
    source = json.loads((folder/"director.json").read_bytes())
    result = director_response.review(source, folder)
    if result != source["result"] or not source["capture"]:
        raise ValueError("Expected verified director recording and screenshot")
    first, last = source["bracket"]
    if (any(first[k] != last[k] for k in ("time", "pitch", "bank", "flight_director_pitch_deg",
                                         "flight_director_roll_deg"))
            or abs(first["flight_director_roll_deg"]) > .5):
        raise ValueError("Moving view or command other than wings level")
    with Image.open(folder/"director.png") as frame:
        reading = angle(frame, first["pitch"])
    return dict(reading, trial=source["acf"], experiment=result["experiment"],
                residual_deg=reading["angle_deg"]-first["flight_director_pitch_deg"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="+", type=Path)
    for path in p.parse_args().folders:
        print(path.name, json.dumps(review(path), allow_nan=False))
