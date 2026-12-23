"""Estimate the effect of missing pre-liftoff damper history on fixed motion.

The wheel observer gives high-rate samples only just before and after
departure. Estimate the prior state with the slower takeoff trace. No
computed support or inferred departure can replace the independent counters.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median

import rebound_replay as replay


MODELS = {"U": {}, "travel": dict(double_travel=True),
          "travel_rate": dict(double_travel=True, fast_memory=True)}


def clocks(trace, frames):
    """Align by the four main wheel readings at the precision of the observer."""
    first = next((i for i, r in enumerate(trace) if r["wheels_off"] > trace[0]["wheels_off"]), None)
    if first is None or first < 6:
        raise ValueError("Missing first departure")
    matches = []
    for row in trace[first-6:first+6]:
        for index, f in enumerate(frames[:28]):
            if all(abs(row["tire_deflection_"+side]-f["def_m"][wheel]) <= .51e-6
                   and abs(row["deflection_rate_mps_"+side]-f["rate_mps"][wheel]) <= 5.1e-6
                   for wheel, side in ((1, "left"), (2, "right"))):
                matches.append((row["time"], index, row["time"]-f["t"]))
    if len(matches) < 3 or any(a >= b or i >= j for (a, i, _), (b, j, _) in zip(matches, matches[1:])):
        raise ValueError("Too few or ambiguous matching frames")
    times = [t for _, _, t in matches]
    if not all(map(math.isfinite, times)) or max(times)-min(times) > .05:
        raise ValueError("Inconsistent wheel and takeoff clocks")
    return dict(count=len(times), early=min(times), middle=median(times), late=max(times),
                first_match=matches[0][0])


def history(trace, start, dt):
    """Stop before the first observer sample. Keep uncertainty in the time offset."""
    points = [r for r in trace if start-2.2 < r["time"] <= start-dt/2]
    if (not math.isfinite(start) or not dt > 0 or len(points) < 20 or start-points[0]["time"] < 1.8
            or not 0 < start-points[-1]["time"] <= .18):
        raise ValueError("Incomplete preceding motion")
    result = []
    for i, r in enumerate(points):
        # The first update starts at rest in the model. There is no
        # preceding state to decay on that step.
        step = r["time"]-points[i-1]["time"] if i else points[1]["time"]-r["time"]
        x = [r["tire_deflection_"+side] for side in ("left", "right")]
        speed = [r["deflection_rate_mps_"+side] for side in ("left", "right")]
        if (not 0 < step <= .18 or min(x) < 0 or r["sim_rate"] != 1 or r["ground_rate"] != 1
                or r["paused"] or not all(map(math.isfinite, [*x, *speed, r["vertical_mps"]]))):
            raise ValueError("Invalid strut motion or simulator clock")
        result.append(dict(dt=step, vy_mps=r["vertical_mps"], def_m=[0., *x], rate_mps=[0., *speed]))
    return result


def estimate(frames, before, values, options):
    legs = [list(replay.leg(before+frames, wheel, values, True, 0., rate_history=True, applied=True,
                            **options))[len(before):] for wheel in (1, 2)]
    loads = [a[0]+b[0] for a, b in zip(*legs, strict=True)]
    errors = [abs(r["load_N"][side+1]-legs[side][i][0])
              for i, r in enumerate(frames) for side in (0, 1)]
    out = dict(bracketed=bool(loads[0]) and not loads[-1], max_error_n=max(errors),
               mean_error_n=sum(errors)/len(errors))
    if out["bracketed"]:
        out["first_zero_s"] = frames[loads.index(0.)]["t"]
        out["returns"] = sum(a == 0. and b > 0. for a, b in zip(loads, loads[1:]))
    return out


def examine(card, event, values):
    frames = event["frames"]
    if any(r["ground"][0] for r in frames):
        raise ValueError("Nosewheel in first departure window")
    clock = clocks(card["trace"], frames)
    # Even at the latest plausible clock offset, don't apply a frame twice.
    prior = [r for r in card["trace"] if r["time"] < clock["first_match"]]
    starts = {"empty": []}
    for key in ("early", "middle", "late"):
        starts[key] = history(prior, clock[key]+frames[0]["t"], frames[0]["dt"])
    calculations = {law: {key: estimate(frames, points, values, options)
                           for key, points in starts.items()} for law, options in MODELS.items()}
    return dict(alignment=clock, observed_window_returns=len(event["returns"]),
                models=calculations, initial_samples={k: len(v) for k, v in starts.items()})


def review(sessions, aircraft):
    values = replay.curve(aircraft.read_text(encoding="utf-8"))
    expected = (.18, .26, 563.7313, 1115.26, 771.)
    if any(not math.isclose(a, b, rel_tol=1e-6) for a, b in zip(values, expected, strict=True)):
        raise ValueError("The U relaxation time requires the reference main gear curve")
    rows, seen = [], set()
    for session in sessions:
        for path, init, events in replay.assignments(session):
            if path.stem != "takeoff":
                continue
            data = path.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            if sha in seen:
                raise ValueError("Duplicate takeoff")
            seen.add(sha)
            card = json.loads(data)
            count = replay.verify_departure(card, init, events)
            rows.append(dict(flight=session.name+"/"+path.parent.name, sha256=sha,
                             aircraft=card["acf"], full_returns=count,
                             **examine(card, events[0], values)))
    if not rows:
        raise ValueError("Missing takeoffs")
    return dict(diagnostic_only=True, curve=values, trials=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", type=Path, nargs="+")
    parser.add_argument("--acf", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = review(args.sessions, args.acf)
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(report, file, allow_nan=False, indent=2)
    print(len(report["trials"]), "first-departure windows")
