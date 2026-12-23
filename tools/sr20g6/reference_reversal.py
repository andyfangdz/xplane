"""Compare recorded descents followed by a climb with warm_reversal trials.

Identify a transition at recorder cadence. Do not infer pilot intent,
lever position, flap travel, or a go-around from this selection.
"""
import argparse
from bisect import bisect_left
from collections import defaultdict
import json
import math
from pathlib import Path
from statistics import median

import reference_garmin as g
import warm_reversal as wr

OFFSETS = 25


def pressure(rows, early, late):
    """Whole recorder intervals between first 10% and 90% pressure crossings."""
    if not (all(math.isfinite(r.get("map_inhg", math.nan)) for r in rows) and late-early >= 8):
        return {}
    lo, hi = [next((i for i, r in enumerate(rows) if r["map_inhg"] >= early+f*(late-early)), None)
              for f in (.1, .9)]
    if lo is None or lo == 0 or hi is None:
        return {}
    return dict(rise_s=hi-lo, rpm_minus_high_s=6-hi)


def changes(rows):
    """Process one uninterrupted 1 Hz series. Keep the original window limits."""
    for i in range(6, len(rows)-12):
        if not rows[i-1]["rpm"] < 2600 <= rows[i]["rpm"]:
            continue
        pre, post = rows[i-6:i-1], rows[i:i+13]
        span = rows[i-6:i+13]
        if (not all(1000 < x["rpm"] < 2600 and 68 <= x["kias"] <= 95 for x in pre)
                or not all(2550 < x["rpm"] < 2900 for x in post)
                or not all(62 < x["kias"] < 120 and abs(x["bank"]) < 18 for x in span)
                or not all(math.isfinite(x[k]) for x in span for k in ("fpm", "pitch", "pa_ft"))
                or not -900 <= median(x["fpm"] for x in pre) <= -160
                or median(x["fpm"] for x in post[8:13]) < 250):
            continue
        alt = rows[i]["pa_ft"]
        if not -500 < alt < 6500:
            continue
        climb = next((n for n in range(11) if min(r["fpm"] for r in post[n:n+3]) > 0), None)
        if climb is None:
            continue
        data = dict(pa=alt, low_kt=min(r["kias"] for r in span), climb_s=climb,
                    rpm_peak=max(r["rpm"] for r in post), pitch_peak=max(r["pitch"] for r in post),
                    loss=rows[i-3]["pa_ft"]-min(r["pa_ft"] for r in span[3:]))
        for name, group in (("earlier", pre), ("later", post[8:13])):
            for key in ("kias", "rpm", "fpm", "pitch", "map_inhg", "gph", "oat_c"):
                if all(math.isfinite(r.get(key, math.nan)) for r in group):
                    data[f"{name}_{key}"] = median(r[key] for r in group)
        if "earlier_map_inhg" in data and "later_map_inhg" in data:
            data.update(pressure(span, data["earlier_map_inhg"], data["later_map_inhg"]))
        yield ("low" if alt < 1500 else "mid" if alt < 4500 else "upper"), data


def cadence(entry, climb):
    """Test the 2,730 RPM screen at the simulator rate and 25 recorder phases.

    Score the same 30 s of power application regardless of whether a climb
    meets the separate event filter. Use the first sample on or after each
    requested tick. Retain delays because the simulator samples are discrete.
    """
    rows = [entry, *climb]
    times = [r["time"]-entry["time"] for r in rows]
    if (not climb or not 30 <= times[-1] < 30.22
            or any(not 0 < b-a <= .21 for a, b in zip(times, times[1:]))
            or not all(math.isfinite(r["rpm"]) and r["rpm"] > 0 for r in rows)):
        raise ValueError("Incomplete power application")
    peaks, delays = [], []
    for offset in range(OFFSETS):
        speeds = []
        for sec in range(30):
            tick = sec+offset/OFFSETS
            index = bisect_left(times, tick)
            speeds.append(rows[index]["rpm"])
            delays.append(times[index]-tick)
        peaks.append(max(speeds))
    return dict(peak_rpm=max(r["rpm"] for r in rows), peaks_1hz=peaks,
                seen_over_2730=sum(v > 2730 for v in peaks), max_delay_s=max(delays))


def sample(card):
    """Replay the raw profile, then measure time alignment within a single flight."""
    result = wr.score(card)
    final, climb = wr.segments(card)
    rows = final+climb
    times = [r["time"] for r in rows]
    values = defaultdict(list)
    for offset in range(OFFSETS):
        start = final[-1]["time"]-8.+offset/OFFSETS
        selected = [rows[bisect_left(times, start+sec)] for sec in range(32)]
        points = list(changes([dict(r, gph=r["fuel_kg_s"]*600/wr.t.KG) for r in selected]))
        if not points:
            continue
        if len(points) != 1 or points[0][0] != "low":
            raise ValueError("Unexpected multiple transitions or altitude")
        for key, value in points[0][1].items():
            values[key].append(value)
    return dict(case=result["case"], path=result["path"], ramp=result["ramp"],
                cadence=cadence(final[-1], climb),
                eligible=len(values.get("pa", [])), data={k: g.describe(v) for k, v in values.items()})


# Match all three ramp profiles at a given landing configuration.
LIMITS = {"pa": 1200., "earlier_kias": 3., "earlier_fpm": 150., "earlier_oat_c": 6.,
          "earlier_map_inhg": 2., "later_map_inhg": 1.5}


def compare(observation, series):
    if (set(series) != set(wr.RAMPS)
            or any(not abs(obs.get(k, math.nan)-observation.get(k, math.nan)) <= lim
                   for obs in series.values() for k, lim in LIMITS.items())):
        return
    fields = ("earlier_rpm", "later_rpm", "rpm_peak", "climb_s", "loss", "pitch_peak",
              "low_kt", "later_kias", "later_fpm", "later_gph", "rise_s", "rpm_minus_high_s")
    result = dict(pa=observation["pa"])
    for field in fields:
        if field not in observation or any(field not in row for row in series.values()):
            continue
        result[field] = observation[field]
        for ramp, row in series.items():
            delta = row[field]-observation[field]
            result[f"r{ramp}_{field}"] = delta
            result[f"r{ramp}_abs_{field}"] = abs(delta)
    return result


def analyze(roots, cards=()):
    flights = []
    groups = defaultdict(dict)
    if cards:
        if wr.review(cards)["missing"]:
            raise ValueError("Use all twelve flights for the matched comparison")
        for card in cards:
            flight = sample(card)
            flights.append(flight)
            if flight["eligible"] == OFFSETS:
                group = f"w{flight['case'][0]}_p{flight['path']}"
                groups[group][flight["ramp"]] = {k: v["median"] for k, v in flight["data"].items()
                                                 if v["n"] == OFFSETS}

    def windows(rows, stats):
        for continuous in g.continuous(rows):
            for label, data in changes(continuous):
                yield label, data
                if label == "low":
                    for key, series in groups.items():
                        difference = compare(data, series)
                        if difference:
                            yield key, difference

    return dict(g.aggregate(roots, windows), flights=flights, limits=LIMITS)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="+", type=Path)
    p.add_argument("--flight", action="append", default=[], type=Path, help="One warm reversal JSON per option")
    data = p.parse_args()
    cards = [json.loads(f.read_bytes()) for f in data.flight]
    print(json.dumps(analyze(data.folders, cards), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
