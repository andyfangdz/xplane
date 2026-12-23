"""Shared station, aircraft and restoration checks for handling traces."""
from math import radians, sin

from airframe import EMPTY_FS
from maneuvers import c, loading, path_angle, t


def offset_m(weight, cg):
    """Station arms in weight-balance.md, relative to the empty datum."""
    seats, tanks = loading(weight, cg)
    front, rear, bags = (seats+[0.])[:3]
    return .0254 * (front*(143.5-EMPTY_FS) + rear*(180.-EMPTY_FS)
                    + bags*(208.-EMPTY_FS) + sum(tanks)*(154.9-EMPTY_FS)) / weight


def check_setup(card):
    if (card["request"]["data"]["aircraft"]["path"] != card["acf"] or card["restore_errors"]
            or card["after"][t.PAUSED] != 1 or card["after"][c.LOCK] != 0
            or any(not abs(card["after"][key]-value) <= .01 for key, value in card["before"].items())):
        raise ValueError("Aircraft or control restoration mismatch")
    weight, cg = card["args"]["weight"], card["args"]["cg"]
    stations, fuel = loading(weight, cg)
    for key, expected in (("stations", stations), ("fuel", fuel)):
        if len(card[key]) < len(expected) or any(
                not abs(v - (expected[i]*t.KG if i < len(expected) else 0.)) < .12
                for i, v in enumerate(card[key])):
            raise ValueError("Incorrect station or fuel loading")


def centered_entry(card, speed, climb=False):
    """Recheck the six seconds of straight flight used to set trim and power."""
    datum = card["trimmed_entry"]
    rows = [r for r in card["trace"] if r["phase"] == "approach"]
    if (card["version"] < 137 or not card["args"].get("center_entry") or not rows
            or rows[-1] != datum or not abs(datum["trim"]) < .95 or not 0 < datum["throttle"] <= 1.
            or (not climb and not abs(path_angle(datum)+3.) < .05)):
        raise ValueError("Missing or invalid trimmed entry")
    window = [r for r in rows if datum["time"]-r["time"] <= 6.]
    if (not window or datum["time"] - window[0]["time"] < 5.79
            or any(not 0 < b["time"]-a["time"] <= .21 for a, b in zip(window, window[1:]))):
        raise ValueError("Incomplete steady trimmed entry")
    for r in window:
        ready = (r["fpm"] > 0 and r["throttle"] > .999 if climb else
                 r["tas_mps"] > 0 and abs(r["fpm"] + sin(radians(3.))*r["tas_mps"]/.00508) < 26.)
        if (not ready or not all(r[k] == 1 for k in ("active", "running", "lock", "coupled",
                "prop_override", "throttle_override")) or r["version"] != card["version"]
                or any(r[k] for k in ("warning", "paused", "servos", "conflict", "path_override"))
                or not (abs(r["trim"]-datum["trim"]) < .001 and abs(r["elevator"]) < .01
                        and abs(r["bank"]) < 2. and abs(r["g"]-1.) < .04 and abs(r["Q"]) < .6
                        and abs(r["flaps"]-(.5 if climb else 1.)) < .005 and abs(r["kias"]-speed) < .8
                        and r["wind_mps"] < .3 and r["stalled"] < .03)):
            raise ValueError("Not trimmed at speed on a steady approach or climb")
    return datum
