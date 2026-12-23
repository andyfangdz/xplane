"""Check failure panels and source keys in a completed adahrs_card.py run.

Calibrated only for the 1296 x 759 native X1000 PFD popup at idle. This
does not classify a transient AHRS ALIGN message as an ATTITUDE FAIL.
"""
from argparse import ArgumentParser
import hashlib
from io import BytesIO
import json
from pathlib import Path

from PIL import Image

# Expectations describe the interventions, independent of failure readback
# and independent of the plugin's EIS validity bits. Columns are the visible
# ADC and AHRS source numbers (zero outside the menu), then lost fields.
CASES = {
    "normal": (0, 0, ""), "sensors": (1, 1, ""), "first_out": (1, 1, "AT"),
    "both_out": (1, 1, "AT"), "second_restored": (1, 1, "AT"),
    "recovered": (1, 1, ""), "second_out": (1, 1, ""),
    "both_reverse": (1, 1, "AT"), "first_restored": (1, 1, ""),
    "healthy": (1, 1, ""), "using_two": (2, 2, ""),
    "lost_selected_two": (2, 2, "AT"), "lost_both_on_two": (2, 2, "AT"),
    "one_only_on_two": (2, 2, "AT"), "normal_again": (1, 1, ""),
    "two_air_one_att": (2, 1, "A"), "one_air_two_att": (1, 2, "T"),
    "primary": (1, 1, ""), "returned": (0, 0, ""),
}
for i in (1, 2):
    CASES[f"external_adc{i}"] = (1, 1, "A" if i == 1 else "")
    CASES[f"external_ahrs{i}"] = (1, 1, "T" if i == 1 else "")
    for prefix in ("external_pair", "overlap", "external_remains"):
        CASES[f"{prefix}_adc{i}"] = (1, 1, "AT" if i == 1 else "")
    CASES[f"external_on_two_adc{i}"] = (2, 2, "AT" if i == 2 else "")
    CASES[f"mixed_adc{i}"] = (2, 2, "AT")
    CASES[f"repaired_adc{i}"] = (1, 1, "")
FIELDS = {"airspeed": (305, 168, 379, 430), "altitude": (811, 172, 903, 420),
          "vertical speed": (909, 178, 946, 416), "attitude": (406, 124, 765, 380)}


def measure(label, frame, target=None):
    if frame.size != (1296, 759):
        raise ValueError(f"{label} expected 1296 x 759 popup")
    adc, ahrs, lost = CASES[label] if target is None else target
    errors = []

    def fraction(box, match):
        area = frame.crop(box)
        colors = area.getcolors(area.width*area.height)
        return sum(n for n, rgb in colors if match(*rgb))/(area.width*area.height)

    for name, box in FIELDS.items():
        red = fraction(box, lambda r, g, b: r >= 35 and g < 20 and b < 45)
        text = fraction(box, lambda r, g, b: r > 149 and g > 158 and b < 90)
        white = fraction(box, lambda r, g, b: min(r, g, b) > 209)
        expected = ("T" if name == "attitude" else "A") in lost
        # With no fault require scale or tape markings too. A blank frame fails.
        valid = red > .6 and text > .01 if expected else red < .1 and white > .002
        if not valid:
            errors.append(f"{label} {name} expected failure={expected}, "
                          f"red {red:.3f} yellow {text:.3f} white {white:.3f}")
    for name, x, selected in (("ADC1", 324, adc == 1), ("ADC2", 402, adc == 2),
                              ("AHRS1", 558, ahrs == 1), ("AHRS2", 636, ahrs == 2)):
        amount = fraction((x, 664, x+9, 679), lambda r, g, b: min(r, g, b) > 209)
        if (amount < .8 if selected else amount > .2):
            errors.append(f"{label} {name} selected={selected}, white {amount:.3f}")
    return errors


def review(folder, baseline=False):
    log = json.loads((folder/"adahrs.json").read_text(encoding="utf8"))
    labels = set(CASES)
    if baseline:
        labels -= {"two_air_one_att", "one_air_two_att"}
    if (log["status"] != ("diagnostic_only" if baseline else "passed") or log.get("error")
            or set(log["captures"]) != labels):
        raise ValueError("Requires a complete sensor selection run")
    for name in sorted(labels):
        raw = (folder/(name+".png")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != log["captures"][name]["sha256"]:
            raise ValueError(f"Changed capture {name}")
        with Image.open(BytesIO(raw)) as image:
            yield name, measure(name, image.convert("RGB"))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--baseline", action="store_true", help="Accept the 33-image pre-fix run")
    args = p.parse_args()
    records = dict(review(args.folder, args.baseline))
    errors = [e for row in records.values() for e in row]
    for error in errors:
        print(error)
    print(f"{len(records)} captures, {len(records)*8} checks, {len(errors)} discrepancies")
    raise SystemExit(int(bool(errors)))
