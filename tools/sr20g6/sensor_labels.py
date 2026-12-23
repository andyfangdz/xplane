"""Inspect the PFD sensor labels in signed-off display captures.

For the calibrated English 1296 x 759 popups only. Expected labels come
from the test inputs and native key highlights. The plugin's published
comparison mask is not used to decide whether a badge should be present.
"""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path

from PIL import Image

from adahrs_pixels import CASES, measure


POSITIONS = {
    "IAS": (251, 310), "ALT": (656, 310), "HDG": (504, 407),
    "ROL": (616, 93), "PIT": (656, 93),
}

EARLY = {**POSITIONS, "IAS": (157, 310), "ALT": (729, 310)}


def frame_at(folder, log, name):
    raw = (folder/(name+".png")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != log["captures"][name]["sha256"]:
        raise ValueError("Changed capture "+name)
    with Image.open(BytesIO(raw)) as im:
        if im.size != (1296, 759):
            raise ValueError("Unexpected popup dimensions")
        return im.convert("RGB")


def counts(im, x, y, width, multi=False):
    """Count the fill and contrasting glyphs within a 20 texel box."""
    def point(u, v):
        return (round((178 if multi else 162) + u*940/1024), round(69+v*612/768))

    area = im.crop((*point(x+1, y+1), *point(x+width-1, y+19)))
    colors = area.getcolors(area.width*area.height)

    def ratio(match):
        return sum(n for n, rgb in colors if match(*rgb))/(area.width*area.height)

    return dict(white=ratio(lambda r, g, b: min(r, g, b) > 211),
                # The small white badges resolve to antialiased grey text
                # (darkest samples about 60-81 after popup scaling).
                dark=ratio(lambda r, g, b: max(r, g, b) < 136),
                blue=ratio(lambda r, g, b: r < 35 and 49 < g < 133 and 119 < b < 215),
                amber=ratio(lambda r, g, b: min(r, g) > 177 and b < 63))


def temperature(im, failed):
    """Require live white readings or BOTH maroon flags with yellow legends."""
    errors = []
    for name, x in (("OAT", 165), ("ISA", 246)):
        area = im.crop((x, 644, x+73, 658))
        colors = area.getcolors(area.width*area.height)
        maroon = sum(n for n, (r, g, b) in colors if r > 33 and g < 27 and b < 50)
        yellow = sum(n for n, (r, g, b) in colors if r > 152 and g > 149 and b < 89)
        white = sum(n for n, rgb in colors if min(rgb) > 180)
        if not (maroon > 570 and yellow > 23 and white < 10 if failed
                else white > 65 and maroon < 24 and yellow < 12):
            errors.append(f"{name} failed={failed} maroon {maroon} yellow {yellow} white {white}")
    return errors


def check(im, selection, air, att, multi=False, amber=(), early=False):
    """Check five comparator positions and both source-label rows."""
    errors = []
    for field, (x, y) in (EARLY if early else POSITIONS).items():
        got = counts(im, x, y, 38, multi)
        expected = air if field in ("IAS", "ALT") else att
        background = "white" if expected else "amber" if field in amber else None
        if background:
            ok = got[background] > .42 and got["dark"] > .05
        else:
            ok = max(got["white"], got["amber"]) < .35
        if not ok:
            errors.append(f"{field} expected {background} {got}")
    badges = [k for k, side in enumerate(selection) if side == 2]
    for i in range(2):
        got = counts(im, 248, 61+21*i, 128, multi)
        expected = i < len(badges)
        if not (got["blue"] > .45 and got["white"] > .035 if expected else got["blue"] < .18):
            errors.append(f"source row {i+1} expected {expected} {got}")
        elif expected:
            # USING ADC2 is one fixed-width cell shorter than USING AHRS2.
            # This also catches swapped badge order with both on channel 2.
            left = 391+16*multi
            top = round(69+(62+21*i)*612/768)
            text = [x for x in range(116) if any(min(im.getpixel((x+left, top+d))) > 175
                                                 for d in range(13))]
            length = 99+10*badges[i]
            if not text or abs((max(text)-min(text)+1) - length) > 2:
                errors.append(f"source row {i+1} incorrect label for selection {selection}")
    return errors


def highlights(im, multi=False):
    """Read selected ADC and AHRS from the highlighted native softkeys."""
    shift = 16 if multi else 0

    def lit(x):
        area = im.crop((x+shift, 664, x+shift+9, 679))
        return sum(n for n, rgb in area.getcolors(200) if min(rgb) > 209) > 100

    state = []
    for pair in ((324, 402), (558, 636)):
        flags = [lit(x) for x in pair]
        if sum(flags) != 1:
            raise ValueError("Missing or ambiguous native source selection")
        state.append(flags.index(True)+1)
    return tuple(state)


def automatic(folder):
    required = set(("ready automatic automatic_native total_loss survivor_back after_repair "
                    "repair_native primary_again manual in_menu manual_secondary pilot_overrode "
                    "secondary_lost no_alternate primary_repaired_first temperatures oat1_on_one "
                    "oat1_on_two oat2_on_one oat2_on_two normal_restored").split())
    log = json.loads((folder/"automatic.json").read_text(encoding="utf8"))
    if (log["status"] != "passed" or log.get("error") or set(log["captures"]) != required
            or set(log["inputs"]) != required):
        raise ValueError("Incomplete transfer exercise")
    for name, row in log["inputs"].items():
        im = frame_at(folder, log, name)
        adc, ahrs = row["target"]
        opened = row["opened"]
        pair = (adc, ahrs)
        air, att = (opened[v-1] for v in pair)
        failed = ("A" if air else "") + ("T" if att else "")
        source = pair if row["menu"] else (0, 0)
        errors = measure(name, im, (*source, failed))
        errors.extend(check(im, pair, any(opened), any(opened)))
        errors.extend(temperature(im, air or adc == row["oat"]))
        yield name, errors


def review(folder, early=False):
    if not early and (folder/"automatic.json").is_file():
        yield from automatic(folder)
        return
    path = folder/"adahrs.json"
    probe = not path.is_file()
    if probe:
        path = folder/"reversion.json"
    log = json.loads(path.read_text(encoding="utf8"))
    if log["status"] != ("observations_only" if probe else "passed") or log.get("error"):
        raise ValueError("Incomplete sensor exercise")
    if not probe and set(log["captures"]) != set(CASES):
        raise ValueError("Wrong sensor run")
    rows = {r["label"]: r for r in log["observations"]}
    if "adc_source" not in rows["initial"]:
        raise ValueError("Requires a trial with source tracking")
    for name in sorted(log["captures"]):
        im = frame_at(folder, log, name)
        multi = name.startswith("backup_multi")
        row = rows[name]
        suffix = "_mfd" if multi else ""
        tracked = tuple(row[k+suffix] for k in ("adc_source", "ahrs_source"))
        if name in ("normal", "returned"):
            expected = (1, 1)
        else:
            expected = highlights(im, multi)
        if probe:
            air = name.endswith(("_adc1", "_adc2")) or name in ("adc1_lost", "adc1_once", "adc1_twice")
            att = name in ("ahrs1_lost", "ahrs1_once", "ahrs1_twice")
        else:
            inputs = log["inputs"][name]
            air = any(inputs["opened"]) or any(x.startswith("adc") for x in inputs["external"])
            att = any(inputs["opened"]) or any(x.startswith("ahrs") for x in inputs["external"])
        errors = check(im, expected, air, att, multi, early=early)
        if not early and not name.startswith("backup_"):
            lost_air = air if probe else "A" in CASES[name][2]
            errors.extend(temperature(im, lost_air))
        if tracked != expected:
            errors.append(f"tracked {tracked}, native keys {expected}")
        yield name, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="+")
    parser.add_argument("--early", action="store_true", help="Review the H trial before the OAT overlay")
    args = parser.parse_args()
    total = differences = checks = 0
    for folder in args.folder:
        for name, errors in review(folder, args.early):
            total += 1
            checks += 8 if args.early or name.startswith("backup_") else 10
            if (folder/"automatic.json").is_file():
                checks += 8
            for err in errors:
                differences += 1
                print(name, err)
    print(f"{total} captures, {checks} checks, {differences} discrepancies")
    raise SystemExit(int(bool(differences)))
