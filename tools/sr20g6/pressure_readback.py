"""Read manifold and ambient pressure from a 1.38 cold idle comparison.

Values describe separate API samples. Differences at steady state can help
locate an indication discrepancy. They are not a pressure calibration.
"""
import argparse
from itertools import pairwise
import json
import math
from pathlib import Path
from statistics import median

import idle_load as idle
from reference_pressure import pressure


PERIODS = {"cold": 3, "both_right": 2, "recovery": 2, "idle": 5,
           "load_0": 5, "load_1": 5, "load_2": 5}
MEASURES = ("rpm", "oil_f", "ambient_pa", "pressure_alt_ft", "map_inhg", "field_map_inhg", "gauge_map_inhg")


def measure(trace, phase):
    period = PERIODS[phase]
    if not trace:
        raise ValueError("Missing pressure observations")
    rows = [r for r in trace if trace[-1]["time"]-r["time"] <= period]
    if (len(rows) < 2*period or rows[-1]["time"]-rows[0]["time"] < period-.6
            or any(not 0 < b["time"]-a["time"] < .8 for a, b in pairwise(trace))):
        raise ValueError("Discontinuous pressure window")
    data = []
    for r in rows:
        if (not all(math.isfinite(r[k]) for k in MEASURES)
                or not 0 < r["map_inhg"] < 40 or not 90000 < r["ambient_pa"] < 108000
                or not -500 < r["pressure_alt_ft"] < 1500
                or r["phase"] != phase or r["paused"] or r["path_override"] or not r["active"]
                or r["gear"] != [1, 1, 1] or not 0 <= r["groundspeed"] < .25):
            raise ValueError("Invalid pressure sample")
        if phase == "cold":
            if r["running"] or abs(r["rpm"]) > 1 or r["starter"] or r["key"]:
                raise ValueError("Running during the cold measurement")
        elif (not r["running"] or r["key"] != 3 or r["mixture"] < .99 or not r["coupled"]
              or not (2000 <= r["rpm"] <= 2350 if phase in ("both_right", "recovery") else 650 <= r["rpm"] <= 800)):
            raise ValueError("Lost the selected power condition")
        ambient = r["ambient_pa"]*29.92126/101325
        data.append(dict(rpm=r["rpm"], oil_f=r["oil_f"], ambient=ambient, pa_ft=r["pressure_alt_ft"],
                         pa_error=pressure(r["pressure_alt_ft"])-ambient, engine=r["map_inhg"],
                         residual=r["map_inhg"]-ambient, gauge=r["gauge_map_inhg"], field=r["field_map_inhg"],
                         gauge_error=r["gauge_map_inhg"]-r["map_inhg"],
                         field_error=r["field_map_inhg"]-r["map_inhg"]))
    return dict(samples=len(rows), **{k: median(d[k] for d in data) for k in data[0]})


def review(log):
    request = idle.sc.ground.request(log["acf"], oat=20)
    request["data"]["engine_status"]["all_engines"]["running"] = False
    if (log["request"] != request or log["status"] != "diagnostic_only"
            or log["version"] != 138 or log["thermal"] != "cold" or log["comparison"] is not None
            or idle.review(log) != log["summary"]
            or any(log["sample_refs"].get(k) != v for k, v in idle.PRESSURE.items())
            or log["sample_refs"].get("map_inhg") != idle.t.REFS["map_inhg"]):
        raise ValueError("Expected an intact cold idle_load --pressure trace")
    result = {}
    last = -math.inf
    for phase in PERIODS:
        trace = [r for r in log["trace"] if r["phase"] == phase]
        if not trace or trace[0]["time"] <= last:
            raise ValueError("Missing or unordered pressure phases")
        last = trace[-1]["time"]
        result[phase] = measure(trace, phase)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("idle_load", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(json.loads(args.idle_load.read_bytes())), indent=2, allow_nan=False))
