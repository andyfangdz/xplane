"""Screen the CAFUC2 baseline SR20G6 group for limited engine comparisons.

Jing Lu, Yali Fang, Ziyi Huang, Yuan Zhang, Songhan Fan and Xuan Wu (2026),
CAFUC2, https://doi.org/10.5281/zenodo.19124264 (CC BY 4.0).
Methods: https://doi.org/10.1038/s41597-026-07733-y.
Changes: reject suspect channels, select windows and aggregate anonymously.
Read the original zip in place. Never use the injected anomaly flights.
"""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from statistics import median
from zipfile import ZipFile


SOURCE = "https://doi.org/10.5281/zenodo.19124264"
SHA256 = "24f7f05c5d87f4ad1ae728e6fb037b291e756b0630fdf4d6d44be2568f2744b9"
MEMBERS = tuple(f"CAFUC2/normal_data/SR20G6/cleaned_{i:04d}_filled.csv" for i in range(1, 31))
HEADER = ("Latitude,Longitude,AltMSL,VSpd,Pitch,Roll,LatAc,NormAc,HDG,TRK,E1 FFlow,E1 OilT,E1 RPM,"
          "E1 CHT1,E1 CHT2,E1 CHT3,E1 CHT4,E1 EGT1,E1 EGT2,E1 EGT3,E1 EGT4,AltGPS").split(",")


def flights(path):
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != SHA256:
            raise ValueError("Use the unmodified CAFUC2.zip from Zenodo 19124264")
        source.seek(0)
        with ZipFile(source) as z:
            for member in MEMBERS:
                with z.open(member) as f:
                    yield read(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))


def read(stream):
    records = csv.reader(stream)
    if next(records, None) != HEADER:
        raise ValueError("Unexpected channels, order or anomaly label")
    channels = {key: [] for key in HEADER}
    for row in records:
        if len(row) != len(HEADER):
            raise ValueError("Incomplete record")
        for name, token in zip(HEADER, row):
            v = float(token)
            if not math.isfinite(v):
                raise ValueError("Non-finite recording")
            channels[name].append(v)
    if len(channels["HDG"]) < 120:
        raise ValueError("Short flight")
    return channels


def ground(lat, lon):
    """Speed proxy over 1 s. Do not compare it to an indicated airspeed."""
    gs = []
    for i in range(1, len(lat)):
        dlat = math.radians(lat[i]-lat[i-1])
        dlon = math.radians(lon[i]-lon[i-1])
        gs.append(math.hypot(dlat, dlon*math.cos(math.radians(lat[i]))) * 6371000 * 3600/1852)
    return [gs[0], *gs]


def spans(values, count):
    start = None
    for i, value in enumerate([*values, False]):
        if value and start is None:
            start = i
        if not value and start is not None:
            if i-start >= count:
                yield start, i
            start = None


def bank_check(heading, roll, gs):
    """Coordinated-turn order-of-magnitude check only. Wind and slip are unknown."""
    observed, expected = [], []
    for i in range(2, len(gs)-2):
        rate = ((heading[i+2]-heading[i-2]+180) % 360 - 180)/4.
        bank = math.degrees(math.atan(.514444 * gs[i] * math.radians(rate) / 9.81))
        if 70 < gs[i] < 140 and 15 < abs(bank) < 45:
            observed.append(abs(roll[i]))
            expected.append(abs(bank))
    if not observed:
        return None
    return dict(samples=len(observed), observed=median(observed), expected=median(expected))


STATIC_RPM = tuple(range(900, 2201, 100))


def static_windows(r, gs):
    """Screen warm, low-speed windows independently of simulator results.

    Do not filter on expected consumption or temperature residuals.
    The recordings do not identify mixture, MAP, weight or pilot switches.
    """
    rpm, flow, oil = r["E1 RPM"], r["E1 FFlow"], r["E1 OilT"]
    windows = {}
    for t in STATIC_RPM:
        samples = (g < 4 and abs(v-t) < 50 and temp >= 140 for g, v, temp in zip(gs, rpm, oil))
        rows = []
        for a, b in spans(samples, 6):
            if max(rpm[a:b])-min(rpm[a:b]) < .1 or max(flow[a:b])-min(flow[a:b]) <= .01:
                continue
            cylinders = {}
            for name in ("EGT", "CHT"):
                temps = [median(r[f"E1 {name}{i}"][a:b]) for i in range(1, 5)]
                cylinders[name.lower()+"_f"] = sum(temps)/4
            rows.append(dict(rpm=median(rpm[a:b]), gph=median(flow[a:b]),
                             oil_f=median(oil[a:b]), **cylinders))
        if rows:
            windows[t] = rows
    return windows


def observe(r):
    gs = ground(r["Latitude"], r["Longitude"])
    n = len(gs)
    rpm, flow, alt = r["E1 RPM"], r["E1 FFlow"], r["AltMSL"]
    taxi = [v for g, f, v in zip(gs, flow, rpm) if g < 12 and 1 <= f <= 4]
    fraction = sum(a == b for a, b in zip(rpm, rpm[1:])) / (n-1)
    plausible = len(taxi) > 20 and 650 <= median(taxi) <= 1500
    quality = dict(rows=n, taxi_check=plausible, frozen=fraction,
                   turn=bank_check(r["HDG"], r["Roll"], gs), normal_ac=median(r["NormAc"]))
    events = []
    for i, _ in spans((v >= 52 for v in gs), 60):
        if i < 60:
            continue
        ground_alt = [alt[t] for t in range(i-60, i-5)
                      if gs[t] < 12 and flow[t] < 6 and 600 <= rpm[t] <= 1800]
        if (len(ground_alt) < 10 or median(alt[i+40:i+46])-median(ground_alt) <= 100
                or min(flow[i:i+20]) <= 14 or max(gs[i:i+45]) > 145):
            continue
        valid = [t for t in range(i, i+16) if gs[t] <= 70]
        speeds = [rpm[t] for t in valid]
        if len(valid) < 3 or max(speeds)-min(speeds) < .1:
            continue
        events.append(dict(rpm=median(speeds), gph=median(flow[t] for t in valid),
                           later_rpm=median(rpm[i+20:i+45]), later_gph=median(flow[i+20:i+45]),
                           field_alt=median(ground_alt)))
    parked = []
    for i, j in spans((g < 4 and 1500 <= v <= 1700 for g, v in zip(gs, rpm)), 6):
        if max(rpm[i:j])-min(rpm[i:j]) >= .1 and max(flow[i:j])-min(flow[i:j]) > .01:
            parked.append(dict(rpm=median(rpm[i:j]), gph=median(flow[i:j]),
                               oil_f=median(r["E1 OilT"][i:j])))
    return dict(quality=quality, departure=events, parked=parked, static=static_windows(r, gs))


def bounds(values):
    return dict(low=min(values), median=median(values), high=max(values))


def summarize(items):
    """Each file has the same weight, regardless of its flight duration."""
    if not items:
        raise ValueError("No baseline recordings")
    q = [x["quality"] for x in items]
    turns = [x["turn"] for x in q if x["turn"]]

    def group(key, limit, rpm=None):
        events = []
        for item in items:
            if not item["quality"]["taxi_check"] or item["quality"]["frozen"] >= limit:
                continue
            event = item[key] if rpm is None else item.get(key, {}).get(rpm)
            if event:
                events.append(event)
        if not events:
            return dict(files=0, windows=0)
        return dict(files=len(events), windows=sum(map(len, events)),
                    **{k: bounds([median(r[k] for r in entry) for entry in events])
                       for k in events[0][0]})

    return dict(source=SOURCE, sha256=SHA256, files=len(q), rows=sum(x["rows"] for x in q),
                usable=sum(x["taxi_check"] and x["frozen"] < .05 for x in q),
                failed_taxi=sum(not x["taxi_check"] for x in q),
                repeated_rpm_fraction=bounds([x["frozen"] for x in q]),
                normal_accel=bounds([x["normal_ac"] for x in q]),
                turns={k: bounds([x[k] for x in turns]) for k in ("observed", "expected")} if turns else {},
                turn_files=len(turns), turn_samples=sum(t["samples"] for t in turns),
                departure=group("departure", .05), parked=group("parked", .05),
                static={rpm: group("static", .05, rpm) for rpm in STATIC_RPM},
                sensitivity={str(lim): group("departure", lim) for lim in (.02, .10, 1.)})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip_file", type=Path)
    print(json.dumps(summarize([observe(f) for f in flights(p.parse_args().zip_file)]), indent=2))
