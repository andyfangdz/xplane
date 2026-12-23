"""Low-power head and oil heating measured before the run-up.

Called by reference_runup on the same continuous raw recordings.
Keep the duration and limits fixed across alternate flights.
"""
from collections import Counter

import numpy as np

import reference_start_thermal as thermal


TICKS = np.arange(331)
POINTS = [0, 30, 60, 120, 180, 240, 300, 330]
NAMES = (*thermal.KEYS, "gs_kt", "kias", "fpm")


def events(section):
    """Six stopped/cranking seconds followed by 330 seconds since first fire."""
    if len(section) < len(TICKS)+6:
        return
    rpm = np.array([r["rpm"] for r in section])
    for i in np.flatnonzero((rpm[1:] > 500.) & (rpm[:-1] <= 500.))+1:
        end = i+len(TICKS)
        if i < 6 or end > len(section) or not (abs(rpm[i-6:i-2]) < 150.).all():
            continue
        w = np.asarray([[r[k] for k in NAMES] for r in section[i:end]], dtype=float)
        if (np.isfinite(w).all() and (w[:, 0] > 470.).all() and (w[10:, 0] < 1750.).all()
                and (w[:, 14] >= 0.).all() and (w[:, 14] < 13.).all()
                and (w[:, 15] < 36.).all() and (abs(w[:, 16]) < 275.).all()
                and (w[:, 6:14] > 0.).all() and (w[:, 6:10] < 1690.).all()
                and (w[:, 10:14] < 480.).all() and -500. <= w[0, 5] < 1800.):
            yield thermal.curves(w)


def sample(log):
    """Include actual taxi movement and stops, retaining the original simulator clock."""
    streams = (log["trace"], log["motion"])
    if any(b["time"] < a["time"] for rows in streams for a, b in zip(rows, rows[1:])):
        raise ValueError("Reversed simulator clock")
    start = next(r["time"] for r in log["trace"] if r["phase"] in ("crank", "pressure") and r["rpm"] > 500.)
    rows = sorted((r for rows in streams for r in rows if 0 <= r["time"]-start < 332.),
                  key=lambda r: r["time"])
    t = np.array([r["time"]-start for r in rows])
    if (len(t) < 2 or not ((np.diff(t) > 0.) & (np.diff(t) < 1.8)).all()
            or any(r["paused"] or r["replay"] or not r["running"] or r["speed"] != 1 or r["rate"] != 1
                   or not r["active"] or not r["aircraft_match"] or not 0 <= r["groundspeed"] < 6.68
                   or r["gear"] != [1, 1, 1] for r in rows)):
        raise ValueError("Invalid ground history or time gap")
    y = np.array([[r[k] for k in thermal.KEYS]+[np.mean(r["raw_cht_f"])] for r in rows])
    if not np.isfinite(y).all():
        raise ValueError("Incomplete ground channels")
    x = thermal.at_seconds(t, y, TICKS)
    if x[:, 0].min() <= 470. or x[10:, 0].max() >= 1750.:
        raise ValueError("Not a low-power warm-up")
    return thermal.curves(x), x[:, -1], float(np.diff(t).max())


def compare(group, log):
    measured, native, gap = sample(log)
    rpm = measured[:, 0].mean()
    selected = {}
    for file, device, x in group:
        if (abs(x[:, 0].mean()-rpm) <= 120.
                and np.all(abs(x[0, [3, 4, 7]]-measured[0, [3, 4, 7]]) <= [10., 10., 15.])):
            selected.setdefault(file, (device, x))
    out = dict(files=len(selected), max_gap_s=round(gap, 3), mean_rpm=round(float(rpm), 2),
               seconds=POINTS, indicated=measured[POINTS].round(2).tolist(),
               native_cht_f=native[POINTS].round(2).tolist())
    if selected:
        devices, curves = zip(*selected.values())
        a = np.stack(curves)
        mid = np.median(a, 0)
        out.update(groups=dict(Counter(devices)), reference=mid[POINTS].round(2).tolist())
        for k, label in ((3, "oil"), (7, "cht")):
            delta = a[:, -1, k]-a[:, 0, k]
            out[label] = dict(rise_f=np.percentile(delta, [10, 50, 90]).round(2).tolist(),
                              indicated_rise_f=round(float(measured[-1, k]-measured[0, k]), 2),
                              mae_f=round(float(abs(measured[:, k]-mid[:, k]).mean()), 2))
        out["native_cht_mae_f"] = round(float(abs(native-mid[:, 7]).mean()), 2)
    return out
