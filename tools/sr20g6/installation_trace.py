"""Replay installed propeller force against the old and extended curves.

Read only takeoff.json, reversal.json, rocker.json or maneuver.json files
whose flight results have been reviewed separately. This diagnostic keeps
the two curve predictions independent of the recorded loss. It neither
changes a flight score nor infers an exact frame from web telemetry.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median

import climb_motion

LABELS = ("low", "blend", "climb", "fade", "high")
EDGES = (.44, .495, .65, .75)


def measure(row, prop):
    """Use only usable engine data. The two pilots have distinct raw thrust keys."""
    if any(not math.isfinite(row[k]) for k in ("time", "rpm", "tas_mps", "prop_loss_n", prop)):
        raise ValueError("Non-finite force channel")
    if not (0 <= row["tas_mps"] < 150 and 300 < row["rpm"] < 4000
            and row["running"] and row["active"] and row["prop_override"]):
        return "inactive", None
    if row[prop] < 500.:
        return "small_or_negative", None
    if row[prop] >= 20000. or not 0. <= row["prop_loss_n"] < 6000.:
        raise ValueError("Unexpected thrust or loss")
    j = row["tas_mps"]/(row["rpm"]*1.8796/60.)
    old, revised = climb_motion.shares(j)
    value = row["prop_loss_n"]/row[prop]
    return LABELS[sum(edge <= j for edge in EDGES)], (value, old, revised)


def observations(card, filename):
    if (filename not in ("takeoff.json", "reversal.json", "rocker.json", "maneuver.json")
            or card.get("error") or card.get("restore_errors") or card.get("pause_error")
            or card["status"] not in ("within_tolerance_pending_log_review", "observation_pending_log_review",
                                      "out_of_tolerance", "diagnostic_only")):
        raise ValueError("Use a recorded trial with a complete trace")
    channel = "loss_thrust_n" if filename == "takeoff.json" else "thrust_n"
    rows = card["trace"]
    if not rows or any(not 0. < b["time"]-a["time"] <= .30 for a, b in zip(rows, rows[1:])):
        raise ValueError("Empty trace, duplicate observation or clock gap")
    for row in rows:
        yield measure(row, channel)


def summarize(points):
    differences = {}
    for i, key in enumerate(("original", "extended"), 1):
        difference = [100.*(v[0]-v[i]) for v in points]
        differences[key] = dict(mean_pp=mean(difference), mean_abs_pp=mean(map(abs, difference)),
                                max_abs_pp=max(map(abs, difference)),
                                over_one_pp=sum(abs(d) > 1. for d in difference))
    return dict(samples=len(points), median_pct=100.*median(p[0] for p in points), **differences)


def review(paths):
    identity = None
    hashes = set()
    counts = Counter()
    groups = defaultdict(list)
    for p in paths:
        data = p.read_bytes()
        card = json.loads(data)
        ident = (card["acf"], card["version"])
        if identity and ident != identity:
            raise ValueError("Mixed aircraft")
        identity = ident
        signature = hashlib.sha256(json.dumps(card["trace"], sort_keys=True).encode()).hexdigest()
        if signature in hashes:
            raise ValueError("Repeated trace")
        hashes.add(signature)
        used = 0
        for key, observation in observations(card, p.name):
            counts[key] += 1
            if observation:
                groups[key].append(observation)
                used += 1
        if not used:
            raise ValueError("No positive-thrust observations for a flight")
    if not groups:
        raise ValueError("No observations")
    return dict(identity=identity, flights=len(hashes), counts=dict(counts),
                groups={k: summarize(p) for k, p in groups.items()}, hashes=sorted(hashes))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path, nargs="+")
    print(json.dumps(review(parser.parse_args().records), indent=2, allow_nan=False))
