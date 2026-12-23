"""Read local, unmodified Garmin GIFD SR20 CSVs and ZIPs, without extracting.

This is an offline recorder comparison. Keep the input and output private.
No paths, aircraft identifiers, position, absolute time, avionics identifiers
or individual traces are included in the summary. Device numbers refer to
distinct recorded system IDs, independent of folder or archive membership.
"""
import argparse
from collections import Counter, defaultdict
import datetime as dt
from functools import lru_cache
import hashlib
import io
import itertools
import json
import math
from pathlib import Path, PurePosixPath
import re
from statistics import median, quantiles
from zipfile import ZipFile

from reference_circuits import roll_change
import cylinder_response


# Scope is the observed 80-column GIFD layout. Validate the used units
# independently of column position. Do not treat EGT 5/6 as cylinders.
COLUMNS = {
    "Lcl Date": ("date", "#yyy-mm-dd"), "Lcl Time": ("clock", "hh:mm:ss"),
    "UTCOfst": ("offset", "hh:mm"), "GPSfix": ("fix", "enum"),
    "AltInd": ("ind_ft", "ft"), "BaroA": ("baro", "inch"),
    "OAT": ("oat_c", "deg C"), "IAS": ("kias", "kt"), "TAS": ("ktas", "kt"),
    "GndSpd": ("gs_kt", "kt"), "VSpd": ("fpm", "fpm"),
    "Pitch": ("pitch", "deg"), "Roll": ("bank", "deg"),
    "volt1": ("v1", "volts"), "volt2": ("v2", "volts"),
    "amp1": ("amps", "amps"), "E1 FFlow": ("gph", "gph"),
    "E1 OilT": ("oil_f", "deg F"), "E1 OilP": ("oil_psi", "psi"),
    "E1 MAP": ("map_inhg", "Hg"), "E1 RPM": ("rpm", "rpm"),
    **{f"E1 {k}{i}": (f"{k.lower()}{i}_f", "deg F")
       for i in (1, 2, 3, 4) for k in ("CHT", "EGT")},
}
MAX_CSV = 64 << 20
MAX_NESTED = 128 << 20


def archive(z, counts, depth=0):
    for item in z.infolist():
        name = PurePosixPath(item.filename)
        if item.is_dir() or "__MACOSX" in name.parts or name.name.startswith("._"):
            continue
        suffix = name.suffix.lower()
        if suffix == ".csv":
            if item.file_size > MAX_CSV:
                raise ValueError("CSV too large")
            yield z.read(item)
        elif suffix == ".zip":
            if item.file_size > MAX_NESTED or depth:
                raise ValueError("Unsupported nested archive")
            with ZipFile(io.BytesIO(z.read(item))) as nested:
                yield from archive(nested, counts, depth+1)
        else:
            counts["other_members"] += 1


def sources(root, counts):
    """An explicitly selected, local folder of records for one collection."""
    if root.is_symlink() or root.absolute() != root.resolve() or not root.is_dir():
        raise ValueError("Select a local recorder folder")
    for path in sorted(root.iterdir()):
        if path.is_symlink() or path.absolute() != path.resolve() or not path.is_file():
            raise ValueError("Expected only regular files")
        if path.suffix.lower() == ".csv":
            if path.stat().st_size > MAX_CSV:
                raise ValueError("CSV too large")
            yield path.read_bytes()
        elif path.suffix.lower() == ".zip":
            with ZipFile(path) as z:
                yield from archive(z, counts)


def header(raw, *, extra=None):
    info, units, names, data = raw.removeprefix(b"\xef\xbb\xbf").split(b"\n", 3)
    pairs = dict(re.findall(r'(\w+)\s*=\s*"?([^",]+)', info.decode("utf-8-sig").strip()))
    if (not info.startswith(b"#airframe_info,")
            or pairs.get("Product") != "GIFD" or pairs.get("log_version") != "1.03"
            or pairs.get("log_content_version") != "1.02" or pairs.get("airframe_name") != "Cirrus SR20"
            or not pairs.get("system_id")):
        raise ValueError("Unsupported recorder header")
    names = [s.strip() for s in names.decode("ascii").split(",")]
    units = [s.strip() for s in units.decode("ascii").split(",")]
    columns = {**COLUMNS, **(extra or {})}
    if (len(names) != 80 or len(units) != len(names)
            or any(names.count(k) != 1 or units[names.index(k)] != unit
                   for k, (_, unit) in columns.items())):
        raise ValueError("Unexpected recorder columns or units")
    return pairs["system_id"], pairs.get("mode"), {k: names.index(s) for s, (k, _) in columns.items()}, data


@lru_cache(maxsize=256)
def midnight(day, offset):
    if not re.fullmatch(rb"\d{4}-\d\d-\d\d", day) or not re.fullmatch(rb"[+-]\d\d:\d\d", offset):
        raise ValueError("Missing clock")
    hours, minutes = int(offset[1:3]), int(offset[4:])
    if hours > 14 or minutes > 59:
        raise ValueError("Invalid UTC offset")
    date = dt.date.fromisoformat(day.decode("ascii"))
    return date.toordinal()*86400-(1 if offset[0:1] == b"+" else -1)*(hours*3600+minutes*60)


def timestamp(row, index):
    time = row[index["clock"]].strip()
    if not re.fullmatch(rb"\d\d:\d\d:\d\d", time):
        raise ValueError("Invalid clock")
    h, m, s = int(time[:2]), int(time[3:5]), int(time[6:])
    if h > 23 or m > 59 or s > 59:
        raise ValueError("Invalid clock")
    return midnight(row[index["date"]].strip(), row[index["offset"]].strip()) + h*3600 + m*60 + s


class Seconds:
    """Deduplicate overlapping exports of a device, keeping the first observation."""
    def __init__(self):
        self.days = defaultdict(lambda: bytearray(10800))

    def add(self, stamp):
        day, second = divmod(stamp, 86400)
        seen = self.days[day]
        slot, bit = divmod(second, 8)
        if seen[slot] & (1 << bit):
            return False
        seen[slot] |= 1 << bit
        return True


def value(token):
    try:
        v = float(token)
    except ValueError:
        return math.nan
    return v if math.isfinite(v) else math.nan


def decode(body, index, seen, counts):
    labels = [(k, index[k]) for k in ("roll_mode", "pitch_mode", "nav_source") if k in index]
    channels = [(k, i) for k, i in index.items()
                if k not in {"date", "clock", "offset", "fix", "roll_mode", "pitch_mode", "nav_source"}]
    prev = None
    for line in body.splitlines(keepends=True):
        counts["rows"] += 1
        row = line.split(b",")
        if len(row) != 80 or not line.endswith(b"\n"):
            counts["incomplete"] += 1
            prev = None
            continue
        if row[index["fix"]].strip() not in (b"3D", b"3DDiff"):
            counts["no_3d"] += 1
            prev = None
            continue
        try:
            stamp = timestamp(row, index)
        except ValueError:
            counts["no_time"] += 1
            prev = None
            continue
        if not seen.add(stamp):
            counts["overlap"] += 1
            prev = None
            continue
        sample = {k: value(row[i]) for k, i in channels}
        for key, column in labels:
            name = row[column].strip()
            sample[key] = name.decode("ascii") if re.fullmatch(rb"[A-Za-z0-9_+./-]{1,12}", name) else ""
        if sample["rpm"] > 2200 and sample["map_inhg"] >= 20 and sample["gph"] <= 0:
            counts["nonpositive_flow_at_power"] += 1
        if sample["rpm"] > 500 and not 0 < sample["gph"] < 30:
            # A zero reading can reflect a fuel cut or instrumentation. Keep
            # other channels, but do not use it as evidence of a fuel schedule.
            sample["gph"] = math.nan
        sample["t"] = stamp
        # Pressure altitude, using the indicated altitude and altimeter setting.
        b = sample.pop("baro")
        h = sample.pop("ind_ft")
        sample["pa_ft"] = h+145442.2*(1-(b/29.92126)**.190263) if 27 <= b <= 32 else math.nan
        if prev is not None and stamp != prev+1:
            counts["clock_breaks"] += 1
        sample["new_run"] = prev is None or stamp != prev+1
        prev = stamp
        counts["seconds"] += 1
        yield sample


def continuous(rows):
    """A missing observation, clock jump or repeated time ends the interval."""
    start = 0
    for i, row in enumerate(rows):
        if i and row["new_run"]:
            yield rows[start:i]
            start = i
    if start < len(rows):
        yield rows[start:]


def point(rows):
    """Use complete channels only. Require all four cylinder values for extrema."""
    out = {key: median(r[key] for r in rows) for key in rows[0]
           if key not in ("t", "new_run") and all(math.isfinite(r[key]) for r in rows)}
    for sensor in ("cht", "egt"):
        keys = [f"{sensor}{i}_f" for i in range(1, 5)]
        if all(k in out for k in keys):
            out[sensor+"_max_f"] = median(max(r[k] for k in keys) for r in rows)
            out[sensor+"_spread_f"] = median(max(r[k] for k in keys)-min(r[k] for k in keys) for r in rows)
    return out


def advance(rows):
    """Use measured seconds and the same pressure and RPM crossings as the RDM."""
    change = roll_change(rows, hz=1)
    result = {k: change[k] for k in ("gs_kt", "start_rpm", "rise_s", "to_high_s", "dip", "fall_s")}
    for speed in (1800, 2200, 2400, 2640):
        if rows[0]["rpm"] >= speed:
            continue
        crossing = next(r for r in rows if r["rpm"] >= speed)
        if 0 < crossing["gph"] < 30:
            result[f"flow_{speed}"] = crossing["gph"]
    return result


def departure_change(before, after):
    """Subtract the early roll attitude to reduce a fixed indication offset."""
    early = [r["pitch"] for r in before if 20 <= r["gs_kt"] <= 40]
    later = [r["pitch"] for r in after if 52 <= r["kias"] <= 70]
    if len(early) < 3 or len(later) < 3 or not all(math.isfinite(x) for x in early+later):
        return None
    return dict(early_deg=median(early), later_deg=median(later),
                change_deg=median(later)-median(early))


def approach_hold(rows):
    """Longest contiguous interval near the simulator's full-flap entry."""
    def accepts(r):
        return (76 <= r["kias"] <= 80 and -490 <= r["fpm"] <= -350 and abs(r["bank"]) <= 5
                and abs(r["gs_kt"]-r["kias"]) <= 6 and math.isfinite(r["pitch"]))

    best = max((list(group) for use, group in itertools.groupby(rows, accepts) if use),
               key=len, default=[])
    return best if len(best) >= 4 else []


def approach(rows):
    hold = approach_hold(rows)
    return point(hold) if hold else None


def arrival(rows, i):
    """Descending airspeed crossing followed by low groundspeed."""
    return (i >= 45 and i+60 < len(rows) and rows[i-1]["kias"] >= 52 > rows[i]["kias"]
            and -500 <= rows[i]["pa_ft"] <= 1500
            and sum(0 <= x["gs_kt"] <= 15 for x in rows[i:i+61]) >= 10)


def landing_change(stable, rollout):
    """Compare approach pitch with the first 20–40 kt roll after this crossing.

    Require three consecutive one-second readings before slowing below 20 kt.
    Avoid mixing a later taxi movement or a touch-and-go with the arrival.
    Braking, gear compression and slope can still affect the reference.
    """
    if not stable or not math.isfinite(stable.get("pitch", math.nan)):
        return None
    first = next((i for i, x in enumerate(rollout) if x["gs_kt"] <= 40), None)
    if first is None:
        return None
    roll = list(itertools.takewhile(lambda x: 20 <= x["gs_kt"] <= 40, rollout[first:]))
    if (len(roll) < 3 or roll[-1]["gs_kt"] >= roll[0]["gs_kt"]
            or not all(math.isfinite(x["pitch"]) for x in roll)):
        return None
    pitch = median(x["pitch"] for x in roll)
    return dict(approach_deg=stable["pitch"], rollout_deg=pitch, change_deg=stable["pitch"]-pitch)


def match_distance(measured, case, rpm):
    ds = abs(measured["gs_kt"]-case["gs_kt"])/3
    dt = abs(measured["rise_s"]-case["rise_s"])
    dr = abs(measured["start_rpm"]-case["start_rpm"])/150 if rpm else 0.
    return ds*ds+dt*dt+dr*dr if max(ds, dt, dr) <= 1 else math.inf


def matched(measured, templates, *, rpm=False):
    """Assign each advance to at most one simulation by pressure rise and speed.

    The additional RPM restriction is a sensitivity check. Neither method
    uses the dip, the time to 2640 RPM or any subsequent observation to choose
    the closest eligible template.
    """
    choices = []
    for n, case in enumerate(templates):
        distance = match_distance(measured, case, rpm)
        if math.isfinite(distance):
            choices.append((distance, n))
    if not choices:
        return None
    _, index = min(choices)
    case = templates[index]
    return dict(measured_dip=measured["dip"], simulator_dip=case["dip"],
                dip_error=case["dip"]-measured["dip"], gs_error=case["gs_kt"]-measured["gs_kt"],
                rise_error=case["rise_s"]-measured["rise_s"],
                entry_error=case["start_rpm"]-measured["start_rpm"],
                high_time_error=case["to_high_s"]-measured["to_high_s"])


def dwell_comparison(measured, pairs, *, rpm=False):
    """Both members of one input pair must match the same departure."""
    if not pairs:
        return None
    distance, index = min((sum(match_distance(measured, c, rpm) for c in pair), i)
                          for i, pair in enumerate(pairs))
    if not math.isfinite(distance):
        return None
    continuous, held = pairs[index]
    result = {}
    for key in ("dip", "to_high_s"):
        a, b = continuous[key]-measured[key], held[key]-measured[key]
        result.update({f"recorded_{key}": measured[key],
                       f"continuous_{key}": continuous[key], f"held_{key}": held[key],
                       f"continuous_error_{key}": a, f"held_error_{key}": b,
                       f"absolute_error_change_{key}": abs(b)-abs(a)})
    return result


def events(rows, counts, templates=(), pairs=()):
    """One-second speed crossings, never wheel contacts."""
    for i in range(1, len(rows)):
        r = rows[i]
        if rows[i-1]["kias"] < 52 <= r["kias"] and i >= 20 and i+15 < len(rows):
            before, after = rows[i-20:i+1], rows[i:i+16]
            if (not any(0 <= x["gs_kt"] <= 15 for x in before)
                    or not any(x["kias"] >= 70 for x in after)
                    or not 2450 <= r["rpm"] <= 2850 or not -500 <= r["pa_ft"] <= 1500):
                continue
            counts["departures"] += 1
            local = -500 <= r["pa_ft"] <= 500 and 17 <= r["oat_c"] <= 27
            departure = list(itertools.takewhile(lambda x: 52 <= x["kias"] <= 70, after))
            if len(departure) >= 3:
                observed = point(departure)
                yield "departure", observed
                if local:
                    yield "departure_22", observed
                    delta = departure_change(before, departure)
                    if delta:
                        yield "pitch_22", delta
            try:
                result = advance(before)
            except ValueError:
                counts["unmatched_advance"] += 1
            else:
                yield "advance", result
                if local and 3 <= result["rise_s"] <= 6 and 0 <= result["gs_kt"] <= 20:
                    yield "advance_22", result
                    for name, rpm in (("paired", False), ("paired_rpm", True)):
                        comparison = matched(result, templates, rpm=rpm)
                        if comparison:
                            yield name, comparison
                        sensitivity = dwell_comparison(result, pairs, rpm=rpm)
                        if sensitivity:
                            yield ("dwell_rpm" if rpm else "dwell"), sensitivity
        if arrival(rows, i):
            counts["arrivals"] += 1
            final = [x for x in rows[i-45:i-6] if 75 <= x["kias"] <= 85 and -800 <= x["fpm"] <= -160
                     and abs(x["bank"]) <= 10]
            if len(final) >= 5:
                observed = point(final)
                yield "final", observed
                if -500 <= r["pa_ft"] <= 500 and 17 <= r["oat_c"] <= 27:
                    yield "final_22", observed
                    stable = approach(rows[i-45:i-6])
                    if stable:
                        yield "approach_22", stable
                        relative = landing_change(stable, rows[i:i+21])
                        if relative:
                            yield "landing_pitch_22", relative


def phase(r):
    if not 3 < r["map_inhg"] < 33 or not 400 < r["rpm"] < 3000:
        return
    if -500 <= r["pa_ft"] <= 1500 and 0 <= r["gs_kt"] < 4 and r["kias"] < 20 and 158 <= r["oil_f"] <= 245:
        if 650 <= r["rpm"] <= 800:
            return "warm_idle"
        if 1500 <= r["rpm"] <= 1700:
            return "warm_hold"
    if not abs(r["bank"]) <= 10:
        return
    if (500 <= r["pa_ft"] <= 2500 and 90 <= r["kias"] <= 105 and r["fpm"] > 300
            and 26 <= r["map_inhg"] <= 31 and r["rpm"] >= 2600):
        return "climb"
    if abs(r["fpm"]) <= 150 and 110 <= r["kias"] <= 160 and 2450 <= r["rpm"] <= 2550:
        if 5500 <= r["pa_ft"] <= 6500 and 21.8 <= r["map_inhg"] <= 22.8:
            return "cruise_6000"
        if 2500 <= r["pa_ft"] <= 4500 and 21.8 <= r["map_inhg"] <= 22.8:
            return "cruise_lower"


def holds(rows):
    """Only the longest continuous hold in each band per recording."""
    longest = {}
    for run in continuous(rows):
        for label, group in itertools.groupby(run, phase):
            if label:
                hold = list(group)
                if len(hold) > len(longest.get(label, ())):
                    longest[label] = hold
    for label, hold in longest.items():
        if len(hold) >= (15 if label.startswith("cruise") else 6):
            yield label, point(hold)


def describe(values):
    if not values or not all(math.isfinite(v) for v in values):
        raise ValueError("No finite measurements")
    result = dict(n=len(values), median=round(median(values), 3))
    if len(values) >= 5:
        q1, _, q3 = quantiles(values, n=4, method="inclusive")
        result.update(q1=round(q1, 3), q3=round(q3, 3))
    return result


def simulated(card):
    """Sample the verified rolling test at 25 alignments of a 1 Hz recorder.

    Five validated 5 Hz grids, each decimated with five offsets, cover one
    second in 40 ms increments. Report a single median per test. Offset
    counts measure sensitivity to sample timing, never flight count.
    """
    import rolling_power as rp

    if card["status"] != "diagnostic_only" or rp.score(card) != card["result"]:
        raise ValueError("Rolling exercise replay failed")
    rows = card["trace"]
    values = []
    for i in range(5):
        grid = rp.grid(rows, i*.04)
        n = 0
        for sample in grid:
            while rows[n+1]["time"] < sample["t"]:
                n += 1
            left, right = rows[n:n+2]
            f = (sample["t"]-left["time"])/(right["time"]-left["time"])
            sample["gph"] = left["gph"]*(1-f)+right["gph"]*f
        for offset in range(5):
            interval = grid[offset::5]
            try:
                values.append(advance(interval))
            except ValueError:
                # A late crossing may lack a full post-threshold second.
                continue
    if not values:
        raise ValueError("No qualifying 1 Hz subsample")
    fields = sorted(set.intersection(*(set(record) for record in values)))
    return dict(offsets=len(values), data={k: describe([r[k] for r in values]) for k in fields},
                dip_range=[round(fn(r["dip"] for r in values), 3) for fn in (min, max)])


def dwell_pairs(cards):
    """Group like-for-like continuous and paused inputs from one build."""
    groups = defaultdict(dict)
    identity = None
    for card in cards:
        build = tuple(card[k] for k in ("version", "acf", "script_sha256", "takeoff_sha256"))
        if identity is not None and build != identity:
            raise ValueError("Mixed build or pilot in detent comparison")
        identity = build
        key = tuple(card[k] for k in ("weight_lb", "ramp_s", "start_kt"))
        hold = card["detent_hold_s"]
        if hold not in (0, 2) or hold in groups[key]:
            raise ValueError("Invalid or duplicate detent exercise")
        run = simulated(card)
        if run["offsets"] != 25:
            raise ValueError("Incomplete sampling in detent comparison")
        groups[key][hold] = {k: q["median"] for k, q in run["data"].items()}
    if any(set(group) != {0, 2} for group in groups.values()):
        raise ValueError("Missing continuous or paused exercise")
    return [[groups[key][hold] for hold in (0, 2)] for key in sorted(groups)]


def recordings(roots, counts, statistics, tally, *, extra=None):
    """Return one deduplicated file at a time. Keep identifiers internal."""
    unique = set()
    devices = {}
    seen = defaultdict(Seconds)
    for collection, root in enumerate(roots, 1):
        for raw in sources(root, counts):
            counts["csv"] += 1
            if not raw:
                counts["empty"] += 1
                continue
            device, mode, index, data = header(raw, extra=extra)
            key = devices.setdefault(device, len(devices)+1)
            tally[collection][key] += 1
            if mode != "NORMAL":
                counts["non_normal"] += 1
                continue
            signature = hashlib.sha256(raw).digest()
            if signature in unique:
                counts["duplicate_files"] += 1
                continue
            unique.add(signature)
            stats = statistics[key]
            stats["normal_files"] += 1
            rows = list(decode(data, index, seen[key], stats))
            if not rows:
                continue
            stats["files_with_time"] += 1
            yield key, rows


def aggregate(roots, windows, *, extra=None):
    """Take medians within a file before comparing across files."""
    counts = Counter()
    statistics = defaultdict(Counter)
    grouped = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    tally = defaultdict(Counter)
    for key, rows in recordings(roots, counts, statistics, tally, extra=extra):
        stats = statistics[key]
        phases = defaultdict(list)
        for label, data in windows(rows, stats):
            phases[label].append(data)
        for label, points in phases.items():
            stats[label+"_windows"] += len(points)
            for field in sorted(set().union(*(p.keys() for p in points))):
                values = [p[field] for p in points if field in p]
                grouped[key][label][field].append(median(values))
    if not statistics:
        raise ValueError("No usable recorder files")
    report = {}
    for key, stats in statistics.items():
        report[key] = dict(counts=dict(stats),
                           phases={label: {field: describe(v) for field, v in groups.items()}
                                   for label, groups in sorted(grouped[key].items())})
    return dict(counts=dict(counts), records_by_folder_and_device=dict(tally), devices=report)


def analyze(roots, rolling=(), pairs=(), cylinder_ratios=()):
    templates = [{k: q["median"] for k, q in run["data"].items()} for run in rolling]

    def windows(rows, stats):
        for run in continuous(rows):
            yield from events(run, stats, templates, pairs)
        for label, data in holds(rows):
            if cylinder_ratios:
                data.update(cylinder_response.operating_point(data, cylinder_ratios))
            yield label, data

    return dict(aggregate(roots, windows), simulator=list(rolling),
                detent_pairs=list(pairs), cylinder_ratios=list(cylinder_ratios))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+", help="Local folders containing CSV or ZIP files")
    parser.add_argument("--rolling", type=Path, action="append", default=[], help="Simulator rolling.json")
    parser.add_argument("--detent", type=Path, action="append", default=[],
                        help="Pass both rolling.json traces for each input pair")
    parser.add_argument("--cylinder-reference", type=Path, help="Simulator start.json from a hot hold")
    args = parser.parse_args()
    cards = [json.loads(p.read_bytes()) for p in args.rolling]
    if any(card.get("detent_hold_s", 0) != 0 for card in cards):
        parser.error("Pass paused inputs to --detent with their continuous partners")
    pairs = dwell_pairs(json.loads(p.read_bytes()) for p in args.detent)
    ratios = (cylinder_response.reference(json.loads(args.cylinder_reference.read_bytes()))
              if args.cylinder_reference else ())
    report = analyze(args.folders, [simulated(card) for card in cards], pairs, ratios)
    print(json.dumps(report, indent=2, allow_nan=False))
