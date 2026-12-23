"""Cooling after a stationary cutoff, including long parks with the logger off.

Never splice time series. A later record on the same device can provide a
plausible endpoint. Its gap can hide a start, movement or other activity, so
keep those results separate. Output has no locations, times of day, individual
recordings or aircraft identifiers.
"""
import argparse
import bisect
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

import reference_garmin as reader
import reference_start_thermal as th

COLUMNS = (*th.KEYS, "gs_kt", "kias", "fpm")
POINTS = (60, 90, 120, 135, 180, 210, 270, 300, 360, 420, 460, 480, 500)
# After reduction to bank means, retain RPM, oil, outside temperature,
# pressure altitude, exhaust and head temperatures.
FIELDS = [0, 3, 4, 5, 6, 7]


def estimate(t, gas, head, oat_c):
    """Use the measured head at that second to isolate the EGT model."""
    t = np.asarray(t, dtype=float)
    retained = .16*np.exp(-t/2.7)+.30*np.exp(-t/30.)+.54*np.exp(-t/200.)
    old = head+(gas-head)*retained
    u = (t/680.)**3
    reduction = .44*u/(1.+u)*np.maximum(0., head-(32.+1.8*oat_c))
    return np.column_stack([old, old-reduction])


def cutoff(a, i):
    """Last running indication and continuous stationary samples until motion or another crank."""
    if (i < 10 or i+3 > len(a) or a.rpm[i+2] > 200.
            or not ((a.rpm[i-10:i] >= 500.) & (a.rpm[i-10:i] < 1700.)).all()):
        return
    p = a[i-10:i+3]
    if not ((p.gs_kt < 4.) & (p.kias < 36.) & (abs(p.fpm) < 290.)).all():
        return
    z = np.column_stack([p[n] for n in th.KEYS])
    if (not np.isfinite(z[:, 3:]).all() or z[:, 6:].min() <= 0. or z[:, 6:10].max() >= 1690.
            or z[:, 10:].max() >= 480. or z[9, 3] <= 90. or z[9, 10:].mean() <= 160.
            or z[9, 6:10].mean() <= 600.):
        return
    initial = th.curves(z)[9, FIELDS]
    end = min(len(a), i+7201)
    part = a[i:end]
    stopped = np.column_stack([part[n] for n in th.KEYS])
    limit = np.where(np.arange(len(part)) < 3, 500., 150.)
    ok = ((part.rpm >= 0.) & (part.rpm < limit) & (part.gs_kt < 4.) & (part.kias < 36.)
          & (abs(part.fpm) < 290.) & np.isfinite(stopped[:, 3:]).all(1)
          & (stopped[:, 6:] > 0.).all(1) & (stopped[:, 6:10] < 1690.).all(1)
          & (stopped[:, 10:] < 480.).all(1))
    if not ok.all():
        stopped = stopped[:np.flatnonzero(~ok)[0]]
    return initial, th.curves(stopped)[:, FIELDS]


def endpoints(starts, activity):
    """Connect only adjacent observed events, including failed cranks as barriers."""
    stamps = {d: sorted(v) for d, v in activity.items()}
    pairs = []
    for d, t, run, before in starts:
        index = bisect.bisect_left(stamps[d], t-2)
        if not index:
            continue
        stamp = stamps[d][index-1]
        candidate = activity[d][stamp]
        elapsed = t-3-stamp
        if candidate is None or not 0 <= elapsed <= 7200:
            continue
        origin, initial, length = candidate
        contiguous = origin == run
        if ((contiguous and elapsed >= length)
                or not abs(initial[2]-before[2]) < 15. or not abs(initial[3]-before[3]) < 400.):
            continue
        pairs.append([d, int(contiguous), elapsed+1, initial[4], initial[2], before[4], before[5]])
    return np.asarray(pairs, dtype=float).reshape(-1, 7)


def previous_flow(a, i):
    """Twenty stationary readings, ending before the three-second crank window."""
    if i < 23 or not a.oil_f[i-3] >= 110.:
        return
    p = a[i-23:i-3]
    if (not ((p.rpm >= 0.) & (p.rpm < 50.) & (p.gs_kt < 4.) & (p.kias < 36.)
             & (abs(p.fpm) < 290.) & (p.gph >= 0.) & (p.gph < 30.)
             & np.isfinite(p.oil_f)).all()):
        return
    return float(p.gph.max())


def flow_history(values):
    """Keep the first eligible event in a file. Flow cannot identify mixture position."""
    def group(samples):
        return dict(files=len(samples), groups=dict(Counter(d for d, _ in samples)))

    return dict(all=group(values), zero=group([x for x in values if x[1] == 0.]),
                over_one_gph=group([x for x in values if x[1] > 1.]))


def collect(roots):
    activity = defaultdict(dict)
    starts, stops, flows = [], [], {}
    files = 0
    for files, (d, rows) in enumerate(reader.recordings(
            roots, Counter(), defaultdict(Counter), defaultdict(Counter)), 1):
        for k, part in enumerate(reader.continuous(rows)):
            if not part:
                continue
            run = (files, k)
            t0 = part[0]["t"]
            rpm = np.array([r["rpm"] for r in part])
            cuts = np.flatnonzero((rpm[1:] < 500.) & (rpm[:-1] >= 500.))+1
            fires = np.flatnonzero((rpm[1:] >= 500.) & (rpm[:-1] < 500.))+1
            spins = np.flatnonzero((rpm[1:] >= 150.) & (rpm[:-1] < 150.))+1
            # An observed but unqualified event still blocks a pairing.
            for i in (*cuts, *fires, *spins):
                activity[d][t0+int(i)] = None
            if rpm[0] >= 150.:
                activity[d][t0] = None
            if rpm[-1] >= 500.:
                activity[d][t0+len(part)-1] = None
            if len(part) < 13 or not (len(cuts) or len(fires)):
                continue
            a = np.rec.fromarrays([[r[n] for r in part] for n in COLUMNS], names=COLUMNS)
            for i in cuts:
                stop = cutoff(a, i)
                if stop is not None:
                    initial, trace = stop
                    activity[d][t0+int(i)] = (run, initial, len(trace))
                    stops.append((files, d, initial, trace))
            for i in fires:
                if i >= 3 and i+16 <= len(a):
                    for event in th.short_restarts(a[i-3:i+16]):
                        starts.append((d, t0+int(i), run, th.curves(event)[0, FIELDS]))
                        peak = previous_flow(a, i)
                        if peak is not None:
                            flows.setdefault(files, (d, peak))
    return files, stops, starts, endpoints(starts, activity), list(flows.values())


def score(z):
    if not len(z):
        return dict(count=0)
    d, _, elapsed, gas, oat, observed, head = z.T
    delta = estimate(elapsed, gas, head, oat)-observed[:, None]
    return dict(count=len(z), groups=dict(Counter(int(x) for x in d)),
                below_head=int((observed < head).sum()), mean_f=delta.mean(0).round(2).tolist(),
                mae_f=abs(delta).mean(0).round(2).tolist(), max_f=abs(delta).max(0).round(2).tolist())


def summarize(files, stops, starts, pairs, flows=()):
    banks = np.asarray([row[3][4:6] for row in starts]).reshape(-1, 2)
    position = {}
    for seconds in POINTS:
        selected = {}
        for f, d, initial, trace in stops:
            if len(trace) >= seconds:
                gas, head = trace[seconds-1, 4:]
                selected.setdefault(f, [d, 1, seconds, initial[4], initial[2], gas, head])
        position[seconds] = score(np.array(list(selected.values())))
    gap = pairs[:, 1] == 0.
    return dict(files=files, stops=len(stops), starts=len(starts), below_head=int((banks[:, 0] < banks[:, 1]).sum()),
                methods=["head", "head_and_air"], continuous=position, preceding_flow=flow_history(flows),
                direct=score(pairs[~gap]), gaps=score(pairs[gap]),
                long_gaps=score(pairs[gap & (pairs[:, 2] >= 500.)]))


def parked(log, *, postflight=False):
    """Apply the same uninterrupted park requirement after heating or a complete flight."""
    if postflight:
        if not all(log.get("checks", {}).get(k) for k in ("landing", "soak", "restart")):
            raise ValueError("Incomplete post-flight restart")
        duration = log["soak_s"]
    else:
        if not log["warm_restart"] or not log["heated_restart"]:
            raise ValueError("Expected a heated restart with a stopped interval")
        duration = log["soak_seconds"]
    rows = [log["soak_start"]]+[p for p in log["trace"] if p["phase"] == "soak"]
    times = np.array([p["time"]-rows[0]["time"] for p in rows])
    if (len(times) < 2 or not 0. < duration <= times[-1]
            or rows[-1]["time"] != log["warm_stopped"]["time"]
            or not ((np.diff(times) > 0.) & (np.diff(times) < 1.)).all()
            or any(p["running"] or not abs(p["field_rpm"]) < 1. or not p["active"] or not p["state_ok"]
                   or p["paused"] or p["replay"] or p["rate"] != 1 or p["speed"] != 1
                   or not p["parked"] or any(p["battery"]+p["generators"]) or p["key"]
                   or p["starter"] or p["pump"] or not 0. <= p["mixture"] < .01 or not 0. <= p["throttle"] < .01
                   for p in rows)):
        raise ValueError("Incomplete or interrupted soak")
    z = np.array([[p[k] for k in th.CYLINDERS] for p in rows])
    if not np.isfinite(z).all():
        raise ValueError("Invalid temperatures during soak")
    bank = z.reshape(len(z), 2, 4).mean(2)
    return dict(duration=round(float(times[-1]), 2), max_gap_s=round(float(np.diff(times).max()), 3),
                begin_f=bank[0].round(2).tolist(), end_f=bank[-1].round(2).tolist(),
                max_rise_f=round(float(np.diff(z[:, :4], axis=0).max()), 3),
                oil_f=round(rows[-1]["oil_f"], 2))


def warm_transfer(log):
    """Check the source and use of the unprimed charge. No port writes in the observer."""
    rows = [log["soak_start"]]+[p for p in log["trace"] if p["phase"] == "soak"]
    before = log["warm_ready"]
    turning = [p for p in log["trace"] if p["phase"] == "crank" and p["time"] > before["time"]]
    released = [p for p in log["trace"] if p["phase"] == "pressure" and p["time"] > before["time"]]
    film = np.array([p["warm_film"] for p in [*rows, before]])
    if (not ((film > 0.) & (film <= .25)).all() or (np.diff(film) > 0.).any()
            or before["starter"] or before["running"]
            or not rows[-1]["time"] <= before["time"] or not turning or not released
            or any(not 0. <= p["intake_fuel"] < .001 or p["warm_charge"] != 0.
                   for p in [*rows, before])
            or not any(p["starter"] for p in turning) or not turning[-1]["running"]
            or any(not (0. <= p["prime_s"] < .05 and 0. <= p["mixture"] < .01) or p["wet_reserve"]
                   for p in [*rows, before, *turning])):
        raise ValueError("Unproven warm charge or unintended prime")
    # A batch poll can overlap the starter edge. Check a settled
    # transfer through first firing and a separate pressure reading.
    charged = [p for p in turning if p["warm_charge"] > 0.]
    free = released[-1]
    port = np.asarray([p["intake_fuel"] for p in charged])
    if (len(charged) < 2 or not ((port >= 0.) & (port <= film[-1]+.005)).all()
            or port.max() <= 0. or (np.diff(port[1:]) > .002).any()
            or not 0. < charged[-1]["warm_charge"] <= film[-1]
            or film[-1]-charged[-1]["warm_charge"] > .004
            or any(p["warm_film"] != 0. or p["warm_charge"] != charged[-1]["warm_charge"]
                   for p in charged[1:])
            or free["starter"] or not free["running"] or not free["start_caught"]
            or not free["oil_psi"] >= 25. or not free["rpm"] > 500.):
        raise ValueError("Warm transfer or sustained firing not confirmed")
    return dict(initial=round(float(film[0]), 5), ready=round(float(film[-1]), 5),
                delivered=round(charged[-1]["warm_charge"], 5),
                port=round(float(port.max()), 5))


def run(roots, sims, cycles=()):
    trials = {}
    for path in sims:
        log = json.loads(path.read_bytes())
        th.simulation_series(log)
        trials[th.digest(path)] = dict(**parked(log), charge=warm_transfer(log))
    if cycles:
        import reference_cycle
        for folder in cycles:
            reference_cycle.review(folder)
            path = next(folder.glob("*/cycle.json"))
            log = json.loads(path.read_bytes())
            trials[th.digest(path)] = dict(**parked(log, postflight=True), postflight=True,
                                           charge=warm_transfer(log))
    return dict(**summarize(*collect(roots)), trials=trials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recordings", action="append", type=Path, required=True)
    parser.add_argument("--sim", action="append", type=Path, default=[])
    parser.add_argument("--cycle", action="append", type=Path, default=[],
                        help="Closed flight session with a matching condition readback")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Use a new output file")
    result = run(args.recordings, args.sim, args.cycle)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
