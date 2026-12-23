"""Time roll reversals independently on instrumented trials.

Read only completed maneuvers and the simulator log from the same session.
The frame observation never changes the pilot's original result.
"""
import argparse
import itertools
import json
import math
from pathlib import Path

import lateral_review as review
from settled_roll import settled


TAG = "[SR20 reversal] "
STATES = ("ready", "full", "approaching", "crossed")


def decode(line):
    fields = line.split(TAG, 1)[1].split()
    pairs = dict(s.split("=", 1) for s in fields)
    if len(fields) != 7 or set(pairs) != {"side", "frames", "max_gap", *STATES}:
        raise ValueError("Incomplete or duplicate reversal data")
    sign, count, gap = int(pairs["side"]), int(pairs["frames"]), float(pairs["max_gap"])
    frame = [tuple(map(float, pairs[key].split(","))) for key in STATES]
    if (sign not in (-1, 1) or count < 3 or not 0 < gap <= .070001
            or any(len(row) != 3 or not all(map(math.isfinite, row)) for row in frame)):
        raise ValueError("Invalid reversal data")
    a, b, c, d = frame
    # The elapsed time spans 'count' steps, including the input step.
    if (not 0 <= a[0] < b[0] < c[0] < d[0] or b[0]-a[0] > gap+1e-6
            or d[0]-c[0] > gap+1e-6 or d[0]-a[0] > count*(gap+1e-6)
            or abs(a[1]+30*sign) > 2.5 or abs(a[2]) >= .5
            or abs(b[1]+30*sign) > 2.5 or not 25 < c[1]*sign < 30 <= d[1]*sign <= 35
            or any(abs(row[2]-sign) > .002001 for row in frame[1:])):
        raise ValueError("Reversal timing, bank or roll input inconsistent")
    return dict(side=sign, frames=count, max_gap_s=gap, **dict(zip(STATES, frame)))


def compare(rows, event, sign, result):
    a, b, c, d = [event[key] for key in STATES]
    gap = event["max_gap_s"]
    start, sent, last, end = (rows[i]["time"] for i in (0, 1, -2, -1))
    # Pilot reads span multiple simulator frames. Require the onset and
    # crossing intervals to overlap within one observed frame on each end.
    if (event["side"] != sign or result["direction"] != ("right" if sign > 0 else "left")
            or not start < sent < last < end or start-gap > b[0] or sent+gap < a[0]
            or last-gap > d[0] or end+gap < c[0] or abs(a[1]-rows[0]["bank"]) > .6):
        raise ValueError("Simulator frames do not match this pilot interval")
    low, high = c[0]-b[0], d[0]-a[0]
    limit = result["limit_s"]
    timing = ("unscored" if limit is None else "within" if high <= limit
              else "late" if low > limit else "unresolved")
    return dict(**event, elapsed_low_s=low, elapsed_high_s=high, timing=timing,
                from_pilot_read_low_s=c[0]-start, from_pilot_read_high_s=d[0]-start)


def verify_hold(rows, side, lever, event):
    """Check the last second and actual starting bank of an extended hold."""
    if not rows or any(abs(event[k][1]-side*30.) > .05 for k in ("ready","full")):
        raise ValueError("Onset outside the precise bank target")
    i = len(rows)-1
    while i and rows[-1]["time"]-rows[i]["time"] < 1.:
        i -= 1
    if rows[-1]["time"]-rows[i]["time"] < 1. or not all(settled(s,side,lever) for s in rows[i:]):
        raise ValueError("Missing final second at the precise bank target")


def audit(log, cards):
    """Use only roll flights, given once each in their actual flight order."""
    records = [decode(line) for line in log.splitlines() if TAG in line]
    if not cards or len(records) != 2*len(cards):
        raise ValueError("Expected two completed frame observations per flight")
    out, identity, seen, pilot = [], None, set(), None
    for i, (name, card) in enumerate(cards):
        if card["mode"] != "roll":
            raise ValueError("Only roll flights may be compared")
        args = card["args"]
        precise = bool(args.get("settled_bank"))
        if precise != ("additional_hold_s" in card) or (precise and not card.get("pilot_sha256")):
            raise ValueError("Unexpected bank entry technique")
        this_pilot = (precise,card.get("pilot_sha256"))
        pilot = pilot or this_pilot
        if pilot != this_pilot:
            raise ValueError("Mixed bank entry techniques")
        centered = bool(args.get("center_entry"))
        fixed = args.get("roll_lever") is not None
        checks = review.evaluate([(name, card)], fixed=fixed, centered=centered)
        if identity is None:
            identity = checks["identity"]
        if identity != checks["identity"]:
            raise ValueError("Mixed aircraft or pilots")
        phases = review.validate(card, centered=centered)
        trace = tuple((p["time"], p["bank"], p["P"]) for rows in phases.values() for p in rows)
        if trace in seen:
            raise ValueError("Duplicate flight")
        seen.add(trace)
        if precise:
            holds = [list(rows) for phase,rows in itertools.groupby(card["trace"],lambda s:s["phase"])
                     if phase == "entry"]
        for j, (sign, result) in enumerate(zip((1, -1), checks["rolls"], strict=True)):
            frames = compare(phases[f"roll{sign:+d}"], records[i*2+j], sign, result)
            if precise:
                verify_hold(holds[j],-sign,args["roll_lever"],frames)
            out.append(dict(**result, observation=frames))
    return dict(identity=identity, rolls=out)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("log", type=Path, help="Simulator Log.txt for the instrumented session")
    cli.add_argument("cards", nargs="+", type=Path, help="Roll directories in flight order")
    options = cli.parse_args()
    flights = [(str(p), json.loads((p/"maneuver.json").read_bytes())) for p in options.cards]
    print(json.dumps(audit(options.log.read_text(encoding="utf-8", errors="replace"), flights),
                     indent=2, allow_nan=False))
