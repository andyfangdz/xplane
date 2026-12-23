"""Compare runway pitch with the GIFD reader's one-second windows.

Use 22 C KCDW calm trials. Run the runway and impact reviews separately.
The 25 alignments describe sampling uncertainty in a single simulator
trace. No relative timestamp here represents tire contact.
"""
import argparse
from collections import defaultdict
import itertools
import json
import math
from pathlib import Path
from statistics import median

import reference_circuits as rc
import reference_garmin as gifd


def checks(kind, card):
    if (card.get("field", "KCDW") != "KCDW" or card.get("requested_oat_c") != 22
            or card.get("crosswind_kt", 0) != 0 or card.get("measurement_rejections")
            or card.get("pilot_variant") or card.get("screen") or card.get("restore_errors")):
        raise ValueError("Use a restored, standard 22 C calm runway exercise")
    if card.get("envelope"):
        import landing_envelope
        if (kind != "landing" or card["status"] != "envelope_pending_frame_review"
                or landing_envelope.check_setup(card)):
            raise ValueError("Invalid landing sensitivity exercise")
    else:
        rc.simulated(kind, card)
    if kind == "landing" and card["flaps_pct"] != 100:
        raise ValueError("Expected a full-flap approach")
    rows = card["trace"]
    if (not rows or any(not 0 < r["time"]-p["time"] <= .18 for p, r in zip(rows, rows[1:]))
            or any(r.get("sim_rate", 1) != 1 or r.get("ground_rate", 1) != 1
                   or r["paused"] or not r["active"] or r["wind_mps"] > .5 for r in rows)):
        raise ValueError("Missing simulator time, speed, weather or model state")


def grid(rows, offset):
    """Pick the first measurement on or after each tick. Do not interpolate."""
    index = 0
    result = []
    while (stamp := rows[0]["time"]+offset+len(result)) <= rows[-1]["time"]:
        while rows[index]["time"] < stamp:
            index += 1
        raw = rows[index]
        if stamp+.18 < raw["time"]:
            raise ValueError("Missing time coverage")
        s = {k: raw[k] for k in ("kias", "pitch", "bank", "fpm", "pa_ft", "rpm", "map_inhg", "oat_c")
             if k in raw}
        s["gs_kt"] = raw["groundspeed"]*3600/1852
        s["gph"] = raw["fuel_kg_s"]*600/.45359237
        if "gamma" in raw:
            # Landing cards correct the local vertical for the scenery origin.
            # Use the same ground path in these calm runs, before aggregation.
            path = math.degrees(math.atan2(s["fpm"]*.3048/60, max(1., raw["groundspeed"])))
            if not math.isclose(path, raw["gamma"], abs_tol=1e-4):
                raise ValueError("Inconsistent path angle")
            s["path_relative_deg"] = s["pitch"]-path
        if not all(math.isfinite(v) for v in s.values()):
            raise ValueError("Non-finite runway observation")
        result.append(s)
    return result


def windows(kind, rows):
    if kind == "takeoff":
        i = next((i for i, r in enumerate(rows) if r["kias"] >= 52), None)
        if not i:
            return {}
        after = list(itertools.takewhile(lambda x: 52 <= x["kias"] <= 70, rows[i:i+16]))
        change = gifd.departure_change(rows[max(0, i-20):i+1], after)
        return {"pitch_22": change, "departure_22": gifd.point(after) if len(after) >= 3 else None}
    i = next((i for i in range(1, len(rows)) if rows[i-1]["kias"] >= 52 > rows[i]["kias"]), None)
    if not i or i < 45:
        return {}
    segment = rows[i-45:i-6]
    final = [r for r in segment if 75 <= r["kias"] <= 85 and -800 <= r["fpm"] <= -160
             and abs(r["bank"]) <= 10]
    stable = gifd.approach(segment)
    return {"final_22": gifd.point(final) if len(final) >= 5 else None,
            "approach_22": stable, "landing_pitch_22": gifd.landing_change(stable, rows[i:i+21])}


def compare(path):
    card = json.loads(path.read_bytes())
    kind = path.stem
    checks(kind, card)
    values = defaultdict(list)
    for n in range(25):
        for label, point in windows(kind, grid(card["trace"], n/25)).items():
            if point:
                values[label].append(point)
    if not values:
        raise ValueError("No comparable one-second windows")
    return dict(version=card["version"], weight_lb=card.get("weight_lb", 3150),
                cg=card.get("cg", "standard"), mode=kind,
                segments={label: dict(offsets=len(points),
                                      medians={key: round(median(p[key] for p in points), 3)
                                               for key in sorted(points[0])})
                          for label, points in values.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials", type=Path, nargs="+", help="takeoff.json or landing.json")
    print(json.dumps([compare(path) for path in parser.parse_args().trials], indent=2, allow_nan=False))
