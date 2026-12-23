"""Compare anonymized AFCS transitions recorded at 1 Hz in SR20 GIFD files.

Give one --recordings directory per local collection. No mode text from a
file is copied into the report. The unit here is a transition, not a flight.
The file and device counts expose repeated sampling on one system.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import median

import reference_garmin as g


# PichC is the recorder column spelling. A reference is not aircraft attitude.
EXTRA = {
    "AfcsOn": ("afcs", "bool"), "RollM": ("roll_mode", "enum"), "PitchM": ("pitch_mode", "enum"),
    "RollC": ("roll_cmd", "deg"), "PichC": ("pitch_cmd", "deg"), "VSpdG": ("gps_vvi", "fpm"),
    "E1 %Pwr": ("pct", "%"),
}
LATERAL = frozenset("NONE HDG WL GPS TO ROL GA GPSa LVL VOR LOCa BC LOC VORa".split())
VERTICAL = frozenset("NONE PIT FLCIAS ALTS ALT VS TO GA GP VPTH LVL GS ALTV".split())
FIELDS = "pitch_cmd pitch roll_cmd bank fpm gps_vvi kias rpm map_inhg gph pct".split()


def pair(row):
    return row["roll_mode"], row["pitch_mode"]


def label(modes):
    x, y = modes
    return x+"/"+y if x in LATERAL and y in VERTICAL else "unclassified"


def level(row):
    return row["afcs"] == 1 and pair(row) == ("LVL", "LVL")


def finite(values):
    return [v for v in values if math.isfinite(v)]


def switches(rows):
    """Four seconds coupled in LVL/LVL, then five in one other mode pair."""
    consecutive = 0
    for i, row in enumerate(rows):
        if level(row):
            consecutive += 1
            continue
        prior, consecutive = consecutive, 0
        if prior < 4 or i+5 > len(rows) or not 60 <= row["kias"] <= 180:
            continue
        modes = pair(row)
        end = i
        while end < len(rows) and rows[end]["afcs"] == 1 and pair(rows[end]) == modes:
            end += 1
        if end-i < 5:
            continue
        metrics = dict(observed_s=end-i)
        for key in ("roll_cmd", "fpm"):
            values = finite(s[key] for s in rows[i:end])
            if values:
                metrics[key] = median(values)
        yield label(modes), metrics


def approaches(rows):
    """Six seconds before GA and eleven GA/GA samples with a known onset."""
    for i in range(6, len(rows)-10):
        if pair(rows[i]) != ("GA", "GA") or pair(rows[i-1]) == ("GA", "GA"):
            continue
        window = rows[i-6:i+11]
        before, active = window[:6], window[6:]
        if (not 62 <= active[0]["kias"] < 145
                or not all(pair(s) == ("GA", "GA") for s in active)
                or not all(math.isfinite(s["kias"]) and abs(s["bank"]) < 80 for s in window)
                or not all(abs(s["bank"]) < 16 for s in window[4:10])
                or not all(math.isfinite(s["fpm"]) for s in before)
                or median(s["fpm"] for s in before) >= -200):
            continue
        yield window


def measure(window):
    active = window[6:]
    out = dict(
        positive_by_10=int(any(r["fpm"] > 0 for r in active)),
        seven_at_zero=int(active[0]["pitch_cmd"] == 7),
        seven_after_one=int(all(r["pitch_cmd"] == 7 for r in active[1:])),
        prior_coupled=int(window[5]["afcs"] == 1),
        remains_coupled=int(all(r["afcs"] == 1 for r in active)),
    )
    for field in ("fpm", "gps_vvi"):
        if all(math.isfinite(s[field]) for s in active):
            for dt, s in enumerate(active):
                if s[field] > 0:
                    out[field+"_positive_s"] = dt
                    break
    if all(math.isfinite(r["pa_ft"]) for r in active):
        out["pa_drop_ft"] = active[0]["pa_ft"]-min(s["pa_ft"] for s in active)
    for dt, row in enumerate(window, -6):
        for key in FIELDS:
            if math.isfinite(row[key]):
                out[f"t{dt:+d}_{key}"] = row[key]
    return out


def departures(rows):
    """First mode change after at least ten seconds of TO on both axes.

    Pressure height from the last low-speed samples is a rough proxy for
    climb, never a terrain height or evidence that a key was pressed.
    """
    run = 0
    for i, r in enumerate(rows):
        modes = pair(r)
        if modes == ("TO", "TO"):
            run += 1
            continue
        length, run = run, 0
        if length < 10 or i < 15 or i+6 > len(rows):
            continue
        if not (r["kias"] > 60 and r["fpm"] > 180 and r["rpm"] > 2160 and math.isfinite(r["pa_ft"])):
            continue
        ground = next((k for k in range(i-1, max(0, i-120)-1, -1)
                       if 0 <= rows[k]["gs_kt"] < 40 and math.isfinite(rows[k]["pa_ft"])), None)
        if ground is None or i-ground < 8:
            continue
        base = [x["pa_ft"] for x in rows[max(0, ground-3):ground+1]]
        if not all(map(math.isfinite, base)):
            continue
        gain = r["pa_ft"]-median(base)
        data = dict(gain_ft=gain, kias=r["kias"], off_both=int(rows[i-1]["afcs"] == r["afcs"] == 0),
                    within_50=int(350. <= gain <= 450.),
                    five_seconds=int(all(pair(x) == modes for x in rows[i:i+5])))
        prior = rows[i-1]["pitch_cmd"]
        if math.isfinite(prior):
            data["prior_pitch_cmd"] = prior
        yield label(modes), data


def departure_summary(events):
    result = summary(events)
    for key in ("off_both", "within_50", "five_seconds"):
        result[key] = sum(fields[key] for _, _, fields in events)
        del result["measurements"][key]
    return result


def summary(events):
    values = defaultdict(list)
    for _, _, fields in events:
        for k, v in fields.items():
            values[k].append(v)
    return dict(events=len(events), files=len({i for _, i, _ in events}),
                devices=len({d for d, _, _ in events}),
                measurements={k: g.describe(v) for k, v in sorted(values.items())})


def assess(files):
    counts, prior, status = Counter(), Counter(), Counter()
    modes, exits = defaultdict(list), defaultdict(list)
    coupled = []
    devices = set()
    for i, (device, rows) in enumerate(files):
        devices.add(device)
        counts["files"] += 1
        counts["seconds"] += len(rows)
        for run in g.continuous(rows):
            for name, data in departures(run):
                exits[name].append((device, i, data))
            for name, data in switches(run):
                modes[name].append((device, i, data))
                counts["switches"] += 1
                if name.startswith("LVL/") or name.endswith("/LVL"):
                    counts["retained"] += 1
            for window in approaches(run):
                r = window[6]
                afcs = r["afcs"]
                counts["go_arounds"] += 1
                status[{0: "off", 1: "on"}.get(afcs, "unclassified")] += 1
                if afcs != 1:
                    continue
                prior[label(pair(window[5]))] += 1
                fields = measure(window)
                coupled.append((device, i, fields))
                for key in ("positive_by_10", "seven_at_zero", "seven_after_one",
                            "prior_coupled", "remains_coupled"):
                    counts[key] += fields[key]
    if not counts["seconds"]:
        raise ValueError("No valid recorder seconds")
    counts["devices"] = len(devices)
    return dict(counts=dict(counts), switches=summary([x for v in modes.values() for x in v]),
                departures={k: departure_summary(v) for k, v in sorted(exits.items())},
                level={k: summary(v) for k, v in sorted(modes.items())},
                ga_status=dict(status), ga_preceding=dict(prior), ga=summary(coupled))


def analyze(roots):
    counts = Counter()
    recordings = g.recordings(roots, counts, defaultdict(Counter), defaultdict(Counter), extra=EXTRA)
    report = assess(recordings)
    report["input"] = dict(counts)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recordings", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new report path")
    report = analyze(args.recordings)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(report, f, allow_nan=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps(report["counts"], sort_keys=True))


if __name__ == "__main__":
    main()
