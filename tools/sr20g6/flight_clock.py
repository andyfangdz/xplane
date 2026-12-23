"""Check simulator timing against the distance traversed, independently of the pilot.

Use local coordinates only over an airborne maneuver with no repositioning
or scenery origin change. Compare the sampled path length to a trapezoidal
integral of local speed on each clock. This avoids VSI lag in the check.
"""
from itertools import pairwise
import math

import trial


REFS = {"running_s": "sim/time/total_running_time_sec",
        **{"local_"+k: trial.POS+"local_"+k for k in ("x", "y", "z", "vx", "vy", "vz")}}
CLOCKS = ("time", "running_s", "wall_s")


def compare(rows):
    if len(rows) < 100 or rows[-1]["time"] - rows[0]["time"] < 10.:
        raise ValueError("Insufficient timing evidence")
    position = []
    speed = []
    for r in rows:
        if (r["sim_rate"] != 1 or r["ground_rate"] != 1 or r["paused"] or r["path_override"]
                or not all(math.isfinite(r[k]) for k in (*REFS, *CLOCKS, "actual_rate", "period"))
                or r["actual_rate"] <= 0. or r["period"] <= 0.):
            raise ValueError("Unexpected multiplier, repositioning or invalid timing")
        position.append(tuple(r["local_"+axis] for axis in "xyz"))
        speed.append(math.hypot(*(r["local_v"+axis] for axis in "xyz")))
    lengths = [math.dist(a, b) for a, b in pairwise(position)]
    path_m = sum(lengths)
    if min(speed) < 10. or max(lengths) >= 100. or path_m < 100.:
        raise ValueError("Expected continuous airborne motion")
    means = [(x+y)/2 for x, y in pairwise(speed)]
    integral, elapsed = {}, {}
    for k in CLOCKS:
        steps = [b[k]-a[k] for a, b in pairwise(rows)]
        if not all(0 < s < .5 for s in steps):
            raise ValueError("Clock reset or telemetry gap")
        elapsed[k] = sum(steps)
        integral[k] = sum(v*dt for v, dt in zip(means, steps, strict=True))
    errors = {k: (d/path_m-1)*100 for k, d in integral.items()}
    return dict(seconds=elapsed, sim_per_wall=elapsed["time"]/elapsed["wall_s"], distance_m=path_m,
                integrated_m=integral, error_pct=errors,
                clock_difference_s=elapsed["running_s"]-elapsed["time"],
                verified=(abs(elapsed["running_s"]-elapsed["time"]) < .15
                          and all(abs(errors[k]) < 1. for k in CLOCKS[:2])))
