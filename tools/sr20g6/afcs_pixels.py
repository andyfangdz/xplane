"""Compare the PFD disconnect and single equipment alert to actual servo state.

Use only the stock English popup at 1296 by 759. Each frame is read again
from its hashed PNG. The expected state comes from the injected failure
and the order of acknowledgement and repair, not from a cockpit dataref.
"""
import argparse
import json
from pathlib import Path

import air_sensors as air
import afcs_card as a
from backup_card import require
from sensor_labels import frame_at

FAULT = {"pitch": 1, "roll": 2, "pitch_trim": 4, "ap_servos": 8, "keypads": 8, "panel": 0}
WORDS = {1: "PTCH", 2: "ROLL", 4: "PTRM", 8: "AFCS"}
STOPS = frozenset(("pitch", "roll", "keypads", "ap_servos"))
CONTROL = ("afcs_faults", "afcs_releases", "afcs_release_blocked")


def status_pixels(frame, multi=False):
    """Count fill plus contrast in each of the four character positions."""
    dx = 16 if multi else 0
    box = frame.crop((318+dx, 118, 378+dx, 133))
    def count(image, match):
        return sum(n for n, color in image.getcolors(900) if match(*color))
    red = count(box, lambda r, g, b: r > 166 and max(g, b) < 91)
    ink = [count(box.crop((x, 0, x+10, 15)), lambda r, g, b: min(r, g, b) > 150)
           for x in (10, 20, 30, 40)]
    return dict(red=red, ink=ink)


# White pixels in four equal-width cells of the legacy English popup.
# Measured in the PFD and combined MFD across the four observed labels.
# This distinguishes the axis and trim alerts even on a red background.
GLYPHS = {"PTCH": (43,32,41,46), "ROLL": (51,44,34,33),
          "PTRM": (43,32,55,58), "AFCS": (48,38,41,46)}


def identify(mark):
    if mark["red"] <= 500 or len(mark["ink"]) != 4:
        return None
    matches = []
    for word, target in GLYPHS.items():
        error = [abs(x-y) for x, y in zip(target, mark["ink"])]
        if max(error) <= 4 and sum(error) <= 9:
            matches.append(word)
    return matches[0] if len(matches) == 1 else None


def require_status(mark, expected, label):
    on = identify(mark) == expected
    off = mark["red"] < 26
    require(on if expected else off, f"{label} expected {expected or 'no equipment alert'}, got {mark}")


def verify_item(log, name, item):
    base, case = log["initial"], log["case"]
    initial = name == "normal"
    broken = name in ("early", "sustained", "ack")
    fault = FAULT[case] if broken else 0
    released = case in STOPS and not initial
    manual = case == "panel" and not initial
    acknowledged = released and (name in ("ack", "ack_restored")
                                 or (name == "restored" and not log["repair_first"]))
    warning = released and not acknowledged
    p = item["ap_pixels"]
    def check(ok, text):
        require(ok, f"{case} {name} {text}")
    require_status(item["status_pixels"], WORDS.get(fault), case+" "+name)
    for s in (item["before"], item["after"]):
        check(s["afcs_faults"] == fault, "equipment mask")
        check(s["afcs_release_blocked"] == base["afcs_release_blocked"], "blocked release")
        check(s["ap_disc_events"]-base["ap_disc_events"] == int(released), "event count")
        check(s["ap_disc_ack"]-base["ap_disc_ack"] == int(acknowledged), "ack count")
        check(s["ap_disc_cause"] == (4 if warning else 0), "disconnect cause")
        check(s["autopilot_has_power"] == int(not (broken and case == "keypads")), "controller power")
        if released or manual:
            check(not s["servos"] and not s["ap_lamp"] and s["flight_director_mode"] in (0, 1),
                  "unreleased servo demand")
            if case == "keypads":
                check(not s["flight_director_mode"], "director still drawing power")
            else:
                check(s["flight_director_mode"] == 1 and s["heading_mode"] == 1
                      and s["vertical_mode"] == 6, "HDG/ALT director changed")
        else:
            check(a.heading_alt(s) and s["ap_lamp"] and s["flight_director_mode"] == 2,
                  "unexpected AP change")
        if warning and name in ("sustained", "restored"):
            check(s["ap_disc_age_s"] > 5 and not s["autopilot_disconnect"],
                  "need a warning after the native disconnect ends")
    if warning:
        check(min(p["red"], p["white"]) > 32 and max(p["white"], p["red"]) > 220
              and p["green"] < 15 and p["amber"] < 12, f"missing AP warning {p}")
    elif released and case == "keypads":
        check(max(p["red"], p["green"], p["amber"]) < 12 and p["white"] < 45,
              f"stale AP/FD {p}")
    elif manual and name == "early":
        check(p["red"] < 12 and not p["ap"], f"false automatic warning {p}")
    elif manual or released:
        check(p["fd"] and not p["ap"] and max(p["red"], p["amber"]) < 12, f"missing FD {p}")
    else:
        check(p["ap"] and max(p["red"], p["amber"]) < 12, f"missing green AP {p}")


def verify(log, folder):
    case, start, end, frames = log["case"], log["initial"], log["after"], log["captures"]
    expected = {"normal", "early", "sustained", "restored"}
    release = case in STOPS
    ack = "ack_restored" if log["repair_first"] else "ack"
    if release:
        expected.add(ack)
    require(set(frames) == expected, f"{case} incomplete sequence {sorted(frames)}")
    for name, item in frames.items():
        image = frame_at(folder, log, name)
        require(air.ap_pixels(image) == item["ap_pixels"]
                and status_pixels(image) == item["status_pixels"], "Inconsistent image evidence "+name)
        verify_item(log, name, item)
    require(end["paused"] and not any(end[k] for k in ("breakers_open", "disc_held",
            "ap_disc_cause", "afcs_faults")), "Incomplete restoration")
    require(end["afcs_release_blocked"] == start["afcs_release_blocked"], "Unconfirmed release")
    n = end["afcs_releases"]-start["afcs_releases"]
    require(n == int(case in ("pitch", "roll", "ap_servos")), "Unexplained release count")
    if release:
        require(frames[ack]["after"]["ap_disc_pulses"] == end["ap_disc_pulses"]
                > start["ap_disc_pulses"], "Missing or continuing alert")
    else:
        require(end["ap_disc_pulses"] == start["ap_disc_pulses"], "False continuation")
    if release or case == "panel":
        dropped = False
        for s in log["trace"]:
            if not s["servos"]:
                dropped = True
            require(not (dropped and s["servos"]), "Servos re-engaged during the interrupted flight")
        require(dropped and not end["servos"], "No servo release")
    return len(frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    args = parser.parse_args()
    for folder in args.folders:
        log = json.loads((folder/"power.json").read_text(encoding="utf8"))
        require(log["status"] == "passed" and not log.get("error"), "Incomplete test")
        print(log["case"], verify(log, folder), "frames checked")


if __name__ == "__main__":
    main()
