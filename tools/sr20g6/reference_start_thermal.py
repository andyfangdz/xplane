"""Compare stationary warm-up observations to recorded SR20 starts.

Use start_card.py --warmup --probes on a separate systems trial.
Supply one --recordings directory per collection and one or more
--sim paths to start.json. This checks indications at matched times.
Throttle, mixture, airflow and probe installations can differ.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np

import reference_garmin as reader
import start_card
import trial


SENSORS = ("rpm", "gph", "map_inhg", "oil_f", "oat_c", "pa_ft")
CYLINDERS = tuple(f"{name}{n}_f" for name in ("egt", "cht") for n in range(1, 5))
KEYS = (*SENSORS, *CYLINDERS)
SECONDS = 121
POINTS = (0, 5, 10, 20, 30, 60, 90, 120)


def crossings(a):
    """First sample above 500 RPM. Require a stopped engine before the crank."""
    if len(a) < SECONDS+6:
        return
    for i in np.flatnonzero((a.rpm[1:] > 500) & (a.rpm[:-1] < 500))+1:
        if i < 6 or i+SECONDS > len(a) or not (a.rpm[i-6:i-2] < 150.).all():
            continue
        period = a[i:i+SECONDS]
        if not ((a.gs_kt[i-6:i+SECONDS] < 4).all() and (period.kias < 36).all()
                and (np.abs(period.fpm) < 290).all() and (period.rpm > 470).all()
                and (period.rpm < 2100).all() and (period.gph >= .7).all()
                and (period.gph <= 13).all() and -500 <= period.pa_ft[0] < 1800):
            continue
        x = np.column_stack([period[k] for k in KEYS])
        if (np.isfinite(x).all() and (x[:, 6:10] > 0).all() and (x[:, 6:10] < 1690).all()
                and (x[:, 10:14] > 0).all() and (x[:, 10:14] < 480).all()):
            # Keep these stopped readings separate. Similar oil temperatures
            # do not ensure that two sets of probes have cooled equally.
            history = np.column_stack([a[k][i-6:i-2] for k in CYLINDERS])
            yield x, np.median(history.reshape(4, 2, 4).mean(axis=-1), axis=0)


def restart_indices(a, *, first_five=False):
    """Keep the first five seconds separate from the sustained 15-second check."""
    length = 6 if first_five else 16
    for i in np.flatnonzero((a.rpm[1:] > 500.) & (a.rpm[:-1] < 500.))+1:
        if i < 3 or i+length > len(a):
            continue
        period = a[i-3:i+length]
        x = np.column_stack([period[k] for k in KEYS])
        if (not np.isfinite(x[:, 3:]).all() or not np.isfinite(x[3:, :3]).all()
                or not (period.gs_kt < 4.).all() or not (period.kias < 36.).all()
                or not (abs(period.fpm) < 290.).all() or not -500 <= x[3, 5] < 1800
                or not 0. <= x[0, 0] < 200. or not (x[:3, 0] < 500.).all()
                or not ((x[3:, 0] > 450.) & (x[3:, 0] < 2100.)).all()
                or not ((x[3:, 1] >= .7) & (x[3:, 1] <= 13.)).all()
                or not ((x[:, 6:10] > 0.) & (x[:, 6:10] < 1690.)).all()
                or not ((x[:, 10:] > 0.) & (x[:, 10:] < 480.)).all()
                or x[0, 10:].mean() < 150.):
            continue
        yield i, x


def short_restarts(a, *, first_five=False):
    for _, x in restart_indices(a, first_five=first_five):
        yield x


def after_five(a, i):
    """Describe the same continuous event through second 15. Never change the five-second score."""
    tail = a.rpm[i+6:i+16]
    for speed in tail:
        if not np.isfinite(speed) or speed < 0.:
            return "invalid_rpm"
        if speed <= 450.:
            return "below_50" if ((tail >= 0.) & (tail < 50.)).any() else "at_or_below_450"
        if speed >= 2100.:
            return "at_or_above_2100"
    if len(tail) < 10:
        return "incomplete"
    # A complete trace in the speed band can still lose temperature,
    # fuel-flow or motion coverage. Use the exact sustained checks.
    if next(short_restarts(a[i-3:i+16]), None) is None:
        return "failed_other_checks"
    return "sustained"


def restart_match(short, log, *, first_five=False):
    """Match on both probe banks before firing. Do not fall back to oil alone."""
    if not log["warm_restart"]:
        raise ValueError("Expected a restart")
    elapsed, _, shown = simulation_series(log)
    return restart_window(short, log["trace"], elapsed, shown, first_five=first_five)


def cycle_prefix(log, short, prefixes):
    """Score only the hot restart in a verified engine_cycle session.

    This flight has a shorter idle hold. It cannot enter the two-minute
    stationary comparison. Keep exactly the same 5 and 15 s rules.
    """
    if (log["version"] != 139 or log["status"] != "checks_passed_pending_log_review"
            or not log["checks"] or not all(log["checks"].values())
            or not log["checks"].get("restart") or not log["checks"].get("landing")):
        raise ValueError("Missing complete post-flight restart")
    stopped = log["warm_stopped"]
    # warm_stopped is the end of the soak. The three-second reference
    # can precede it when the engine catches promptly. Retain this soak
    # only, excluding the cold start and any earlier shutdown.
    begin = log["soak_start"]["time"]
    rows = [r for r in log["trace"] if r["time"] >= begin]
    if not begin <= stopped["time"] or any(
            r["starter"] or r["running"] for r in rows if r["time"] <= stopped["time"]):
        raise ValueError("Interrupted post-flight soak")
    i = next((n for n, r in enumerate(rows) if r["phase"] in ("crank", "pressure")
              and r["rpm"] > 500.), None)
    if (not i or not rows[i-1]["rpm"] < 500. or not stopped["oil_f"] > 100.
            or not any(r["starter"] for r in rows[:i+1])):
        raise ValueError("Expected a new starter engagement and RPM crossing")
    window = [r for r in rows[i:] if r["time"] <= rows[i]["time"] + 18.]
    t = np.asarray([r["time"] - window[0]["time"] for r in window])
    shown = np.asarray([[r[k] for k in KEYS] for r in window], dtype=float)
    shown[:, 2] = [r["eis_map_inhg"] for r in window]
    if (t[-1] < 16. or not np.isfinite(t).all() or not np.isfinite(shown).all()
            or not np.all((np.diff(t) > 0.) & (np.diff(t) < 2.))
            or not np.all((shown[:, 6:10] > 0.) & (shown[:, 6:10] < 1690.))
            or not np.all((shown[:, 10:] > 0.) & (shown[:, 10:] < 480.))
            or not -500. <= shown[0, 5] < 1800. or abs(shown[0, 4]-20.) > 1.5
            or any(r["paused"] or r["rate"] != 1 or r["speed"] != 1 or r["replay"]
                   or not r["active"] or not r["aircraft_match"] or not r["running"]
                   or not 0. <= r["groundspeed"] < .25 or r["gear"] != [1, 1, 1]
                   or r["applied"] < .97 or not .99 <= r["mixture"] <= 1.001
                   or abs(r["power_loss"]) > .001 or r["egt_cruise_weight"] != 0.
                   for r in window)):
        raise ValueError("Failed post-flight measurement guard")
    return dict(soak_s=log["soak_s"], postflight=True,
                hot_restart=restart_window(short, rows, t, shown, first_five=False),
                restart_first_five=restart_window(prefixes, rows, t, shown, first_five=True))


def restart_window(short, rows, elapsed, shown, *, first_five):
    """Use identical selection, cadence and scoring for either test."""
    data = at_seconds(elapsed, shown, np.arange(6 if first_five else 16))
    crossing = next(r["time"] for r in rows if r["phase"] in ("crank", "pressure") and r["rpm"] > 500.)
    prior = [r for r in rows if crossing-5. <= r["time"] <= crossing-1.]
    t = np.array([r["time"]-crossing for r in prior])
    if (len(prior) < 2 or not t[0] <= -3. <= t[-1] or np.diff(t).min() <= 0.
            or np.diff(t).max() >= 2. or any(r["running"] or r["paused"] or r["replay"]
            or r["rate"] != 1 or r["speed"] != 1 or not r["active"] for r in prior if r["time"] <= crossing-3.)):
        raise ValueError("Missing stopped measurements before firing")
    pre = np.array([np.interp(-3., t, [r[k] for r in prior]) for k in CYLINDERS])
    if not np.isfinite(pre).all():
        raise ValueError("Invalid restart temperatures")
    before = pre.reshape(2, 4).mean(1)
    selected = {}
    seconds = list(range(6)) if first_five else [0, 5, 10, 15]
    count = seconds[-1]+1
    speed = slice(2 if first_five else 5, count)
    outcomes = {}
    for file, device, x, *ending in short:
        if ending and (not first_five or len(ending) > 1):
            raise ValueError("Unexpected restart follow-up")
        if len(x) != count+3:
            raise ValueError("Restart coverage does not match the selected interval")
        delta = x[0, 6:].reshape(2, 4).mean(1)-before
        if (abs(delta[0]) <= 60. and abs(delta[1]) <= 20.
                and abs(x[3, 3]-data[0, 3]) <= 25. and abs(x[3, 4]-data[0, 4]) <= 10.
                and abs(np.median(x[3:, 0][speed])-np.median(data[speed, 0])) <= 120.):
            if first_five:
                outcomes.setdefault(file, ending[0] if ending else "unknown")
            selected.setdefault(file, (device, x))
    result = dict(starts=len(selected), before_f=before.round(2).tolist(),
                  seconds=seconds, indicated=curves(data)[seconds].round(2).tolist())
    if selected:
        groups, values = zip(*selected.values())
        if first_five:
            result["after_five"] = dict(Counter(outcomes.values()))
        sample = curves(np.stack(values))
        result["turning_at_minus_three"] = sum(int(x[0, 0] >= 100.) for x in values)
        result["stopped_at_minus_three"] = stopped_subset(sample, curves(data[:count]))
        middle = np.median(sample, axis=0)
        result.update(groups=dict(Counter(groups)), reference_before_f=middle[0, -2:].round(2).tolist(),
                      median=middle[3:][seconds].round(2).tolist(),
                      sampling=restart_sensitivity(elapsed, shown, sample),
                      mae_f=np.mean(abs(curves(data[:count])[:, -2:]-middle[3:, -2:]), axis=0).round(2).tolist())
    return result


def stopped_subset(sample, displayed):
    """Sensitivity to admitting a rotating shaft at the pre-start reading."""
    rpm, flow = sample[:, 0, :2].T
    eligible = (rpm < 50.) & (rpm >= 0.) & (flow >= 0.) & (flow <= .1)
    subset = dict(starts=int(eligible.sum()))
    if eligible.any():
        middle = np.median(sample[eligible, 3:], axis=0)
        mae = np.mean(abs(displayed[:, -2:]-middle[:, -2:]), axis=0)
        subset.update(mae_f=mae.round(2).tolist())
    return subset


def restart_sensitivity(t, displayed, sample):
    """Bound the effect of observing a crossing at 1 Hz.

    Keep the matching files fixed. Sample the original, faster simulator
    stream at five phases. Include both endpoints as sensitivity checks.
    No optimization on the observed errors or alignment on temperature.
    """
    target = sample[:, 3:]
    reference = np.median(target, axis=0)
    rise = np.median(target[:, :, 6]-target[:, :1, 6], axis=0)
    ticks = np.arange(len(reference))
    results = []
    for offset in (0., .25, .5, .75, 1.):
        y = curves(at_seconds(t, displayed, ticks+offset))
        delta = np.abs(y-reference)
        rpm, flow, pressure = delta[:6, :3].mean(axis=0)
        individual = np.abs(y[:, 6]-target[:, :, 6]).mean(axis=1)
        results.append(dict(
            seconds=offset, egt_mae_f=round(float(delta[:, 6].mean()), 2),
            # Keep the first six readings of the sustained match.
            # Matching on RPM at seconds 2–5 can select a different file.
            first_six_egt_mae_f=round(float(delta[:6, 6].mean()), 2),
            egt_rise_mae_f=round(float(np.mean(abs(y[:, 6]-y[0, 6]-rise))), 2),
            file_mae_range_f=np.round([individual.min(), individual.max()], 2).tolist(),
            first_six_mae=dict(rpm=round(float(rpm), 2), gph=round(float(flow), 3),
                               map_inhg=round(float(pressure), 3))))
    return results


def collect(roots, short=None, prefixes=None):
    examples = []
    counts = Counter()
    names = (*KEYS, "gs_kt", "kias", "fpm")
    for index, (device, rows) in enumerate(reader.recordings(roots, counts, defaultdict(Counter),
                                                            defaultdict(Counter))):
        for section in reader.continuous(rows):
            if len(section) < (9 if prefixes is not None else 19 if short is not None else SECONDS+6) or not any(r["rpm"] < 200. for r in section):
                continue
            a = np.rec.fromarrays([[r[k] for r in section] for k in names], names=names)
            examples.extend((index, device, event) for event in crossings(a))
            if short is not None:
                short.extend((index, device, event) for event in short_restarts(a))
            if prefixes is not None:
                prefixes.extend((index, device, event, after_five(a, i))
                                for i, event in restart_indices(a, first_five=True))
    return examples


class NoStationaryMatch(ValueError):
    """No full two-minute comparison. Short intervals may still have support."""


def matched(events, target, oil, oat):
    """Keep the first eligible start in each file, with no score-based choices."""
    selected = {}
    for number, device, (x, before) in events:
        delta = x[15:, 0]-target
        if (abs(x[0, 3]-oil) <= 25. and abs(x[0, 4]-oat) <= 10.
                and abs(np.median(delta)) <= 120. and np.max(abs(delta)) <= 275.):
            selected.setdefault(number, (device, x, before))
    if not selected:
        raise NoStationaryMatch("No matching stationary starts")
    devices, traces, temperatures = zip(*selected.values())
    return Counter(devices), np.stack(traces), np.stack(temperatures)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def simulation_series(log):
    """Use the first 500 RPM crossing of the new start even on a warm restart."""
    if (log["status"] != "diagnostic_only" or log.get("error") or not log["warmup"]
            or log["version"] != 139 or not trial.field_trial(log["acf"], 139)
            or not log["probes"] or not log["starter_seen"] or log["hot_hold"]
            or log["rich_crank"] or log["idle_ratio"] is not None
            or not log["idle"]["stable"] or not 700. <= log["idle"]["mean"] <= 750.
            or log["script_sha256"] != digest(Path(start_card.__file__))):
        raise ValueError("Use a complete two-minute probe test and matching pilot")
    prestart = log.get("warm_stopped" if log["warm_restart"] else "initial")
    if (not prestart or prestart["parked"] != 1 or prestart["running"] or prestart["field_rpm"] != 0.
            or (log["warm_restart"] and not prestart["oil_f"] > 100.)):
        raise ValueError("Missing parked condition before start")
    stopped = log["restored"]
    if (log["restore_errors"] or stopped["parked"] != 1 or not abs(stopped["field_rpm"]) < 1.
            or any(stopped[k] for k in ("running", "key", "starter", "pump", "selector"))
            or any(stopped["battery"]+stopped["generators"])):
        raise ValueError("Missing shutdown or restoration")
    events = log["trace"]
    index = next((i for i, r in enumerate(events)
                  if r["phase"] in ("crank", "pressure") and r["rpm"] > 500.), None)
    if (not index or not events[index-1]["rpm"] < 500.
            or not events[index]["time"] > prestart["time"]):
        raise ValueError("Missing start crossing")
    after = events[index:]
    end = next((i for i, row in enumerate(after) if row["time"] >= after[0]["time"]+120), None)
    if end is None:
        raise ValueError("Short warm-up")
    rows = after[:end+1]
    target = log["warmup_rpm"]
    t = np.asarray([r["time"]-rows[0]["time"] for r in rows])
    if (not np.isfinite(t).all() or not (np.diff(t) > 0.).all() or not (np.diff(t) < 2.).all()
            or target not in (1000, 1200, 1600) or rows[-1]["phase"] != "warmup"
            or abs(rows[-1]["rpm"]-target) > 30.):
        raise ValueError("Clock or RPM disagrees with the planned hold")
    lean = log.get("lean_hold", False)
    if lean and (target != 1600 or log["warm_restart"]):
        raise ValueError("Invalid lean comparison")
    entered = False
    for r in rows:
        if lean and r["phase"] == "warmup":
            entered = True
        expected_mix = .92 if lean and (entered or
            (r["phase"] == "acquire_1600" and r["time"] > log["post_start"]["time"])) else 1.
        if (r["paused"] or r["speed"] != 1 or r["rate"] != 1 or r["replay"]
                or not 0. <= r["groundspeed"] < .25 or not r["active"] or not r["aircraft_match"]
                or r["gear"] != [1, 1, 1] or r["running"] != 1
                or not expected_mix-.01 <= r["mixture"] <= expected_mix+.001
                or r.get("egt_cruise_weight", 0.) != 0. or not abs(r["power_loss"]) <= .001
                or len(r["raw_egt_f"]) != 4 or len(r["raw_cht_f"]) != 4):
            raise ValueError("Flight or instrumentation guard")
    displayed = np.asarray([[r[k] for k in KEYS] for r in rows], dtype=float)
    native = displayed.copy()
    displayed[:, 2] = [r["eis_map_inhg"] for r in rows]
    native[:, 6:] = [r["raw_egt_f"]+r["raw_cht_f"] for r in rows]
    if not (np.isfinite(displayed).all() and np.isfinite(native).all()):
        raise ValueError("Missing simulated indication")
    if (not -500 <= native[0, 5] < 1800 or abs(native[0, 4]-20.) > 1.5
            or not (abs(native[t >= 15., 0]-target) <= 275.).all()
            or any(not (np.all((z[:, 6:10] > 0.) & (z[:, 6:10] < 1690.))
                        and np.all((z[:, 10:] > 0.) & (z[:, 10:] < 480.))) for z in (native, displayed))):
        raise ValueError("Unexpected ground conditions or readings")

    return t, native, displayed


def at_seconds(t, z, seconds=None):
    # Interpolate the faster simulator reader only. Aircraft records stay at 1 Hz.
    if seconds is None:
        seconds = np.arange(SECONDS)
    if not (t[0] <= seconds.min() and seconds.max() <= t[-1]):
        raise ValueError("Missing interval for resampling")
    return np.column_stack([np.interp(seconds, t, v) for v in z.T])


def simulated(log):
    t, native, displayed = simulation_series(log)
    return at_seconds(t, native), at_seconds(t, displayed), float(np.diff(t).max())


def curves(z):
    return np.concatenate([z[..., :6], np.mean(z[..., 6:10], -1, keepdims=True),
                           np.mean(z[..., 10:14], -1, keepdims=True)], axis=-1)


def profile(z):
    subset = z[list(POINTS)]
    return {key: values.round(2).tolist() for key, values in zip((*SENSORS, "mean_egt", "mean_cht"), subset.T)}


def before_start(log, history):
    """Report pre-start context without selecting on temperature error."""
    row = log["warm_stopped" if log["warm_restart"] else "initial"]
    before = np.asarray([row[k] for k in CYLINDERS]).reshape(2, 4).mean(axis=-1)
    if not np.isfinite(before).all():
        raise ValueError("Missing stopped indications")
    result = {}
    for i, key in enumerate(("mean_egt", "mean_cht")):
        values = history[:, i]
        values = values[np.isfinite(values) & (values > 0)]
        result[key] = dict(displayed=round(float(before[i]), 2), recordings=len(values),
                           percentiles=np.percentile(values, [10, 50, 90]).round(2).tolist() if len(values) else [])
    return result


def late_match(x, displayed, *, controls=None):
    """How much joint RPM, fuel flow and manifold pressure support exists?"""
    traces = np.median(curves(x)[:, 61:], axis=1)
    target = np.median(curves(displayed)[61:], axis=0)
    fields = (*SENSORS, "mean_egt", "mean_cht")

    def summary(row):
        return dict(zip(fields, row.round(2).tolist()))

    result = dict(displayed=summary(target))
    pooled = np.median(x[:, 61:121, 6:10], 0)
    if controls is not None:
        # Hold membership fixed across builds without changing the scored
        # temperatures or overwriting the new simulator's control readings.
        target = np.asarray(controls, dtype=float)
        if target.shape != (3,) or not np.isfinite(target).all() or (target <= 0.).any():
            raise ValueError("Expected positive RPM, fuel flow and manifold pressure")
        result["controls"] = target.tolist()
    keep = np.ones(len(traces), dtype=bool)
    for i, (label, limit) in enumerate((("rpm", 50.), ("rpm_flow", .25), ("rpm_flow_map", .5))):
        keep &= np.abs(traces[:, i]-target[i]) <= limit
        result[label] = dict(count=int(keep.sum()), median=summary(np.median(traces[keep], axis=0))
                             if keep.any() else None)
        if keep.any():
            # Freeze the subset using controls alone before scoring the
            # individual probes and the median of each channel each second.
            ref = x[keep, 61:121, 6:10]
            observed = displayed[61:121, 6:10]
            individual = np.mean(abs(observed-ref), axis=(1,2))
            # With one simulator trace the sum of its two absolute
            # errors cannot be smaller than this distance between
            # reference medians. Compare like channels and seconds.
            subset = np.median(ref, 0)
            result[label].update(
                pooled_separation_f=round(float(np.mean(abs(subset-pooled))), 3),
                median_egt_mae_f=round(float(np.mean(abs(observed-subset))), 2),
                all_egt_mae_f=round(float(individual.mean()), 2),
                range_egt_mae_f=[round(float(v), 2) for v in (individual.min(), individual.max())])
    return result


def stopping(log):
    """Use only adjacent observations with the engine off and nearly stopped."""
    result = {}
    previous = None
    for r in log["trace"]:
        if (r["phase"] not in ("coast", "restore", "warm_stopped") or r["running"]
                or not abs(r["rpm"]) < 150. or not 0. <= r["mixture"] < .01):
            previous = None
            continue
        if previous and r["phase"] == previous["phase"] and 0 < r["time"]-previous["time"] < 1.:
            a, b = [np.mean([v[k] for k in CYLINDERS[:4]]) for v in (previous, r)]
            if abs(b-a) > result.get(r["phase"], {}).get("change_f", -1.):
                result[r["phase"]] = dict(change_f=float(abs(b-a)), seconds=round(r["time"]-previous["time"], 3),
                                          rpm=[previous["rpm"], r["rpm"]], displayed_f=[float(a), float(b)],
                                          native_f=[float(np.mean(v["raw_egt_f"])) for v in (previous, r)])
        previous = r
    return result


def cumulative_rates(t, gph, native, mass, used):
    """Measure the slopes of integrated flow and the two sampled counters."""
    dt = np.diff(t)
    indicated = np.r_[0., np.cumsum(dt*(gph[1:]+gph[:-1])/7200.)]
    from_engine = np.r_[0., np.cumsum(dt*(native[1:]+native[:-1])/(12.*trial.KG))]
    tank = (mass[0]-mass)/(6.*trial.KG)
    totalizer = used-used[0]
    elapsed = t-np.mean(t)
    totals = np.column_stack((indicated, from_engine, tank, totalizer))
    slopes = 3600.*(elapsed@totals)/(elapsed@elapsed)
    rate = dict(zip(("indicated", "native", "tank", "used"), slopes.round(5).tolist()))
    gap = abs(tank-totalizer).max()
    return dict(gph=rate, max_tank_used_gap_gal=round(float(gap), 6),
                gap_in_seconds_of_flow=round(float(gap*(t[-1]-t[0])/indicated[-1]), 3))


def fuel_balance(log):
    """Cross-check flow, fuel used and tank loss over the same steady minute."""
    rows = log["trace"]
    start = next(r["time"] for r in rows if r["phase"] in ("pressure", "crank") and r["rpm"] > 500.)
    held = [r for r in rows if 60. <= r["time"]-start <= 120.]
    if len(held) < 2 or any(r["phase"] != "warmup" for r in held):
        raise ValueError("Missing steady hold")
    keys = ("time", "gph", "native_kg_s", "tank_kg", "eis_used_gal", "map_inhg", "eis_map_inhg",
            "bsfc_ratio", "ground_map_weight", "ground_map_scale", "map_scale", "egt_ground_weight")
    x = np.asarray([[r[k] for k in keys] for r in held])
    t, gph, native, mass, used, mp, shown, bsfc, pressure, gain, scale, thermal = x.T
    dt = np.diff(t)
    span = t[-1]-t[0]
    if (not np.isfinite(x).all() or span < 56. or dt.min() <= 0 or dt.max() >= 2.
            or np.any(np.diff(mass) > .001) or np.any(np.diff(used) < -.0001)
            or mass[-1] < 0 or used[0] < 0 or min(gph) <= 0 or min(native) <= 0
            or np.any((pressure < 0) | (pressure > 1) | (thermal < 0) | (thermal > 1))):
        raise ValueError("Incoherent time, fuel or model state")

    def rate(series):
        return float(np.dot(dt, (series[1:]+series[:-1])*.5)/span)

    # Native mass is in kg. The airframe uses six pounds per US gallon.
    native_gph = rate(native)*600/trial.KG
    tank_gph = (mass[0]-mass[-1])*600/trial.KG/span
    eis_gph = (used[-1]-used[0])*3600/span
    return dict(cumulative=cumulative_rates(t, gph, native, mass, used),
                span_s=round(float(span), 3), indicated_gph=round(rate(gph), 4),
                native_gph=round(native_gph, 4), tank_gph=round(float(tank_gph), 4),
                used_gph=round(float(eis_gph), 4), map_inhg=round(rate(mp), 3),
                map_readback_max=round(float(abs(shown-mp).max()), 4),
                bsfc=round(rate(bsfc), 4), ground_map_weight=round(rate(pressure), 4),
                ground_map_scale=round(rate(gain), 4), map_scale=round(rate(scale), 4),
                egt_ground_weight=round(rate(thermal), 4))



def coast_down(log):
    """Compare the native discontinuity and Field response in the same samples."""
    rows = [r for r in log["trace"] if r["phase"] == "coast"]
    if len(rows) < 45 or any(r["running"] or not 0. <= r["mixture"] <= .01 or r["paused"] or r["replay"]
                             or r["active"] != 1 or r["aircraft_match"] != 1 or not 0. <= r["groundspeed"] < .25
                             or r["speed"] != 1 or r["rate"] != 1 or r["gear"] != [1, 1, 1]
                             or r["egt_ground_weight"] != 1. for r in rows):
        raise ValueError("Interrupted coast-down")
    t = np.array([r["time"] for r in rows], dtype=float)
    t -= t[0]
    raw = np.asarray([r["raw_egt_f"] for r in rows])
    y = np.asarray([[r[k] for k in CYLINDERS[:4]] for r in rows])
    if (raw.shape != y.shape or not np.isfinite(raw+y).all() or not np.isfinite(t).all()
            or np.diff(t).min() <= 0. or np.diff(t).max() >= .5 or t[-1] < 10.):
        raise ValueError("Bad coast-down probe coverage")
    native = raw.mean(axis=1)
    shown = y.mean(axis=1)
    n = int(np.argmax(np.diff(native)))
    points = (0, 1, 2, 3, 5, 10)
    return dict(samples=len(t), seconds=points, max_interval_s=round(float(np.diff(t).max()), 3),
                native_f=np.interp(points, t, native).round(2).tolist(),
                displayed_f=np.interp(points, t, shown).round(2).tolist(),
                native_jump_f=round(float(native[n+1]-native[n]), 3),
                simultaneous_change_f=round(float(shown[n+1]-shown[n]), 3),
                max_rise_f=round(max(0., float(np.diff(y, axis=0).max())), 3))



def compare(events, log, *, fixed_controls=()):
    native, displayed, gap = simulated(log)
    counts, x, history = matched(events, log["warmup_rpm"], native[0, 3], native[0, 4])
    middle = np.median(x, axis=0)
    # Quantiles use each recording's four-channel mean at each second.
    lower, center, upper = np.percentile(curves(x), [10, 50, 90], axis=0)
    result = dict(before_start=before_start(log, history),
                  late_match=late_match(x, displayed), stopping=stopping(log),
                  starts=len(x), counts={str(k): v for k, v in sorted(counts.items())},
                  warm_restart=log["warm_restart"], target=log["warmup_rpm"], max_interval_s=round(gap, 3),
                  hold_mixture=.92 if log.get("lean_hold") else 1.,
                  seconds=POINTS, p10=profile(lower), median=profile(center), p90=profile(upper),
                  native=profile(curves(native)), displayed=profile(curves(displayed)))
    if fixed_controls and not log["warm_restart"] and log["warmup_rpm"] == 1600:
        result["fixed_controls"] = [late_match(x, displayed, controls=v) for v in fixed_controls]
    # Give each channel and each second equal weight. Compare individual
    # simulator channels with the file median of that same measured channel.
    for kind, z in (("native", native), ("displayed", displayed)):
        residual = z-middle
        error = {}
        for label, span in (("rise", slice(0, 16)), ("warm", slice(16, 61)), ("late", slice(61, 121))):
            error[label] = {k: round(float(np.mean(abs(residual[span, j]))), 3)
                            for k, j in (("egt_f", slice(6, 10)), ("cht_f", slice(10, 14)),
                                         ("map_inhg", 2), ("rpm", 0), ("gph", 1))}
        result[kind+"_mae"] = error
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recordings", action="append", type=Path, required=True)
    parser.add_argument("--sim", action="append", type=Path, default=[])
    parser.add_argument("--cycle", action="append", type=Path, default=[],
                        help="Closed engine_cycle harness session for the post-flight comparison")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fixed-controls", action="append", type=float, nargs=3, default=[],
                        metavar=("RPM", "GPH", "INHG"),
                        help="Also score a fixed subset of each cold 1,600 RPM pool using historical controls")
    parser.add_argument("--ground-checks", action="store_true",
                        help="Check native and indicated fuel consumption and probe continuity through cutoff")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Select a new file")
    if not args.sim and not args.cycle:
        parser.error("Provide a probe file or a completed flight cycle")
    if args.cycle and not args.ground_checks:
        parser.error("Use --ground-checks for hot restart comparisons")
    logs = {digest(path): json.loads(path.read_bytes()) for path in args.sim}
    for log in logs.values():
        simulated(log)
    short = [] if args.ground_checks else None
    prefixes = [] if args.ground_checks else None
    events = collect(args.recordings, short, prefixes)
    result = {}
    for key, log in logs.items():
        try:
            result[key] = compare(events, log, fixed_controls=args.fixed_controls)
        except NoStationaryMatch:
            if not (args.ground_checks and log["warm_restart"]):
                raise
            _, shown, gap = simulated(log)
            result[key] = dict(starts=0, counts={}, warm_restart=True, target=log["warmup_rpm"],
                               max_interval_s=round(gap, 3), seconds=POINTS, displayed=profile(curves(shown)))
    if args.ground_checks:
        for key, log in logs.items():
            result[key].update(fuel_balance=fuel_balance(log), coast_down=coast_down(log))
            if log["warm_restart"]:
                result[key]["hot_restart"] = restart_match(short, log)
                result[key]["restart_first_five"] = restart_match(prefixes, log, first_five=True)
    if args.cycle:
        import reference_cycle
        for folder in args.cycle:
            reference_cycle.review(folder)
            path = next(folder.glob("*/cycle.json"))
            result[digest(path)] = cycle_prefix(json.loads(path.read_bytes()), short, prefixes)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(result, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
