"""Replay warm go-arounds, separating the two physical flap movements.

All heights are geometric feet. A drop while still descending can span a
flap command. These overlapping measures must not be summed or interpreted
as the aerodynamic effect of moving the flaps in isolation.
"""
import json
from itertools import pairwise
import math
from pathlib import Path
import sys

import reference_reversal as reference
import warm_reversal as w


def windows(entry, rows):
    if (not rows or any(not math.isfinite(r[k]) for r in [entry, *rows]
                        for k in ("flaps", "alt_ft", "time", "kias", "fpm"))
            or any(not 0 < q["time"]-p["time"] <= .21 or q["flaps"] > p["flaps"]+.001
                   for p, q in pairwise([entry, *rows]))
            or abs(entry["flaps"]-1.) > .005 or rows[-1]["flaps"] > .005):
        raise ValueError("Invalid flap or altitude trace")

    def first(threshold):
        return next(i for i, r in enumerate(rows) if r["flaps"] <= threshold)

    # First observed departure from each detent through arrival at the next.
    a, b, c, d = map(first, (.995, .505, .495, .005))
    if not a < b < c < d < len(rows)-1:
        raise ValueError("Missing flap travel or acceleration interval")

    def measure(part):
        return dict(start_s=part[0]["time"]-entry["time"], end_s=part[-1]["time"]-entry["time"],
                    dip_ft=w.m.height_dip(part), gain_ft=part[-1]["alt_ft"]-part[0]["alt_ft"],
                    entry_fpm=part[0]["fpm"], minimum_kias=min(r["kias"] for r in part))

    return dict(full_to_half=measure(rows[a:b+1]), at_half=measure(rows[b:c]),
                half_to_clean=measure(rows[c:d+1]), clean=measure(rows[d:]))


def replay(card):
    summary = w.score(card)
    if json.loads(json.dumps(summary)) != card["result"]:
        raise ValueError("Original go-around score changed")
    final, climb = w.segments(card)
    entry = final[-1]
    stats = windows(entry, climb)
    sequence = w.replay(entry, climb, summary["ramp"])
    cleanup = w.m.cleanup_stats(climb[climb.index(sequence.clean):])
    if abs(cleanup["after_travel_dip_ft"]-stats["clean"]["dip_ft"]) > .001:
        raise ValueError("Acceleration windows disagree")
    return dict(weight=summary["case"][0], cg=summary["case"][1], path=summary["path"],
                ramp=summary["ramp"], loss_ft=summary["loss_ft"], minimum_kias=summary["minimum_kias"],
                peak_rpm=summary["peak_rpm"], **stats, **w.m.rpm_response(entry, climb),
                cadence=reference.cadence(entry, climb))


def review(cards):
    check = w.review(cards)
    if check["missing"] or len(check["runs"]) != 12:
        raise ValueError("Need both loads, both approach paths and three lever rates")
    return [replay(c) for c in cards]


if __name__ == "__main__":
    result = review([json.loads(Path(p).read_bytes()) for p in sys.argv[1:]])
    print(json.dumps(result, indent=1, allow_nan=False))
