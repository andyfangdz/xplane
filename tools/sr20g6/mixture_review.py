"""Reconstruct a completed mixture_response schedule from its readings.

The summary separates X-Plane's native probes from the four indicated
temperatures. A maximum in the trace need not be a confirmed EIS peak.
Two flights can be compared on the same half-second clock. Report
differences in engine and flight conditions before comparing the displays.
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from statistics import median

import numpy as np

import mixture_response as m


def recipe(log):
    return log["alt"], log["map"], log["seconds"], log["deep"]


def check(log):
    alt, mp, seconds, deep = recipe(log)
    if (log["status"] != "observed" or log.get("error") or log["version"] != 139
            or not m.t.field_trial(log["acf"], log["version"]) or type(deep) is not bool
            or mp not in m.POINTS.get(alt, ()) or (deep and (alt, mp) != (6000, 22.3))
            or log["script_sha256"] != hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()):
        raise ValueError("Expected a completed test and matching pilot")
    first, last, trace = log["initial"], log["restored"], log["trace"]
    if (not trace or abs(first["map_inhg"]-mp) > .2
            or any(abs(first[k]-last[k]) > .002 for k in ("mixture", "throttle"))):
        raise ValueError("Incomplete entry or return")
    for row in [first, *trace, last]:
        m.validate(row, alt, mp, paused=row is first or row is last)
        if (not m.steady_power(first["shaft_pct"], row["shaft_pct"])
                or abs(row["throttle"]-first["throttle"]) > .002 or abs(row["bank"]) >= 3.
                or abs(row["fpm"]) >= 300.
                or abs(row["gph"]-row["fuel_kg_s"]*600/m.t.KG) > 1e-7
                or ("weight" in row) != ("weight" in first)
                or not 0. <= row.get("weight", 0.) <= 1.):
            raise ValueError("Flight state or sensor disagreement")
        for k in ("egt", "cht"):
            if row[k+"_f"] != [row[f"{k}{n}_f"] for n in range(1, 5)]:
                raise ValueError("Inconsistent cylinder selection")
    start, target = first["time"], first["mixture"]
    prev = start
    for r in trace:
        dt, t = r["time"]-prev, r["time"]-start
        phase, setting = m.command(first["mixture"], t, seconds, deep)
        if (not 0. <= dt <= .85 or abs(r["mixture"]-target) > .002
                or phase != r["phase"] or not abs(setting-r["commanded"]) < 1e-8
                or not abs(dt-r["interval"]) < 1e-8 or not abs(t-r["elapsed"]) < 1e-8):
            raise ValueError("Timing, schedule or control mismatch")
        if abs(setting-target) > .00005:
            target = setting
        prev = r["time"]
    if not 52+1.5*seconds <= prev-start <= 52.85+1.5*seconds or last["time"] < prev:
        raise ValueError("Missing end of tested interval")
    return trace


def snapshot(rows):
    last = [r for r in rows if r["elapsed"] >= rows[-1]["elapsed"]-3]
    info = {k: round(median(r[k] for r in last), 4)
            for k in ("gph", "rpm", "mixture", "map_inhg", "oil_f", "shaft_pct", "eis_power_pct", "kias")}
    for k in ("native_f", "egt_f", "cht_f"):
        info[k] = np.median([r[k] for r in last], axis=0).round(2).tolist()
    return info


def excursion(rows, key):
    temps = np.asarray([r[key] for r in rows])
    peak = np.argmax(temps, axis=0)
    delta = temps.max(axis=0)-np.median(temps[-5:], axis=0)
    return dict(seconds=[round(rows[i]["elapsed"], 3) for i in peak],
                peak_f=temps.max(axis=0).round(2).tolist(), end_drop_f=delta.round(2).tolist(),
                flow_at_max=[round(rows[i]["gph"], 3) for i in peak],
                gap_f=round(float(np.ptp(temps, axis=1).max()), 2))


def summarize(log):
    trace = check(log)
    phases = ("entry", "rich", "lean", "rich_again", "return")
    holds = {k: snapshot([r for r in trace if r["phase"] == k]) for k in phases}
    segment = [r for r in trace if r["phase"] in ("decrease", "lean")]
    def bounds(k):
        vals = [r[k] for r in trace]
        return [round(float(f(vals)), 5) for f in (min, max)]
    limits = {k: bounds(k) for k in ("gph", "kias", "fpm", "bank", "rpm", "interval", "shaft_pct")}
    if "weight" in trace[0]:
        limits["weight"] = bounds("weight")
    bias = np.array([r["egt_f"] for r in trace])-np.array([r["native_f"] for r in trace])
    return dict(recipe=recipe(log), samples=len(trace), limits=limits, holds=holds,
                max_difference_f=round(float(abs(bias).max()), 2),
                native=excursion(segment, "native_f"), indicated=excursion(segment, "egt_f"))


def compare(a, b):
    if recipe(a) != recipe(b):
        raise ValueError("Different inputs")
    x, y = check(a), check(b)
    times = np.arange(1., 52+1.5*a["seconds"], .5)
    def series(rows, key):
        return np.interp(times, [r["elapsed"] for r in rows], [r[key] for r in rows])
    keys = ("throttle", "mixture", "rpm", "map_inhg", "oat_c", "gph", "kias",
            "shaft_pct", "eis_power_pct", "oil_f", *[f"cht{i}_f" for i in range(1, 5)])
    result = {}
    for key in keys:
        error = abs(series(y, key)-series(x, key))
        result[key] = dict(median=round(float(np.median(error)), 5),
                           p95=round(float(np.percentile(error, 95)), 5),
                           maximum=round(float(error.max()), 5))
    return result


def replay(log, program):
    """Compare the installed indications with the compiled Display at sample times.

    Input is only the measured flight state, raw probes and timing. Approximate
    the unsampled history with steady entry and the current row at each step.
    API data can span simulator frames. The result measures the disagreement
    with this approximation, not a temperature sensor accuracy.
    """
    trace = check(log)
    rows = [log["initial"], *trace]
    keys = ("rpm", "map_inhg", "gph", "pa_ft", "oat_c", "kias", "fpm", "flaps", "oil_f", "shaft_pct")
    values = np.asarray([[*(r[k] for k in keys), r["interval"] if i else 0., *r["native_f"]]
                         for i, r in enumerate(rows)], dtype="<f8")
    values[:, 7] *= 100.
    path = program.resolve(strict=True)
    result = subprocess.run([path], input=values.tobytes(), check=True, stdout=subprocess.PIPE, timeout=30)
    raw = np.frombuffer(result.stdout, dtype="<f8")
    if len(raw) != 5*len(rows) or not np.isfinite(raw).all():
        raise ValueError("Expected a weight and four temperatures per reading")
    model = raw.reshape(-1, 5)[1:]
    weights, expected = model[:, 0], model[:, 1:]
    if (np.any((weights < 0.) | (weights > 1.)) or np.any((expected < 900.) | (expected > 1690.))):
        raise ValueError("Invalid display replay")
    error = np.abs(expected-np.asarray([r["egt_f"] for r in trace]))
    segment = [dict(r, model=y) for r, y in zip(trace, expected) if r["phase"] in ("decrease", "lean")]
    out = dict(program_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
               weight=[round(float(f(weights)), 5) for f in (min, max)],
               indicated_difference_f=dict(zip(("median", "p95", "maximum"),
                                               np.percentile(error, [50, 95, 100]).round(3).tolist())),
               predicted=excursion(segment, "model"))
    if "weight" in trace[0]:
        out["weight_difference"] = round(float(np.max(abs(weights-[r["weight"] for r in trace]))), 5)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("first", type=Path)
    p.add_argument("second", type=Path, nargs="?")
    p.add_argument("--out", type=Path)
    p.add_argument("--program", type=Path, help="Compiled exhaust_display example for sample-time replay")
    args = p.parse_args()
    a = json.loads(args.first.read_bytes())
    result = dict(first=summarize(a))
    if args.program:
        result["first"]["replay"] = replay(a, args.program)
    if args.second:
        b = json.loads(args.second.read_bytes())
        result.update(second=summarize(b), differences=compare(a, b))
        if args.program:
            result["second"]["replay"] = replay(b, args.program)
    text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False)
    if args.out:
        with args.out.open("x", encoding="utf8") as out:
            print(text, file=out)
    else:
        print(text)


if __name__ == "__main__":
    main()
