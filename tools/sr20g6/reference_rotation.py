"""One-hertz pitch and speed during departure, without inferring wheel contact.

Actual observations are aggregated within files, then by recorder. Simulator
samples use the same filter at 25 clock offsets. Offsets are not extra flights.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median

import reference_garmin as gifd
import reference_runway as runway
import rotation_review

# Overlapping sensitivity bands. Never add the counts across bands.
BANDS = {
    "low_5": (171., 5.), "low_isa": (17., 15.), "low_22": (171., 22.),
    "low_30": (171., 30.), "high_isa": (4227., 6.63), "high_30": (4227., 30.),
}


def observation(run, i, counts, speed):
    """Use an IAS crossing as the common clock. Include level or falling pitch."""
    start = next((j for j in range(i-1, max(-1, i-31), -1) if 0 <= run[j]["gs_kt"] <= 15), None)
    if start is None or any(r["kias"] >= 52 for r in run[start:i]):
        return
    early = [r["pitch"] for r in run[start:i] if 20 <= r["gs_kt"] <= 40]
    if len(early) < 3 or not all(map(math.isfinite, early)):
        counts["missing_pitch_reference"] += 1
        return
    reach = next((j for j in range(i, min(i+21, len(run))) if run[j]["kias"] >= speed), None)
    if reach is None or reach == i or reach+5 >= len(run):
        counts["missing_speed_or_duration"] += 1
        return
    segment = run[i:reach+6]
    for r in segment:
        if not (math.isfinite(r["pitch"]) and abs(r["bank"]) <= 5 and 45 <= r["kias"] <= 110
                and 2450 <= r["rpm"] <= 2850 and 15 <= r["map_inhg"] <= 32):
            counts["other_power_bank_or_speed"] += 1
            return
    if not (math.isfinite(run[i]["oat_c"]) and math.isfinite(run[i]["pa_ft"])):
        counts["missing_atmosphere"] += 1
        return
    baseline = median(early)
    att = [r["pitch"]-baseline for r in run[reach:reach+6]]
    drop = max(max(att[:k+1])-p for k, p in enumerate(att))
    point = dict(pa_ft=run[i]["pa_ft"], oat_c=run[i]["oat_c"], early_deg=baseline,
                 to_cue_s=reach-i, kias_0=run[reach]["kias"], gain_5_kt=segment[-1]["kias"]-run[reach]["kias"],
                 pitch_0_deg=att[0], pitch_2_deg=att[2], pitch_5_deg=att[5],
                 peak_deg=max(att), drop_deg=drop, rpm=median(r["rpm"] for r in segment))
    return point


def for_speed(rows, counts, speed):
    for run in gifd.continuous(rows):
        stop = -1
        for i in range(1, len(run)):
            if i <= stop or not run[i-1]["kias"] < 52 <= run[i]["kias"]:
                continue
            point = observation(run, i, counts, speed)
            if not point:
                continue
            stop = i + point["to_cue_s"] + 5
            yield "all", point
            for name, (alt, temp) in BANDS.items():
                if abs(point["pa_ft"]-alt) <= 500 and abs(point["oat_c"]-temp) <= 5:
                    yield name, point


def windows(rows, counts):
    # Both clocks apply to all real records. The files do not establish
    # either the loading or a rotation cue.
    for speed in (63, 71):
        for name, point in for_speed(rows, counts, speed):
            yield f"ias{speed}_{name}", point


def sample(card):
    info = rotation_review.examine(card)
    speed = {3150: 71, 2600: 63}[info["weight_lb"]]
    results = []
    misses = Counter()
    for tick in range(25):
        grid = runway.grid(card["trace"], tick/25)
        for index, row in enumerate(grid):
            row["new_run"] = index == 0
        selected = [s for label, s in for_speed(grid, misses, speed) if label == "all"]
        if len(selected) > 1:
            raise ValueError("Ambiguous takeoff sequence")
        results.extend(selected)
    summaries = {}
    if results:
        for k in results[0]:
            values = [r[k] for r in results]
            summaries[k] = {key: round(op(values), 4)
                            for key, op in (("minimum", min), ("median", median), ("maximum", max))}
    return dict(aircraft=Path(card["acf"]).parent.name, weight_lb=info["weight_lb"],
                field=info["field"], pilot=info["pilot"], variant=info["pilot_variant"],
                oat=info["oat"], status=info["status"], rejections=info["rejections"],
                frame_review=info["frame_review"], offsets=len(results), clock_kias=speed, excluded=dict(misses),
                samples=summaries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folders", nargs="+", type=Path, required=True)
    parser.add_argument("--takeoffs", nargs="*", type=Path, default=[])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sims = [sample(json.loads(path.read_bytes())) for path in args.takeoffs]
    data = gifd.aggregate(args.folders, windows)
    data.update(simulator=sims, bands=BANDS, diagnostic_only=True)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
