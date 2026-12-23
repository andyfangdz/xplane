"""Compare indicated temperatures during a Field systems circuit.

One --recordings directory per collection. Optional --session arguments
identify closed, verified engine_cycle and condition_readback runs. The
output contains aggregate statistics and no aircraft or file identifiers
from the recordings. A speed crossing is not a wheel-contact measurement.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

import reference_cycle
import reference_garmin as reader
import reference_start_thermal as thermal

NAMES = (*thermal.KEYS, "gs_kt", "kias", "fpm", "pitch", "bank")
CONTROL = [0, 1, 2, 15, 5, 4, 16]
BAND = np.array([85., .65, 1., 12., 1250., 10., 430.])
CUT = np.array([-2, -1, 0, 1, 2, 3, 5, 10])
COOLING = np.array([-180, -150, -120, -90, -60, -40, -10, 0, 15, 30])
ROLLOUT = np.array([-11, -6, -3, 0, 4, 8, 12, 16, 22])


def steady(raw):
    """Non-overlapping ten-second holds, starting at each continuous segment."""
    v = raw[:len(raw)//10*10].reshape(-1, 10, len(NAMES))
    eligible = (np.isfinite(v).all(axis=(1, 2)) & (v[:, :, 0].min(1) > 1250)
                & (v[:, :, 0].max(1) < 2800) & (v[:, :, 15].min(1) > 55)
                & (v[:, :, 15].max(1) < 165) & (v[:, :, 1].min(1) > 1.)
                & (v[:, :, 3].min(1) > 130.) & (v[:, :, 2].min(1) > 5.)
                & (v[:, :, 2].max(1) < 31.) & (v[:, :, 6:10].min((1, 2)) > 300.)
                & (v[:, :, 6:10].max((1, 2)) < 1700.))
    stable = (np.ptp(v[:, :, [0, 1, 2]], axis=1) < [150., 1.15, 1.]).all(1)
    return np.median(v[eligible & stable], axis=1)


def falling(v, limit):
    return np.flatnonzero((v[1:] <= limit) & (v[:-1] > limit))+1


def reductions(raw, *, gradual=False):
    """First sample at or below 18 inHg after a high-speed power reduction."""
    for k in falling(raw[:, 2], 18.):
        if k < 10 or k+13 > len(raw):
            continue
        v = raw[k-10:k+13, :17]
        if (np.isfinite(v).all() and (v[:, 0] > 1900.).all()
                and (abs(v[5:10, 0]-2500.) < 140.).all() and (v[:, 15] > 65.).all()
                and (v[6:13, 15] > 95.).all() and v[8, 15] < 155. and v[7, 3] > 135.
                and 1000. < v[8, 5] < 9500. and (abs(v[6:10, 16]) < 650.).all()
                and v[6:10, 2].max() > 20. and v[11, 2] < 17.5
                and (v[:, 1] > 0.).all()
                and (v[:, 6:10] > 300.).all() and (v[:, 6:10] < 1700.).all()):
            # Keep shallow and steep pressure changes separate. Selection
            # uses the control traces from the two diagnostic flights.
            if gradual:
                if (abs(v[8, 2]-19.47) < 2. and abs(v[8, 1]-11.9) < 1.6
                        and abs(v[8, 15]-118.) < 16. and abs(v[12, 2]-16.53) < 2.
                        and abs(v[15, 2]-14.66) < 2. and abs(v[20, 2]-12.29) < 2.
                        and abs(v[20, 1]-5.02) < 1.65):
                    yield v[10+CUT]
            elif (v[8, 2] >= 20. and v[12, 2] < 15. and v[13, 2] < 9.5
                  and v[13, 1] < 4. and v[8, 1] > 11.):
                yield v[10+CUT]


def approach(v):
    """The full rollout through 45 seconds after first slowing to 70 knots."""
    return (np.isfinite(v[:, :15]).all() and np.isfinite(v[:20, 15:]).all()
            and v[63, 14] < 30. and v[14, 0] >= 1650. and (v[:, 0] > 440.).all()
            and (v[:18, 15] > 68.).all() and (v[:, 1] > .1).all()
            and (v[:, 6:10] > 350.).all() and (v[:, 6:10] < 1700.).all()
            and (abs(v[:18, 18]) < 16.).all() and -500. < v[29, 5] < 1700.
            and (abs(v[7:15, :3].mean(0)-[2370., 7., 14.]) < [130., 1.7, 2.]).all()
            and abs(v[4:15, 4].mean()-20.) < 10. and v[5, 3] > 140.
            and v[4:14, 16].mean() < -150. and v[23, 0] < 2100. and v[28, 0] < 1700.)


def cooling(raw):
    """Three minutes of continuous history at similar entry load and early CHT."""
    for k in falling(raw[:, 15], 70.):
        if k < 180 or k+46 > len(raw):
            continue
        v = raw[k-180:k+46]
        if not approach(v[160:]):
            continue
        entry = v[:10]
        if (np.isfinite(v[:, :15]).all() and np.isfinite(v[:180, 15:]).all()
                and (v[:, 0] > 440.).all() and (v[:178, 15] > 68.).all()
                and (v[:, 1] > .1).all() and (v[:, 6:10] > 350.).all()
                and (v[:, 6:10] < 1700.).all() and (v[:, 10:14] > 0.).all()
                and (v[:, 10:14] < 480.).all() and abs(entry[:, 10:14].mean()-335.) < 25.
                and (abs(entry[:, [0, 1, 2, 15]].mean(0)-[2500., 12., 20., 98.])
                     < [180., 2.2, 2.8, 18.]).all()):
            yield v[180+COOLING, :17]


def falling_heads(v):
    h = v[:, :, 10:14].mean(axis=2)
    return dict(seconds=COOLING.tolist(), cht_f=rounded(np.median(h, axis=0)),
                change_f=rounded(np.percentile(h-h[:, :1], [10, 50, 90], axis=0)))


def recorded_heads(items):
    if not items:
        return dict(files=0)
    groups, values = zip(*items)
    return dict(files=len(values), groups=dict(Counter(groups)), **falling_heads(np.stack(values)))


def arrivals(raw):
    """Approach near 2,370 RPM and 14 inHg, followed by a deceleration."""
    for k in falling(raw[:, 15], 70.):
        if k < 20 or k+50 > len(raw):
            continue
        v = raw[k-20:k+50]
        if approach(v):
            yield v[20+ROLLOUT, :17]


def collect(roots):
    count = 0
    gradual = []
    ids, windows, cuts, landings, heads = [], [], [], [], []
    for count, (dev, rows) in enumerate(reader.recordings(
            roots, Counter(), defaultdict(Counter), defaultdict(Counter)), 1):
        cut = landing = head = gentle = None
        for group in reader.continuous(rows):
            if len(group) < 10 or not any(r["kias"] > 55. for r in group):
                continue
            raw = np.array([[r[key] for key in NAMES] for r in group])
            block = steady(raw)
            if len(block):
                ids.extend([(count, dev)]*len(block))
                windows.append(block)
            if cut is None:
                cut = next(reductions(raw), None)
            if gentle is None:
                gentle = next(reductions(raw, gradual=True), None)
            if landing is None:
                landing = next(arrivals(raw), None)
            if head is None:
                head = next(cooling(raw), None)
        if gentle is not None:
            gradual.append((dev, gentle))
        if head is not None:
            heads.append((dev, head))
        if cut is not None:
            cuts.append((dev, cut))
        if landing is not None:
            landings.append((dev, landing))
    if not windows:
        raise ValueError("No eligible recorded holds")
    return count, np.array(ids), np.vstack(windows), cuts, landings, heads, gradual


def rounded(x):
    return np.asarray(x).round(2).tolist()


def basis(v, limit):
    rpm, fuel, manifold, _, oat, _ = v[:, :6].T
    q = fuel*(2500./rpm)*(22.5/manifold)*((oat+273.15)/288.15)
    a = (manifold-17.)/5.
    b = np.clip(q-13., -2.35, 1.6) if limit else q-13.
    return np.column_stack([np.ones(len(v)), a, b, oat-15., a*b, b*b, (rpm-2400.)/100.])


def domain(v):
    rpm, _, m, _, oat, pa = v[:, :6].T
    head = v[:, 10:14].mean(1)
    kias, fpm, _, bank = v[:, 15:].T
    q = basis(v, False)[:, 2]+13.
    return ((kias > 70.) & (kias < 140.) & (rpm > 2175.) & (rpm < 2590.)
            & (head > 215.) & (head < 405.) & (pa > -400.) & (pa < 4900.)
            & (abs(fpm) < 1100.) & (q >= 10.65) & (q <= 15.3)
            & (m > 10.) & (m < 23.5) & (oat > -8.) & (oat < 39.) & (abs(bank) < 28.))


def weights(files):
    return 1./np.bincount(files)[files]


def fit(files, x):
    """Huber reweighting, equal base weight per file, no fit to the test half."""
    if len(np.unique(files)) < 10:
        raise ValueError("Insufficient independent files for fit")
    w = a = weights(files)
    v = basis(x, False)
    y = x[:, 6:10].mean(1)
    for _ in range(10):
        coeff, _, rank, _ = np.linalg.lstsq(v*np.sqrt(a[:, None]), y*np.sqrt(a), rcond=None)
        if rank != v.shape[1]:
            raise ValueError("Insufficient control variation")
        error = v@coeff-y
        a = w*np.minimum(1., 20./np.maximum(1., abs(error)))
    return dict(files=len(np.unique(files)), coefficients=rounded(coeff),
                mae_f=rounded(np.average(abs(error), weights=w)))


def estimate(v):
    # As deployed, including the bounded rich end of the fitted curve.
    bank = basis(v, True)@np.array([1292., 19.24, -36.4, 1.45, -9.86, 6.51, 12.15])
    blend = np.clip((v[:, 2]-14.)/7., 0., 1.)[:, None]
    return bank[:, None]+[-2., -28., 2., 28.]+blend*[-10., 21., -5., -6.]


def score(files, x):
    if not len(files):
        return dict(files=0)
    w = weights(files)
    err = estimate(x)-x[:, 6:10]
    bank = err.mean(1)
    return dict(files=len(np.unique(files)), bias_f=rounded(np.average(bank, weights=w)),
                mae_f=rounded(np.average(abs(bank), weights=w)),
                channel_mae_f=rounded(np.average(abs(err), axis=0, weights=w)))


def calibration(ids, x):
    # The split is by ordinal in the de-duplicated recording stream.
    # A second hold in one file cannot cross between halves.
    ok = domain(x)
    even = ids[:, 0] % 2 == 0
    train = ok & even
    check = ok & ~even
    groups = {}
    for dev in np.unique(ids[:, 1]):
        selected = check & (ids[:, 1] == dev)
        groups[str(dev)] = score(ids[selected, 0], x[selected])
    low = check & (x[:, 2] < 16.)
    # Include a separate sensitivity check that removes extreme
    # individual channels. Keep the published coefficients and split.
    clean = (train & (x[:, 10:14].max(1) < 480.)
             & (np.ptp(x[:, 10:14], axis=1) < 80.) & (np.ptp(x[:, 6:10], axis=1) < 240.))
    return dict(fit=fit(ids[train, 0], x[train]), sensitivity=fit(ids[clean, 0], x[clean]),
                holdout=score(ids[check, 0], x[check]),
                groups=groups, below_16=score(ids[low, 0], x[low]))


def summary(v, times, *, reduction=False):
    e = v[:, :, 6:10].mean(2)
    h = v[:, :, 10:14].mean(2)
    result = dict(seconds=times.tolist(), rpm_gph_map=rounded(np.median(v[:, :, :3], 0)),
                  egt_f=rounded(np.percentile(e, [10, 50, 90], axis=0)), cht_f=rounded(np.median(h, 0)))
    if reduction:
        result.update(delta_egt_f=rounded(np.median(e-e[:, :1], axis=0)),
                      max_1s_drop_f=rounded(np.percentile(
                          np.maximum(0., np.max(-np.diff(e[:, :6], axis=1), axis=1)), [10, 50, 90, 100])))
    return result


def recorded(items, times, *, reduction=False):
    if not items:
        return dict(files=0)
    groups, values = zip(*items)
    return dict(files=len(values), groups=dict(Counter(groups)),
                **summary(np.stack(values), times, reduction=reduction))


def nearby(ids, x, controls):
    """First qualifying hold in each file, irrespective of EGT error."""
    selected = np.flatnonzero((np.abs(x[:, CONTROL]-controls) < BAND).all(axis=1))
    if not len(selected):
        return dict(files=0)
    rows = selected[np.unique(ids[selected, 0], return_index=True)[1]]
    v = x[rows]
    return dict(files=len(rows), groups=dict(Counter(ids[rows, 1].tolist())),
                controls=rounded(np.median(v[:, CONTROL], 0)),
                bank_f=rounded(np.percentile(v[:, 6:10].mean(1), [10, 50, 90])),
                channel_f=rounded(np.median(v[:, 6:14], 0)),
                cht_f=rounded(np.percentile(v[:, 10:14].mean(1), [10, 50, 90])))


def reduced_mask(x, rpm=2490., manifold=11.6, ias=110., oat=19., pa=1700.):
    """Use the same selection for the observations and the test flight."""
    controls = x[:, [0, 2, 15, 4, 5, 16]]
    return (np.abs(controls-[rpm, manifold, ias, oat, pa, 0.]) < [60., .4, 12., 10., 1250., 500.]).all(1)


def recorded_fuel(ids, x, rpm=2490., manifold=11.6, ias=110., oat=19., pa=1700.):
    """Select on RPM, pressure and flight conditions. Leave fuel as the outcome."""
    selected = np.flatnonzero(reduced_mask(x, rpm, manifold, ias, oat, pa))
    if not len(selected):
        return dict(files=0)
    rows = selected[np.unique(ids[selected, 0], return_index=True)[1]]
    v = x[rows]
    return dict(files=len(rows), groups=dict(Counter(ids[rows, 1].tolist())),
                median=rounded(np.median(v[:, CONTROL], 0)),
                fuel_gph=rounded(np.percentile(v[:, 1], [10, 50, 90])),
                egt_f=rounded(np.percentile(v[:, 6:10].mean(1), [10, 50, 90])))


def reduced_hold(ids, x, t, y, cut):
    """Report both brief transitions and sustained periods near 11.6 inHg."""
    interval = (t > cut) & (t < cut+40.)
    z, ts = y[interval], t[interval]
    where = np.flatnonzero(reduced_mask(z))
    if not len(where):
        return dict(seconds=0.)
    # Never interpolate through a gap. Use the longest continuous visit.
    visits = np.split(where, np.flatnonzero(np.diff(where) != 1)+1)
    visit = max(visits, key=lambda indices: ts[indices[-1]]-ts[indices[0]])
    seconds = ts[visit]
    times = np.arange(seconds[0], seconds[-1], 1.)
    duration = seconds[-1]-seconds[0]
    if duration < 3.:
        return dict(seconds=rounded(duration))
    v = thermal.at_seconds(seconds, z[visit], times)
    result = dict(seconds=rounded(duration), controls=rounded(np.median(v[:, CONTROL], 0)),
                  egt_f=rounded(np.median(v[:, 6:10].mean(1))), reference=recorded_fuel(ids, x))
    if duration >= 10.:
        # As in the recordings, report ten successive one-second readings.
        # Use the end of the longest visit. Never search by the outcome.
        last = thermal.at_seconds(seconds, z[visit], seconds[-1]+np.arange(-9, 1))
        span = np.ptp(last[:, :3], axis=0)
        result["last_ten"] = dict(controls=rounded(np.median(last[:, CONTROL], 0)),
                                  egt_f=rounded(np.median(last[:, 6:10].mean(1))),
                                  span=rounded(span), stable=bool((span < [150., 1.15, 1.]).all()))
    return result


def simulator(rows):
    """Extract both banks and the native channels on exactly the same clock."""
    if any(b["time"] < a["time"] for a, b in zip(rows, rows[1:])):
        raise ValueError("Reversed simulator clock")
    flight = list({r["time"]: r for r in rows if r["phase"] in ("circuit", "landing")}.values())
    if not flight or any(r["paused"] or r["replay"] or r["path_override"] or r["speed"] != 1
                         or r["rate"] != 1 or not r["active"] or not r["aircraft_match"]
                         or not r["running"] or r["starter"] for r in flight):
        raise ValueError("Incomplete or invalid flight")
    t = np.array([r["time"] for r in flight])
    y = np.array([[r[k] for k in thermal.KEYS]+[r["groundspeed"]*1.94384449, r["kias"], r["fpm"],
                  *r["raw_egt_f"], *r["raw_cht_f"]] for r in flight])
    if not (np.isfinite(t).all() and np.isfinite(y).all() and (np.diff(t) < 1.).all()
            and (np.diff(t) > 0.).all()):
        raise ValueError("Missing time or channels in simulator data")
    mixtures = np.array([r["mixture"] for r in flight])
    lean = np.flatnonzero(mixtures < .85)
    if not len(lean):
        raise ValueError("No mixture excursion")
    first = next((i for i in falling(y[:, 2], 18.) if i > lean[-1] and y[i, 15] > 95.), None)
    last = next((i for i in falling(y[:, 15], 70.) if flight[i]["phase"] == "landing"), None)
    if first is None or last is None or not first < last or not (mixtures[first:last] > .98).all():
        raise ValueError("Missing full-rich approach")
    return t, y, first, last


def compare(ids, x, flight):
    t, y, first, last = simulator(flight)
    cut, slow = t[first], t[last]
    if slow-cut < 90.:
        raise ValueError("Incomplete approach")
    target = thermal.at_seconds(t, y, slow+np.arange(-42., -22.))
    controls = np.median(target[:, CONTROL], 0)
    if not (np.ptp(target[:, :3], axis=0) < [150., 1.15, 1.]).all():
        raise ValueError("Unstable final")
    descent = (t >= cut-5.) & (t <= slow+22.)
    early = ((t >= cut+2.) & (t <= cut+3.))
    if not early.any():
        raise ValueError("No samples after power reduction")
    ref = nearby(ids, x, controls)
    result = dict(controls=rounded(controls), matches=ref, max_gap=round(float(np.diff(t[descent]).max()), 3),
                  brisk=bool(y[early, 2].min() < 9.5 and y[early, 1].min() < 4.))
    result["reduced"] = reduced_hold(ids, x, t, y, cut)
    for name, cols in (("shown", slice(6, 14)), ("native", slice(17, 25))):
        temperatures = y[:, cols]
        data = np.column_stack([y[:, :6], temperatures])
        bank = temperatures[descent, :4].mean(1)
        final = np.median(target[:, cols], 0)
        reduction = thermal.at_seconds(t, data, cut+CUT)
        landing = thermal.at_seconds(t, data, slow+ROLLOUT)
        values = dict(max_step_f=rounded(abs(np.diff(bank)).max()),
                      final_f=rounded(final), egt_f=rounded(final[:4].mean()), cht_f=rounded(final[4:].mean()),
                      reduction=summary(reduction[None], CUT, reduction=True),
                      landing=summary(landing[None], ROLLOUT))
        if t[0] <= slow + COOLING[0] and slow + COOLING[-1] <= t[-1]:
            long_final = thermal.at_seconds(t, data, slow+COOLING)
            values["cooling"] = falling_heads(long_final[None])
        if ref["files"]:
            values["egt_error_f"] = rounded(final[:4].mean()-ref["bank_f"][1])
            values["cht_error_f"] = rounded(final[4:].mean()-ref["cht_f"][1])
        result[name] = values
    return result


def run(roots, sessions):
    logs = {}
    for folder in sessions:
        reference_cycle.review(folder)
        path = next(folder.glob("*/cycle.json"))
        logs[thermal.digest(path)] = json.loads(path.read_bytes())["motion"]
    count, ids, x, cuts, landings, heads, gradual = collect(roots)
    return dict(files=count, steady_windows=len(x), calibration=calibration(ids, x),
                reduction=recorded(cuts, CUT, reduction=True), landing=recorded(landings, ROLLOUT),
                gradual=recorded(gradual, CUT, reduction=True), cooling=recorded_heads(heads),
                trials={k: compare(ids, x, rows) for k, rows in logs.items()})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recordings", action="append", type=Path, required=True)
    p.add_argument("--session", action="append", type=Path, default=[])
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Choose a new output file")
    result = run(args.recordings, args.session)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(result, out, allow_nan=False, indent=2, sort_keys=True)
        out.write("\n")


if __name__ == "__main__":
    main()
