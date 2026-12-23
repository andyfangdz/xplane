"""Independent simulator comparisons with the five completed circuits in WPR23FA027.

Input is the public, redacted NTSB electronic devices attachment, not a file
to ship with the aircraft. Only export operating points. Do not infer flap
position, touchdown, weight, stick force or transient g from these channels.
"""
import argparse
import csv
import hashlib
import io
import itertools
import json
import math
from pathlib import Path
from statistics import median

SOURCE = "https://web.ntsb.gov/Docket/?ntsbnumber=WPR23FA027"
SHA256 = "2a1ec730240f9e6a25b457eeba7397a25270dd7fba92d734240134c61a2224c8"
HZ = 5
# Original order. Pressure altitude, ground speed, IAS and vertical speed
# mostly change once per second. Row order preserves the faster engine data.
CHANNELS = dict(pa_ft=2, gs_kt=3, kias=4, pitch=7, bank=8, rpm=9, fpm=12,
                map_inhg=22, power_pct=27, gph=29, oat_c=30,
                oil_c=23, oil_psi=28, m1_volts=26, bat1_amps=31,
                cht1_f=10, cht2_f=15, cht3_f=16, cht4_f=17, egt1_f=18, egt2_f=19, egt3_f=20, egt4_f=21)
UNITS = ["(ft)", "(kt)", "(kt)", "(Deg)", "(Deg)", "(RPM)", "(fpm)",
         "(in. Hg)", "(%)", "(GPH)", "(degC)", "(degC)", "(PSI)", "(V)", "(A)"] + ["(degF)"]*8


def decode(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Expected the unmodified redacted CSV in docket item 18")
    rows = csv.reader(io.StringIO(raw.decode("cp1252")))
    header = list(itertools.islice(rows, 11))
    if ("WPR23FA027" not in header[1][0] or "Appareo RDM-300" not in header[5][0] or
            [header[9][i] for i in CHANNELS.values()] != UNITS):
        raise ValueError("Wrong device, investigation or units")
    result = []
    for i, row in enumerate(rows):
        h, m, s = map(int, row[0].split(":"))
        if i == 0:
            start = h*3600+m*60+s
        if h*3600+m*60+s-start != (i+2)//HZ:
            raise ValueError("Unexpected second boundaries or data gap")
        sample = {k: float(row[j]) for k, j in CHANNELS.items()}
        if not all(math.isfinite(v) for v in sample.values()):
            raise ValueError("Non-finite recorder value")
        result.append(dict(t=i/HZ, **sample))
    return result


def circuits(rows):
    """Find sustained speed crossings bracketed by slow taxi. Omit incomplete legs."""
    for high, group in itertools.groupby(range(len(rows)), lambda i: rows[i]["kias"] >= 52):
        if not high:
            continue
        indexes = list(group)
        if len(indexes) < HZ*60:
            continue
        a, b = indexes[0], indexes[-1]
        taxi = (rows[max(0, a-90*HZ):a], rows[b+1:b+1+90*HZ])
        if all(sum(r["gs_kt"] < 15 for r in phase) >= 10*HZ for phase in taxi):
            yield rows[a-5:b+1+10*HZ], rows[a]["t"], rows[b]["t"]


def window(rows):
    """One median per leg. Sample count is coverage only, never replication."""
    if len(rows) < 5:
        return None
    fields = set.intersection(*(set(r) for r in rows)) & CHANNELS.keys()
    return {"samples": len(rows), **{k: round(median(r[k] for r in rows), 3) for k in sorted(fields)}}


def measures(rows, start=None, end=None):
    """Compare by speed and phase. A boundary at 52 KIAS is not a wheel event."""
    out = {}
    if start is not None:
        out["departure"] = window([r for r in rows if 0 <= r["t"]-start <= 16 and 52 <= r["kias"] <= 70])
    if end is not None:
        out["final"] = window([r for r in rows if 7 <= end-r["t"] <= 45
                               and 75 <= r["kias"] <= 85 and -800 <= r["fpm"] <= -160])
        out["rollout"] = window([r for r in rows if -10 <= end-r["t"] <= 10 and 45 <= r["gs_kt"] <= 65])
    if start is not None and end is not None:
        out["climb"] = window([r for r in rows if 15 <= r["t"]-start <= 60
                               and 90 <= r["kias"] <= 105 and r["fpm"] > 300])
        out["pattern"] = window([r for r in rows if start+75 <= r["t"] <= end-60
                                 and 100 <= r["kias"] <= 115 and abs(r["bank"]) <= 10
                                 and abs(r["fpm"]) <= 300 and 16 <= r["map_inhg"] <= 22])
    return out


def warmup(samples):
    """Stationary points relative to the first observed 500 RPM crossing."""
    points = {}
    origin = next((s["t"] for s in samples if s["rpm"] >= 500), None)
    if origin is None or not any(s["t"] < origin and s["rpm"] < 5. for s in samples):
        raise ValueError("No start from rest")
    keys = ("rpm", "oat_c", "oil_c", "oil_psi", "m1_volts", "bat1_amps", "map_inhg", "gph",
            "cht1_f", "cht2_f", "cht3_f", "cht4_f", "egt1_f", "egt2_f", "egt3_f", "egt4_f")
    for seconds in (30, 60, 90, 120):
        rows = [s for s in samples if abs(s["t"]-origin-seconds) <= 3.]
        if (len(rows) < 9 or rows[-1]["t"]-rows[0]["t"] < 5.
                or any(not 0 < b["t"]-a["t"] < .65 for a, b in zip(rows, rows[1:]))
                or any(not (0 <= s["gs_kt"] < 1 and 1450 <= s["rpm"] <= 1750
                            and all(math.isfinite(s[k]) for k in keys)) for s in rows)):
            raise ValueError(f"Incomplete or unsteady comparison at {seconds} seconds")
        points[seconds] = window([{k: r[k] for k in keys} for r in rows])
    return dict(threshold_s=origin, windows=points)


def warm_holds(samples, legs):
    """Longest warm hold preceding each completed circuit. No data from the last segment."""
    holds = []
    previous = -1
    for n, leg in enumerate(legs, 1):
        def qualifies(r):
            return (0 <= r["gs_kt"] < 4 and 1500 <= r["rpm"] <= 1700 and r["oil_c"] >= 70)
        interval = (r for r in samples if previous < r["t"] < leg["start_s"])
        rows = max((list(g) for good, g in itertools.groupby(interval, qualifies) if good),
                   key=len, default=[])
        previous = leg["end_s"]
        if len(rows) >= 6*HZ:
            holds.append(dict(circuit=n, start_s=rows[0]["t"], **window(rows)))
    return holds


def hot_windows(samples, mixture):
    """Use eight seconds at each setting. Discard mixture and throttle transients."""
    expected = [("warmup", 1.)]
    if mixture:
        expected.extend((f"thermal_{i}", f) for i, f in enumerate((1., .9, .8, .7, .6, 1.)))
    phases = [(name, list(group)) for name, group in itertools.groupby(samples, lambda s: s["phase"])
              if name == "warmup" or name.startswith("thermal_")]
    if [p[0] for p in phases] != [p[0] for p in expected]:
        raise ValueError("Missing or repeated hot hold")
    results = []
    previous = None
    for (name, rows), (_, fraction) in zip(phases, expected):
        for s in rows:
            if previous and not 0 < s["t"]-previous["t"] < .65:
                raise ValueError("Gap in hot hold")
            if (not abs(s["mixture"]-fraction) < .01 or not 0 <= s["gs_kt"] < 1
                    or not 1400 < s["rpm"] < 1800 or not abs(s["oat_c"]-20) <= 1.5):
                raise ValueError("Unexpected hot hold conditions")
            previous = s
        if name == "warmup":
            first = next((r for r in rows if r["t"] >= rows[-1]["t"]-10.6 and r["oil_c"] >= 79.), None)
            if not first or rows[-1]["t"]-first["t"] < 10 or any(
                    r["oil_c"] < 79 for r in rows if r["t"] >= first["t"]):
                raise ValueError("Oil never settled at comparison temperature")
        elif not 19.35 <= rows[-1]["t"]-rows[0]["t"] <= 20.65:
            raise ValueError("Incorrect mixture hold duration")
        tail = [s for s in rows if rows[-1]["t"]-s["t"] <= 8]
        if (rows[-1]["t"]-tail[0]["t"] < 7.35
                or any(not 1500 <= s["rpm"] <= 1700 or not s["oil_c"] >= 70
                       or any(not math.isfinite(s[k]) for k in CHANNELS if k in s) for s in tail)):
            raise ValueError("Unstable hot comparison")
        results.append(dict(phase=name, mixture=fraction, **window(tail)))
    return results


def simulated_warmup(card):
    if (not card.get("warmup") or card["rich_crank"] or card["idle_ratio"] is not None
            or card["version"] < 137 or card["status"] != "diagnostic_only" or card["restore_errors"]
            or not card["starter_seen"] or card["acf"] != card["request"]["data"]["aircraft"]["path"]):
        raise ValueError("Expected an isolated and restored thermal run")
    trace = card["trace"]
    if card["warm_restart"]:
        stop = card.get("warm_stopped")
        if (not stop or stop not in trace or stop["phase"] != "warm_stopped" or stop["rpm"] >= 5
                or stop["running"] or not stop["oil_f"] > 100 or not stop["parked"]
                or not any(r["phase"] == "warm_idle" and r["running"] for r in trace[:trace.index(stop)])):
            raise ValueError("No verified shutdown before the warm restart")
        trace = trace[trace.index(stop):]
    samples = []
    for row in trace:
        warm = row["phase"] == "warmup"
        measuring = warm or row["phase"].startswith("thermal_")
        if measuring and (any(not row[k] for k in ("active", "running", "coupled", "avionics"))
                or row["generators"] != [1, 1] or row["paused"] or row["starter"] or row["pump"]
                or (warm and row["mixture"] < .99) or row["applied"] < .97 or not row["drift_m"] < .5):
            raise ValueError("Lost warm-up conditions")
        # 1.37 has the native indicator times gallery fill and supply.
        # At the four windows both factors have reached one. Read the actual
        # EIS channel on 1.38, keeping the simulator's indication separately.
        psi = row["oil_psi"]
        if card["version"] >= 138 and measuring:
            psi = row.get("eis_oil_psi", -1)
            if not 25 <= psi <= 115 or not abs(psi-row.get("pump_oil_psi", -1)) < 2:
                raise ValueError("Lost EIS oil pressure")
        samples.append(dict(row, t=row["time"], gs_kt=row["groundspeed"]*3600/1852,
                            oil_c=(row["oil_f"]-32.)/1.8, oil_psi=psi))
    if not any(s["phase"] == "warmup" for s in samples):
        raise ValueError("Missing thermal measurement")
    result = dict(aircraft=card["acf"], version=card["version"], warm_restart=card["warm_restart"],
                  pressure_source="EIS" if card["version"] >= 138 else "native", **warmup(samples))
    if card.get("hot_hold"):
        if not card["warm_restart"] or not card.get("hot_reached"):
            raise ValueError("Did not reach the requested hot condition")
        result["hot"] = hot_windows(samples, card["hot_mixture"])
    elif card.get("hot_mixture") or any(r["phase"].startswith("thermal_") for r in samples):
        raise ValueError("Unrequested hot mixture sweep")
    return result


def roll_change(samples, *, hz=HZ):
    """Largest RPM drop during a continuing rise in manifold pressure.

    The first rounded 24 inches supplies a common time origin. Stop looking
    for a dip when high RPM first appears. The test cannot infer the pilot's
    lever input or separate a propeller response from an engine response.
    Keep native 5 Hz for RDM and 1 Hz for GIFD. Do not upsample either.
    """
    if type(hz) is not int or hz not in (1, HZ):
        raise ValueError("Unsupported recorder rate")
    if (len(samples) < 3*hz or not all(math.isfinite(r[k]) for r in samples
                                       for k in ("t", "rpm", "gs_kt", "map_inhg"))
            or any(not 1/hz-.001 < y["t"]-x["t"] < 1/hz+.001 for x, y in zip(samples, samples[1:]))):
        raise ValueError(f"Inadequate {hz} Hz coverage for rolling power")
    mp = [math.floor(r["map_inhg"]+.5) for r in samples]

    def index(values, predicate, start=0):
        try:
            return next(i for i in range(start, len(values)) if predicate(values[i]))
        except StopIteration:
            raise ValueError("Missing crossing in rolling power sequence") from None

    if mp[0] >= 20 or samples[0]["rpm"] > 2200:
        raise ValueError("Missing partial power entry")
    start = index(mp, lambda p: p >= 20)
    zero = index(mp, lambda p: p >= 24, start)
    high = index(mp, lambda p: p >= 28, zero)
    fast = index(samples, lambda r: r["rpm"] >= 2640, zero)
    if (any(p < 23 for p in mp[zero:fast+1]) or high-zero > 5*hz or fast-zero > 14*hz
            or len(samples)-fast < 2):
        raise ValueError("Missing continued advance")
    best = (0., zero, zero)
    for i in range(zero, min(zero+4*hz+1, fast)):
        if samples[i]["rpm"] < 2400:
            continue
        for j in range(i+1, min(fast, i+2*hz+1)):
            delta = samples[i]["rpm"]-samples[j]["rpm"]
            if delta > best[0] and min(mp[i:j+1]) >= mp[i]-1 and mp[j] >= mp[i]:
                best = delta, i, j
    dip, i, j = best
    return dict(start_s=samples[zero]["t"], gs_kt=samples[zero]["gs_kt"],
                start_rpm=samples[zero]["rpm"], rise_s=(high-start)/hz,
                to_high_s=(fast-zero)/hz, dip=dip, fall_s=(j-i)/hz,
                peak_rpm=samples[i]["rpm"] if dip else None, peak_inhg=mp[i] if dip else None,
                low_rpm=samples[j]["rpm"] if dip else None, low_inhg=mp[j] if dip else None)


def roll_reference(samples):
    """The last 20 s leading to each accepted circuit, ending at 52 KIAS."""
    result = []
    for _, t, _ in circuits(samples):
        a = round(t*HZ)
        result.append(roll_change(samples[a-20*HZ:a+1]))
    return result


def reference(path):
    samples = decode(path)
    legs = [dict(start_s=a, end_s=b, **measures(rows, a, b)) for rows, a, b in circuits(samples)]
    if len(legs) != 5:
        raise ValueError("Expected five completed circuits before the last segment")
    return dict(source=SOURCE, item=18, sha256=SHA256, rows=len(samples), complete=legs, warmup=warmup(samples),
                warm_holds=warm_holds(samples, legs), rolling_power=roll_reference(samples))


def simulated(kind, card):
    """Only descriptive. Use runway_gate separately for rollout and contact."""
    if (card["status"] != "within_tolerance_pending_log_review" or card["restore_errors"]
            or card.get("screen") or card.get("envelope") or card.get("pilot_variant")
            or card["pilot_profile"] != "later"
            or card["request"]["data"]["aircraft"]["path"] != card["acf"]
            or kind not in ("landing", "takeoff")):
        raise ValueError("Expected a normal-speed, restored runway card")
    takeoff = kind == "takeoff"
    trace = card["trace"]
    if not trace or any(not 0 < r["time"]-p["time"] <= .18 for p, r in zip(trace, trace[1:])):
        raise ValueError("Missing or discontinuous simulator trace")
    # Take the first observed state per 0.2-second bin. Avoid weighting sections
    # where the external polling loop happened to run faster.
    samples = []
    for _, bucket in itertools.groupby(trace, lambda r: int((r["time"]-trace[0]["time"])*HZ)):
        s = next(bucket)
        row = {k: s[k] for k in CHANNELS if k in s}
        row.update(t=s["time"], gs_kt=s["groundspeed"]*3600/1852, gph=s["fuel_kg_s"]*600/.45359237)
        if not all(math.isfinite(x) for x in row.values()):
            raise ValueError("Non-finite simulation value")
        samples.append(row)
    high = [r["t"] for r in samples if r["kias"] >= 52]
    if not high or (samples[0]["kias"] >= 52 if takeoff else samples[-1]["kias"] >= 52):
        raise ValueError("Missing speed crossing")
    result = measures(samples, start=high[0]) if takeoff else measures(samples, end=high[-1])
    if any(w is None for w in result.values()):
        raise ValueError("Not enough coverage for comparison")
    return dict(aircraft=card["acf"], version=card["version"], field=card.get("field", "KCDW"),
                weight_lb=card["weight_lb"] if takeoff else 3150, flaps_pct=50 if takeoff else card["flaps_pct"],
                **result)


def comparison(path, flights):
    result = reference(path)
    sims = result["simulator"] = []
    seen = set()
    for f in flights:
        raw = f.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in seen:
            raise ValueError("Duplicate simulator recording")
        seen.add(digest)
        card = json.loads(raw)
        data = simulated_warmup(card) if f.stem == "start" else simulated(f.stem, card)
        sims.append(dict(sha256=digest, name=f.parent.name, **data))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attachment", type=Path)
    parser.add_argument("flights", nargs="*", type=Path, help="Normal takeoff.json, landing.json or thermal start.json")
    args = parser.parse_args()
    print(json.dumps(comparison(args.attachment, args.flights), indent=2, allow_nan=False))
