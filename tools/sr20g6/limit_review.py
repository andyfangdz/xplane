"""Separate a detected break from running out of aft stick on an idle approach.

These are simulator diagnostics. They cannot fill in missing break speeds
or replace a held-stall result in stall_gate.
"""
import argparse
import json
from math import isfinite
from pathlib import Path

from airframe import EMPTY_FS
from maneuver_checks import check_setup, offset_m
import maneuvers as m

MOMENT = m.t.MOD + "tune/flap_moment_full"


def event(card, approach):
    """Check both elevator hinges and the wing, independent of the summary."""
    end = approach[-1]
    detected = []
    for s in approach:
        if (m.broke(s, 1., 0.) or (s["stalled"] >= .12 and s["fpm"] < -800
                                  and s["time"]-approach[0]["time"] > 3 and s["elevator"] >= .999)):
            detected.append(s)
    if "break" in card:
        if ("at_stop" in card or "stop_end" in card or card["break"] != end
                or not detected or detected[0] != end):
            raise ValueError("Unsupported break")
        return "break"
    start = card["at_stop"]
    if detected or card["stop_end"] != end or start not in approach:
        raise ValueError("Ambiguous elevator endpoint")
    held = approach[approach.index(start):]
    if (not 5. <= end["time"]-start["time"] <= 5.21 or not all(map(m.at_aft_stop, held))
            or any(not 0 < b["time"]-a["time"] <= .21 for a, b in zip(held, held[1:]))):
        raise ValueError("Missing continuous full-up elevator and warning")
    return "elevator_limit"


def score(card):
    a = card["args"]
    if (card["status"] != "diagnostic_only" or card["mode"] != "stall" or not a["limit_study"]
            or not a["onset_recovery"] or not a["confirm_recovery"] or a["hold"] != 1.5
            or a["bank"] or a["power"] or a["pull"] or a["aileron"] or a["version"] < 137
            or a["version"] != card["version"] or a["acf"] != card["acf"]):
        raise ValueError("Expected a completed limit diagnostic")
    check_setup(card)
    moment = None
    if a["set"]:
        if (len(a["set"]) != 1 or a["flaps"] != 100 or set(card["settings_before"]) != {MOMENT}
                or not a["set"][0].startswith(MOMENT+"=")):
            raise ValueError("Incorrect temporary setting")
        moment = float(a["set"][0].split("=")[1])
    if bool(card.get("settings_before")) != bool(a["set"]):
        raise ValueError("Undeclared temporary setting")
    if moment is not None and not abs(card["settings_before"][MOMENT]+.40) < .0001:
        raise ValueError("Unrecognized original flap moment")
    expected_cm = moment if moment is not None else (-.40 if a["flaps"] == 100 else -.25)
    weight, cg = a["weight"], a["cg"]
    target = offset_m(weight, cg)
    entry = card["entries"][-1]
    if (entry["phase"] != "entry" or abs(entry["kias"]-m.ENTRY[a["flaps"]]) >= 2
            or abs(entry["bank"]) >= 2 or abs(entry["beta"]) >= 2 or abs(entry["fpm"]) >= 300):
        raise ValueError("Unstable entry")
    trace = card["trace"]
    approach, hold, recovery = ([r for r in trace if r["phase"] == phase]
                                for phase in ("approach", "hold", "recovery"))
    rows = approach + hold + recovery
    if (not approach or not hold or not recovery or trace[-1-len(rows):] != [entry, *rows]
            or not 1.5 <= hold[-1]["time"]-approach[-1]["time"] <= 1.71
            or any(not 0 < y["time"]-x["time"] <= .21 for x, y in zip(rows, rows[1:]))
            or any(abs(r["throttle"]) > .002 for r in approach[1:]+hold)
            or any(abs(r["throttle"]-1) > .002 for r in recovery[1:])):
        raise ValueError("Incomplete or inconsistent idle, hold or recovery")
    for r in rows:
        if (r["version"] != a["version"] or not all(isfinite(r[k]) for k in (
                "kcas", "kias", "alpha", "elevator", "elev_deg", "elev_right_deg", "tail_stalled",
                "stalled", "tail_alpha", "flap_cm", "P", "Q", "g", "fpm", "bank", "throttle", "alt_ft"))
                or any(r[k] != 1 for k in ("running", "lock", "active", "coupled", "prop_override", "throttle_override"))
                or any(r[k] for k in ("paused", "conflict", "servos", "path_override"))
                or not abs(r["flap_cm"]-expected_cm) < .0001
                or not (abs(r["kg"]/m.t.KG-weight) < 10 and abs(r["cg_offset_m"]-target) < .005
                        and abs(r["flaps"]-a["flaps"]/100) < .005 and abs(r["trim"]-a["trim"]) < .002
                        and r["wind_mps"] < .5 and abs(r["elev_deg"]-r["elev_right_deg"]) < .1)):
            raise ValueError("Loading, symmetry, conditions or controls changed")
    end = approach[-1]
    warn = next((s for s in approach if s["warning"]), None)
    if not warn or card.get("warning") != warn:
        raise ValueError("Missing or misreported warning")
    clear = [r for r in recovery if recovery[-1]["time"]-r["time"] <= 2.]
    if (card.get("unloaded") not in recovery or card.get("recovered") not in recovery
            or card.get("confirmed") != recovery[-1] or clear[-1]["time"]-clear[0]["time"] < 1.79
            or not all(map(m.recovery_clear, clear))):
        raise ValueError("Incomplete recovery")
    return dict(weight=weight, cg=cg, arm_in=EMPTY_FS+end["cg_offset_m"]/.0254, flaps=a["flaps"],
                trim=a["trim"], rate=a["rate"], setting=moment, flap_cm=end["flap_cm"],
                event=event(card, approach), warning_kias=warn["kias"], kias=end["kias"], kcas=end["kcas"],
                min_kias=min(s["kias"] for s in approach), alpha=end["alpha"], pitch=end["pitch"],
                stick=end["elevator"], elevator_deg=end["elev_deg"], fpm=end["fpm"], g=end["g"],
                tail_alpha=end["tail_alpha"], max_tail_separated=max(r["tail_stalled"] for r in approach),
                max_separated=max(r["stalled"] for r in approach), peak_bank=max(abs(r["bank"]) for r in rows),
                loss_ft=end["alt_ft"]-min(r["alt_ft"] for r in [end, *hold, *recovery]),
                clear_s=clear[-1]["time"]-end["time"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cards", nargs="+", type=Path)
    for path in parser.parse_args().cards:
        print(json.dumps({"run": str(path), **score(json.loads((path/"maneuver.json").read_bytes()))}))
