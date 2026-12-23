"""Compare high and low RPM at a single ground stop in private GIFD logs.

The two RPM windows must belong to one continuous stationary interval.
Report anonymous file-level measurements only. An RPM band cannot
identify mixture, magneto selection or the throttle stop.
"""
import argparse
from itertools import pairwise
import json
from pathlib import Path
import math

import reference_garmin as gar


WIDTH = 6
MAX_GAP = 25
CHANNELS = ("rpm", "map_inhg", "gph", "oil_f", "oil_psi", "oat_c", "pa_ft")


def stationary(r, *, ground_verified=False):
    return (-500 <= r["pa_ft"] <= 1500 and 0 <= r["gs_kt"] < 4
            and (ground_verified or r["kias"] < 20) and 158 <= r["oil_f"] <= 245
            and 500 <= r["rpm"] <= 1750 and 3 < r["map_inhg"] < 33)


def level(rows, low, high):
    speed = [r["rpm"] for r in rows]
    return min(speed) >= low and max(speed) <= high and max(speed)-min(speed) <= 40


def metrics(upper, lower):
    """Positive differences mean a fall from the high to the low band."""
    a, b = gar.point(upper), gar.point(lower)
    result = {"elapsed_s": lower[0]["t"]-upper[-1]["t"]}
    for k in CHANNELS:
        if k in a and k in b:
            result["high_"+k] = a[k]
            result["low_"+k] = b[k]
            result["change_"+k] = a[k]-b[k]
    return result


def reductions(rows, *, ground_verified=False):
    """Last steady high, then first steady low. Never pair across a gap."""
    high = None
    start = 0
    for i, r in enumerate(rows):
        if i and (r["new_run"] or r["t"] != rows[i-1]["t"]+1):
            start, high = i, None
        if not stationary(r, ground_verified=ground_verified):
            start, high = i+1, None
            continue
        if i-start+1 < WIDTH:
            continue
        first = i-WIDTH+1
        if 1500 <= r["rpm"] <= 1700 and level(rows[first:i+1], 1500, 1700):
            high = i
        if high is None or first <= high:
            continue
        if first-high > MAX_GAP:
            high = None
            continue
        if 650 <= r["rpm"] <= 800 and level(rows[first:i+1], 650, 800):
            upper = rows[high-WIDTH+1:high+1]
            result = metrics(upper, rows[first:i+1])
            later = rows[i+1:i+11]
            if (len(later) == 10 and all(not s["new_run"] and s["t"] == r["t"]+offset
                                         and stationary(s, ground_verified=ground_verified)
                                         and 650 <= s["rpm"] <= 800
                                         for offset, s in enumerate(later, 1))
                    and level(later[-WIDTH:], 650, 800)):
                late = metrics(upper, later[-WIDTH:])
                for key in ("low_map_inhg", "change_map_inhg", "low_rpm"):
                    result["later_"+key] = late[key]
            yield result
            high = None


def matched(pair):
    """Restrict speed, field pressure, oil and ambient conditions independently of MAP."""
    return (1550 <= pair["high_rpm"] <= 1650 and 680 <= pair["low_rpm"] <= 770
            and all(12 <= pair.get(p+"oat_c", -100) <= 28
                    and 158 <= pair[p+"oil_f"] <= 195
                    and -350 <= pair[p+"pa_ft"] <= 700 for p in ("low_", "high_")))


def windows(rows, counts):
    for data in reductions(rows):
        yield "stopped", data
        if matched(data):
            yield "matched", data


def simulator(card):
    """Check the original hot idle trace, then sample from 25 clock origins."""
    import idle_load as idle

    if (card["status"] != "diagnostic_only" or card["thermal"] != "hot"
            or card["version"] != 138 or card["comparison"] is not None
            or card["request"] != idle.sc.ground.request(card["acf"], oat=20)
            or idle.review(card) != card["summary"]):
        raise ValueError("Expected a restored hot idle load test")
    trace = [r for r in card["trace"] if r["phase"] in ("warmup", "idle")]
    if (not trace or trace[0]["phase"] != "warmup" or trace[-1]["phase"] != "idle"
            or any(not 0 < b["time"]-a["time"] < .8 or
                   (a["phase"] == "idle" and b["phase"] == "warmup")
                   for a, b in pairwise(trace))):
        raise ValueError("Missing stationary samples")
    for row in trace:
        if (not all(math.isfinite(row[k]) for k in ("time", "mixture", "applied", "rpm", "oil_f",
                                                     "eis_oil_psi", "map_inhg", "gph", "oat_c"))
                or row["paused"] or not row["running"] or not row["coupled"] or not row["active"]
                or row["mixture"] < .99 or row["key"] != 3 or row["pump"]
                or row["gear"] != [1, 1, 1] or row["applied"] < .97
                or not 0 <= row["groundspeed"] < .5):
            raise ValueError("Lost stationary conditions")
    # The exercise uses the standard pressure setting at Caldwell.
    pa = card["request"]["data"]["weather"]["definition"]["elevation_in_meters"]/.3048
    values = []
    for phase in range(25):
        origin = trace[-1]["time"]-50-phase/25
        if origin < trace[0]["time"]:
            raise ValueError("Missing warm hold")
        sample, index = [], 0
        for t in range(51):
            while trace[index]["time"] < origin+t:
                index += 1
            r = trace[index]
            sample.append(dict(t=t, new_run=t == 0, gs_kt=r["groundspeed"]*3600/1852,
                               pa_ft=pa, oil_psi=r["eis_oil_psi"],
                               **{k: r[k] for k in ("rpm", "map_inhg", "gph", "oil_f", "oat_c")}))
        found = list(reductions(sample, ground_verified=True))
        if len(found) != 1 or not matched(found[0]):
            raise ValueError("Unmatched simulator transition")
        values.append(found[0])
    if any(set(v) != set(values[0]) for v in values) or "later_low_map_inhg" not in values[0]:
        raise ValueError("Incomplete later simulator window")
    return dict(alignments=len(values), data={k: gar.describe([v[k] for v in values]) for k in values[0]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    parser.add_argument("--hot", type=Path, help="Completed hot idle_load.json")
    args = parser.parse_args()
    control = simulator(json.loads(args.hot.read_bytes())) if args.hot else None
    print(json.dumps(dict(gar.aggregate(args.folders, windows), simulator=control),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
