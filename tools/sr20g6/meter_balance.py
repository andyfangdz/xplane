"""Compare continuous fuel flow with the simulator's stepped fuel mass data."""
from itertools import pairwise
import math


def integrate(rows, field, low, high):
    """Clip the trapezoidal integral to the requested interval."""
    if not rows[0]["time"] <= low < high <= rows[-1]["time"]:
        raise ValueError("Fuel interval outside trace")
    total = 0.
    for a, b in pairwise(rows):
        t0, t1 = a["time"], b["time"]
        start, end = max(low, t0), min(high, t1)
        if end > start:
            slope = (b[field]-a[field])/(t1-t0)
            total += (end-start)*(a[field]+slope*(.5*(start+end)-t0))
    return total


def _edges(rows, max_spacing):
    if (len(rows) < 2 or any(not 0 < b["time"]-a["time"] <= max_spacing for a, b in pairwise(rows))
            or any(not all(math.isfinite(r[k]) and r[k] > 0 for k in ("tank_kg", "gauge_kg_s", "fuel_kg_s"))
                   for r in rows)):
        raise ValueError("Incomplete metering trace")
    edges = []
    for a, b in pairwise(rows):
        if b["tank_kg"] > a["tank_kg"]:
            raise ValueError("Tank mass increased")
        if b["tank_kg"] != a["tank_kg"]:
            # Also test a discrete one-second debit at the observed step.
            # This diagnostic is independent of the continuous integral.
            edges.append((a["time"], b["time"], b["tank_kg"], .5*(a["fuel_kg_s"]+b["fuel_kg_s"])))
    return edges


def compare(rows):
    """Use the original in-flight sampling and update limits."""
    edges = _edges(rows, .21)
    if (len(edges) < 30 or edges[0][1]-rows[0]["time"] > 1.3 or rows[-1]["time"]-edges[-1][1] > 1.3
            or any(not .7 < q[1]-p[1] < 1.3 for p, q in pairwise(edges))):
        raise ValueError("Expected regular one-second tank updates")
    return _summary(rows, edges)


def parked(log):
    """Check the coarser, parked sweep after replaying its original gates.

    Use the first and last observation of the complete sweep, including
    acquisitions. Keep the original unaligned two-percent score separate.
    """
    import static_power as sp

    if not log.get("watch_tanks"):
        raise ValueError("Missing parked fuel data")
    points = sp.review(log)
    trace = log["trace"]
    start = next(i for i, r in enumerate(trace) if r["phase"] == "step_1000")
    end = max(i for i, r in enumerate(trace) if r["phase"] == f'step_{points[-1]["target"]}')
    if any(r["right_kg"] != trace[start]["right_kg"] for r in trace[start:end+1]):
        raise ValueError("Unselected tank changed")
    scale = 6*sp.t.KG/3600
    rows = [dict(time=r["time"], tank_kg=r["left_kg"], fuel_kg_s=r["delivered_gph"]*scale,
                 gauge_kg_s=r["gph"]*scale) for r in trace[start:end+1]]
    edges = _edges(rows, .6)
    # Some samples are >0.4 s apart. Require consecutive update brackets
    # to admit a spacing near one second, then check the entire interval.
    if (len(edges) < 30 or edges[0][0]-rows[0]["time"] > 1.05 or rows[-1]["time"]-edges[-1][1] > 1.05
            or any(q[0]-p[1] > 1.05 or q[1]-p[0] < .95 for p, q in pairwise(edges))):
        raise ValueError("Irregular parked tank updates")
    result = _summary(rows, edges)
    if not .95 <= result["mean_step_s"] <= 1.05:
        raise ValueError("Unexpected mean parked update interval")
    return result


def _summary(rows, edges):
    """Bound both endpoints by the samples bracketing each tank update.

    The tank mass immediately after the first step is the reference.
    This excludes the first decrement, whose integration began before
    the observed step. Retain the unaligned result in the flight card.
    """
    a, b = edges[0], edges[-1]
    t0, t1 = (a[0]+a[1])/2, (b[0]+b[1])/2
    used = a[2]-b[2]
    ff = "fuel_kg_s"
    measured = integrate(rows, ff, t0, t1)
    gauge = integrate(rows, "gauge_kg_s", t0, t1)
    short = integrate(rows, ff, a[1], b[0])
    long = integrate(rows, ff, a[0], b[1])
    steps = sum(r[3] for r in edges[1:])
    return dict(updates=len(edges), duration_s=t1-t0, mean_step_s=(t1-t0)/(len(edges)-1),
                delivered_kg=measured, gauge_kg=gauge, tank_kg=used, tank_error_pct=100*(used/measured-1),
                gauge_error_pct=100*(gauge/measured-1), earliest_s=a[0], latest_s=b[1],
                error_bounds_pct=[100*(used/long-1), 100*(used/short-1)],
                one_second_debits_kg=steps, debit_error_pct=100*(used/steps-1))
