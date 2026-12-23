"""Measure the six cabin indicator lenses in fixed-view simulator captures.

Use the 1296 by 759 forward view produced by climate_card.py. These are
screen samples at full brightness. They cannot establish photometry.
"""
import argparse
import json
from pathlib import Path
from statistics import fmean

from PIL import Image

if __package__:
    from . import climate_card
else:
    import climate_card

# Physical positions, independent of the OBJ wiring and Field datarefs.
LENSES = {"defrost": (573, 274), "split": (574, 361), "foot": (575, 444),
          "panel": (577, 533), "ac": (674, 381), "recirc": (742, 381)}
ON = {"panel": ("panel",), "foot": ("foot",), "split": ("split",), "defrost": ("defrost",),
      "maximum": ("split", "ac", "recirc"), "no_control": ()}


def sample(frame):
    if frame.size != (1296, 759) or frame.mode not in ("RGB", "RGBA"):
        raise ValueError("Requires the standard simulator capture")
    return {key: fmean(channel for i in range(x-3, x+4) for j in range(y-3, y+4)
                       for channel in frame.getpixel((i, j))[:3])
            for key, (x, y) in LENSES.items()}


def separate(levels):
    if set(levels) != ON.keys() or any(set(row) != LENSES.keys() for row in levels.values()):
        raise ValueError("Incomplete views or lenses")
    lit, dark = [], []
    for pose, row in levels.items():
        for name, value in row.items():
            if not 0 <= value <= 255:
                raise ValueError("Invalid colour sample")
            (lit if name in ON[pose] else dark).append(value)
    # Project screen regression threshold for this camera, lighting and exposure.
    if min(lit)-max(dark) <= 60:
        raise ValueError("Expected and unlit cabin lenses do not separate")
    return dict(lit=[min(lit), max(lit)], dark=[min(dark), max(dark)], levels=levels)


def review(directory):
    log = json.loads((directory/"climate.json").read_bytes())
    climate_card.review(log, directory)
    levels = {}
    for name in ON:
        if abs(log["cabin_samples"][name]["brightness"]-1.) > .001:
            raise ValueError("Expected full brightness")
        with Image.open(directory/(name+".png")) as frame:
            levels[name] = sample(frame)
    return separate(levels)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(review(parser.parse_args().directory), indent=1))
