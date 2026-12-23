"""Review lighting_card.py --spill in the fixed 1296 x 759 night view.

The wingtip strip and its pool of light are separate rendering paths.
This checks visible contrast in simulator images, not real-world candela.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median

from PIL import Image, ImageStat

import lighting_card as card


BOXES = {
    "strip": (570, 206, 734, 248),
    "pavement": (445, 515, 745, 720),
    "background": (60, 515, 275, 720),
}
STATES = ("unlit", "wing", "expired")
TIME = card.EXTRA["time"]


def measure(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("Image digest mismatch")
        stream.seek(0)
        with Image.open(stream) as picture:
            if picture.size != (1296, 759):
                raise ValueError("Unexpected camera resolution")
            image = picture.convert("RGB")
    return {key: sum(ImageStat.Stat(image.crop(box)).mean)/3 for key, box in BOXES.items()}


def contrasts(frames):
    # Pair the target with a control patch in the same image. A flash
    # can illuminate both. Each state uses the median of three contrasts.
    result = {}
    for label in STATES:
        samples = frames[label]
        if len(samples) != 3 or not all(0 <= s[k] <= 255 for s in samples for k in BOXES):
            raise ValueError("Incomplete or invalid lighting sequence")
        result[label] = {k: median(x[k]-x["background"] for x in samples)
                         for k in ("strip", "pavement")}
    errors = []
    for key, minimum in (("strip", 30), ("pavement", 5)):
        for off in ("unlit", "expired"):
            if result["wing"][key] - result[off][key] < minimum:
                errors.append(f"Low {key} contrast against {off}")
    return dict(contrast=result, frames=frames, errors=errors)


def review(folder):
    log = json.loads((folder/"lighting.json").read_bytes())
    if (log["status"] != "pass_pending_image_and_log_review" or log["errors"]
            or log["restore_errors"] or card.judge(log["samples"])):
        raise ValueError("Lighting circuit check failed")
    frames, pose, last = {}, None, -1.
    for label in STATES:
        samples = frames[label] = []
        for suffix in ("", "_2", "_3"):
            name = label+suffix
            before, after = log["spill_states"][name]
            shot = log["captures"][name]
            if not last < before[TIME] <= shot["readback"][TIME] <= after[TIME] or not math.isfinite(after[TIME]):
                raise ValueError("Screenshot timing mismatch")
            last = after[TIME]
            for state in (before, after):
                pose = pose or state
                if not all(abs(state[k]-pose[k]) < .001 for k in card.HEAD):
                    raise ValueError("Camera moved")
                on = label == "wing"
                level = log["samples"]["relit"]["halo_level"] if on else 0.
                if (state[card.EXTRA["ground_lit"]] != on
                        or not math.isclose(state[card.EXTRA["halo_level"]], level, abs_tol=.001)):
                    raise ValueError("Wrong lamp state during exposure")
            samples.append(measure(folder/(name+".png"), shot["sha256"]))
    return contrasts(frames)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    result = review(parser.parse_args().folder)
    print(json.dumps(result, indent=2))
    raise SystemExit(2 if result["errors"] else 0)
