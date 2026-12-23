"""Read the optional flight-loop observer without changing any flight card."""
import json
import math

from wheel_log import frame_edges


LIMIT_G = 2.2


def _read_frames(lines, impact):
    """Verify the detailed stream against the independently accumulated maxima."""
    trace = []
    while len(trace) < impact["frames"]:
        line = next(lines, "")
        _, marker, payload = line.partition("[SR20 touchdown] ")
        parts = payload.split()
        if not marker or len(parts) < 2 or int(parts[0]) != len(trace):
            raise ValueError("Missing or out-of-order touchdown frames")
        for part in parts[1:]:
            t, g, force, vy, mains = part.split(",")
            row = dict(elapsed=float(t), g=float(g), gear_N=float(force), vy=float(vy), mains=int(mains))
            dt = row["elapsed"] - trace[-1]["elapsed"] if trace else 0.
            if (not all(map(math.isfinite, row.values())) or row["mains"] not in range(4)
                    or not trace and (row["elapsed"] != 0 or not row["mains"])
                    or trace and not 0 < dt <= impact["max_gap"] + .000002):
                raise ValueError("Invalid touchdown frame")
            trace.append(row)
    # The float immediately below one second also prints as 1.000000.
    if (len(trace) != impact["frames"] or not trace[-2]["elapsed"] <= 1 <= trace[-1]["elapsed"]
            or max(r["g"] for r in trace) != impact["peak_g"]
            or max(r["gear_N"] for r in trace) != impact["peak_gear_N"]
            or not any(r["g"] == impact["peak_g"] and r["elapsed"] == impact["offset"] for r in trace)):
        raise ValueError("Touchdown frames disagree with the impact record")
    return trace


def impacts(lines, *, runway_returns=None):
    lines = iter(lines)
    armed = False
    start = ""
    number = -1
    for line in lines:
        if "[SR20 touchdown] " in line:
            raise ValueError("Unexpected touchdown frames")
        if "I/FLT: Init dat_p0 type:" in line:
            if armed:
                raise ValueError("Missing impact before next flight")
            number += 1
            start = line
            armed = "'lle_air_start'" in line
        _, marker, payload = line.partition("[SR20 impact] ")
        if not marker:
            continue
        takeoff = not armed and "'runway_start'" in start and runway_returns is not None
        if not armed and not takeoff:
            raise ValueError("Impact outside an approach or duplicate record")
        armed = False
        fields = ("t", "vy", "peak_g", "offset", "peak_gear_N", "max_gap")
        parts = payload.split()
        values = dict(part.split("=") for part in parts)
        detail = values.get("detail")
        if (len(parts) != len(values) or detail not in (None, "1")
                or set(values) - {"detail"} != {*fields, "frames"}):
            raise ValueError("Incomplete or ambiguous impact record")
        result = {k: float(values[k]) for k in fields}
        result["frames"] = int(values["frames"])
        if not (all(map(math.isfinite, result.values())) and 0 < result["max_gap"] <= .1
                and (result["frames"]-1) * (result["max_gap"] + .000001) >= 1
                and 0 <= result["offset"] <= 1 + result["max_gap"]
                and result["peak_g"] > 0 and result["peak_gear_N"] > 0):
            raise ValueError("Invalid impact or incomplete coverage")
        if detail:
            result["trace"] = _read_frames(lines, result)
        if takeoff:
            runway_returns.append((number, start, result))
        else:
            yield result
    if armed:
        raise ValueError("Missing final impact")


def compare(trace, sample):
    i = next((j for j, row in enumerate(trace) if any(row["gear"][1:3])), None)
    if not i:
        raise ValueError("No approach to first main-wheel contact")
    t = sample["t"]
    # get_batch issues separate requests for the clock, gear and forces.
    # A clock read can precede contact while the gear in that row is already
    # loaded. The next batch cannot start before those reads have completed.
    # For this case require a positive reaction and the landing card's normal
    # event cadence. Keep the signed clock offset visible for every flight.
    clock = trace[i]["time"]
    split = t > clock + .0001
    previous = trace[i-1]["time"]
    if (not 0 < clock - previous <= .18 or not previous - .0001 <= t
            or split and (i+1 == len(trace) or not trace[i].get("gear_y_n", 0.) > 0
                          or not t <= trace[i+1]["time"] + .0001
                          or not 0 < trace[i+1]["time"] - clock <= .18)):
        raise ValueError("Observer and landing trace disagree on first contact")
    window = [row for row in trace[i:] if row["time"] <= t + 1]
    return dict(sample, external_g=max(row["g"] for row in window),
                first_sample_ms=1000*(clock-t), split_batch=split, sink_fpm=-sample["vy"]*60/.3048)


def takeoff_return(card, start, event):
    """Require an actual return in both the takeoff trace and the frame recorder."""
    rw = card["request"]["data"]["runway_start"]
    rows = card["trace"]
    edges = frame_edges("takeoff", rows)
    if (card["status"] != "rejected" or "wheel recontact" not in card["rejections"]
            or edges < 2 or edges != card["frame_review"]["departures"]
            or "frame wheel recontact" not in card["frame_review"]["failures"]
            or f" apt:{rw['airport_id']} rwy:{rw['runway']} " not in start
            or rw["airport_id"] != card["field"] or not event.get("trace")):
        raise ValueError("Unconfirmed takeoff impact")
    t = event["t"]
    for i, (a, b) in enumerate(zip(rows, rows[1:]), 1):
        if a["wheels"] or not (b["gear_left"] or b["gear_right"]) or not b["gear_y_n"] > 0:
            continue
        # Clock, wheel and load reads in one web batch can straddle contact.
        upper = b["time"]
        if t > upper+.0001 and i+1 < len(rows):
            upper = rows[i+1]["time"]
        prior = a["wheels_off"]-rows[0]["wheels_off"]
        if (0 < prior < edges and 0 < b["time"]-a["time"] <= .18
                and 0 <= upper-b["time"] <= .18 and a["time"]-.0001 <= t <= upper+.0001
                and any(r["wheels_off"] > a["wheels_off"] and not r["wheels"] for r in rows[i:])):
            return dict(event, preceding_departures=int(prior))
    raise ValueError("No matching takeoff contact interval")


def records(folder, required=False, *, takeoff_impacts=None):
    """Associate one impact with each numbered approach in flight order."""
    log = folder / "Log.txt"
    lines = log.read_text(encoding="utf8", errors="replace").splitlines() if log.is_file() else []
    if not required and not any("sr20g6.test.touchdown" in line or "[SR20 impact] " in line
                                for line in lines):
        return {}
    names = sorted(path.parent.name for path in folder.glob("*/landing.json"))
    extra = [] if takeoff_impacts is not None else None
    events = list(impacts(lines, runway_returns=extra))
    if len(events) != len(names):
        raise ValueError(f"{folder.name}: {len(names)} landing cards but {len(events)} flight-loop impacts")
    if extra:
        paths = sorted(p for p in folder.glob("????-*/*.json") if p.stem in ("takeoff", "landing"))
        # The harness has one stationary initial start before card 1.
        if 1 + len(paths) != sum("I/FLT: Init dat_p0 type:" in line for line in lines):
            raise ValueError("Cannot associate takeoff impact with a numbered flight")
        for number, start, event in extra:
            if not 1 <= number <= len(paths) or paths[number-1].stem != "takeoff":
                raise ValueError("Unexpected takeoff impact")
            path = paths[number-1]
            result = takeoff_return(json.loads(path.read_bytes()), start, event)
            pending = takeoff_impacts.setdefault(path.parent.name, [])
            if pending and (result["preceding_departures"] <= pending[-1]["preceding_departures"]
                            or result["t"] <= pending[-1]["t"]+1):
                raise ValueError("Duplicate or overlapping takeoff impacts")
            pending.append(result)
    return dict(zip(names, events, strict=True))
