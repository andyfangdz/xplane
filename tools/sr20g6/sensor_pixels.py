"""Independently check the visible red and amber ENGINE failure crosses.

Read-only. Pass the completed sensor_card.py instrument run. The calibrated
coordinates refer to the 1296 x 759 MFD popup in the hidden harness.
"""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path

from PIL import Image

# Each entry identifies the bounds of the two strokes in the popup.
# The expected pattern uses the failure selected in the test, independently
# of the display's diagnostic bit mask.
DIALS = {
    "power": (267, 24), "rpm": (457, 24), "map": (647, 24), "flow": (837, 24),
    "oil_t": (1003, 14), "oil_p": (1050, 14),
}
BOXES = {
    "cht": [(255, 347, 412, 483)], "egt": [(578, 347, 735, 483)],
    "elec": [(x-15, 342, x+15, 424) for x in (839, 881, 926, 987, 1032, 1078)],
    "qty": [(826, 466, 849, 537), (869, 466, 892, 537)],
    "calc": [(x-16, y-6, x+16, y+6) for x, y in
             ((1036, 461), (1036, 485), (1049, 509), (1036, 533), (1036, 557))],
    "oat": [(847, 630, 1071, 646)],
}
for key, (center, half) in DIALS.items():
    width = 21 if key.startswith("oil_") else 48
    shift = (-16 if key == "oil_t" else 16) if key.startswith("oil_") else 0
    BOXES[key] = [(center+shift-width, 173 if shift else 177,
                   center+shift+width, 208 if shift else 217),
                  (center-half, 240, center+half, 255)]
EXPECTED = {
    "engine": set(), "normal": set(), "adc1_adc2": {"oat", "power"},
    "oat1_oat2": {"oat"}, "rpm": {"rpm", "power"}, "map": {"map", "power"},
    "flow": {"flow", "calc"}, "qty": {"qty"}, "oil_p": {"oil_p"},
    "oil_t": {"oil_t"}, "cht": {"cht"}, "egt": {"egt"},
    "gea": set(BOXES)-{"oat", "calc"},
}

SPLIT = {"adc1": {"oat", "power"}, "adc2": set(), "oat1": {"oat"}, "oat2": set()}


def evidence(image, box, red):
    """Count matching neighborhoods on each arm, away from the intersection."""
    def color(x, y):
        r, g, b = image.getpixel((x, y))[:3]
        return r >= 164 and b < 91 and (g < 85 if red else g >= 157)

    x0, y0, x1, y1 = box
    def near(f, g):
        x = round(x0+f*(x1-x0))
        y = round(y0+g*(y1-y0))
        return any(color(x+i, y+j) for i in range(-2, 3) for j in range(-2, 3))

    return [sum(near(f if left else 1-f, f if top else 1-f) for f in (.09, .19, .29))
            for left in (True, False) for top in (True, False)]


def measure(name, image):
    if image.size != (1296, 759):
        raise ValueError(f"{name} unexpected popup size {image.size}")
    marked = clear = 0
    for key, boxes in BOXES.items():
        for box in boxes:
            arms = evidence(image, box, key == "qty")
            if key in (SPLIT[name] if name in SPLIT else EXPECTED[name]):
                if min(arms) < 2:
                    raise ValueError(f"{name} missing {key} flag in {box}, hits {arms}")
                marked += 1
            else:
                if min(arms) >= 2:
                    raise ValueError(f"{name} unexpected {key} flag in {box}")
                clear += 1
    return marked, clear


def review(folder):
    log = json.loads((folder/"sensors.json").read_bytes())
    expected = EXPECTED.copy()
    if "sr20g6/field/adc_source" in log.get("before", {}):
        expected.update(SPLIT)
    if log["status"] != "pass" or log.get("error") or set(log["captures"]) != set(expected):
        raise ValueError("Requires complete instrument run")
    for name in expected:
        raw = (folder/(name+".png")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != log["captures"][name]["sha256"]:
            raise ValueError(f"Changed capture {name}")
        with Image.open(BytesIO(raw)) as image:
            yield name, measure(name, image.convert("RGB"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    for label, (flags, clean) in review(parser.parse_args().folder):
        print(f"{label} {flags} flagged, {clean} clear")
