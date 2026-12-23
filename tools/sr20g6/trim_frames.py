"""Pair short electric pitch-trim commands with isolated trim_probe.cpp runs.

Keep the Web API score, including missing rate measurements. A second reader
uses the simultaneous trim, motor current and time in each simulator frame.
"""
import argparse
from itertools import groupby, pairwise
import hashlib
import json
import math
from pathlib import Path
from typing import NamedTuple

import trim_flight as flight

HEADER = "[SR20 trim run] "
SAMPLE = "[SR20 trim frame] "
FIELDS = "count first end start last changes loaded gap bad max invalid sep".split()
PARENTS = {"r138w": "r138k", "r138x": "r138v"}


class Frame(NamedTuple):
    index: int
    before: int
    after: int
    time: float
    trim: float
    amps: float
    kg: float
    flaps: float


def decode(lines):
    windows = []
    for line in lines:
        if HEADER in line:
            fields = [token.split("=") for token in line.split(HEADER, 1)[1].split()]
            if [p[0] for p in fields] != FIELDS:
                raise ValueError("Bad trim run header")
            info = {k: (float(v) if k in ("first", "end", "start", "last", "max") else int(v))
                    for k, v in fields}
            windows.append((info, []))
        elif SAMPLE in line:
            parts = line.split(SAMPLE, 1)[1].split()
            if len(parts) != 8 or not windows:
                raise ValueError("Misplaced or invalid trim frame")
            windows[-1][1].append(Frame(*map(int, parts[:3]), *map(float, parts[3:])))
    if not windows:
        raise ValueError("Missing trim observer")
    return windows


def segments(info, rows):
    """Check both callbacks even across omitted intervals of still trim."""
    n, sep = info["count"], info["sep"]
    if (len(rows) < 2 or not all(map(math.isfinite, info.values())) or not 2 <= n <= 120000
            or info["gap"] or info["bad"] or info["invalid"] or sep not in (0, 1)
            or not 0 < info["max"] <= .07 or rows[0].index or rows[-1].index != n-1
            or (rows[0].time, rows[-1].time, rows[0].trim, rows[-1].trim)
            != (info["first"], info["end"], info["start"], info["last"])):
        raise ValueError("Incomplete or invalid callback window")
    for f in rows:
        if (not all(map(math.isfinite, f)) or f.before < 0 or f.after-f.before != sep
                or f.before-rows[0].before != (1+sep)*f.index or abs(f.trim) >= .95
                or not 0 <= f.amps < 6 or not 1100 < f.kg < 1450 or not -.01 <= f.flaps <= 1.01):
            raise ValueError("Bad sample, aircraft state or callback pair")
    changes = []
    for a, b in pairwise(rows):
        step = b.index-a.index
        if (step < 1 or not 0 < b.time-a.time <= step*info["max"]+.00001
                or step > 1 and (a.trim != b.trim or max(a.amps, b.amps) > .1)):
            raise ValueError("Unexplained clock or movement gap")
        if b.trim != a.trim:
            changes.append((a, b))
    if (info["changes"] != len(changes)
            or info["loaded"] != sum(r.amps > .1 for r in rows)):
        raise ValueError("Movement or motor current count changed")
    # A continuous pulse has consecutive frame numbers.
    return [[pair for _, pair in g] for _, g in
            groupby(enumerate(changes), key=lambda v: v[1][1].index-v[0])]


def measure(block):
    """Exclude the first and last moving samples from the rate, as in presses()."""
    start, finish = block[0][0], block[-1][1]
    sign = 1 if finish.trim > start.trim else -1
    if any(not 0 < sign*(b.trim-a.trim) < .025 for a, b in block):
        raise ValueError("Trim reversal or step")
    moving = [b for _, b in block]
    if len(moving) < 6:
        raise ValueError("Fewer than six moving frames")
    mid = moving[1:-1]
    rate = sign*(mid[-1].trim-mid[0].trim)/(mid[-1].time-mid[0].time)
    return dict(count=len(moving), rate=rate, direction=sign, delta=finish.trim-start.trim,
                start=start.time, end=finish.time, duration=finish.time-start.time,
                missing_load=sum(r.amps <= .1 for r in mid),
                peak_a=max(f.amps for f in moving), within_rate=2/23 <= rate <= 2/17)


def pair(card, info, rows):
    """Pair by command, time, sign, mass and endpoints. Keep both verdicts."""
    name = Path(card["acf"]).parent.name
    if (name not in PARENTS or card["acf"] != f"Aircraft/SR20 G6 Field Trials/{name}/SR20_G6.acf"
            or card["version"] != 138 or card.get("error")
            or card["script_sha256"] != digest(flight.__file__)
            or card["pilot_sha256"] != digest(flight.m.__file__)):
        raise ValueError("Expected an isolated, known trim pilot and observer trial")
    score = flight.score(card)
    if json.loads(json.dumps(score)) != card["review"] or not score["clock"]["verified"]:
        raise ValueError("Flight review or clock changed")
    weight, cg = score["case"]
    trace = card["trace"]
    blocks = segments(info, rows)
    commands = [s for s in trace if "pulse" in s]
    pulses = score["final"]+score["climb"]
    if (not len(blocks) == len(pulses) == len(commands) or not commands
            or any(abs(r.kg/flight.t.KG-weight) >= 6. for r in rows)
            or rows[0].time > trace[0]["time"]+.05 or rows[-1].time < trace[-1]["time"]-.05
            or abs(rows[0].trim-trace[0]["trim"]) > .0001
            or abs(rows[-1].trim-trace[-1]["trim"]) > .0001):
        raise ValueError("Mismatched flight or movement count")
    output = []
    for command, pulse, block in zip(commands, pulses, blocks, strict=True):
        observed = measure(block)
        delay = observed["start"]-command["time"]
        if (command["phase"] not in ("approach", "retrim")
                or not -.03 <= delay <= .21 or not 0 < observed["end"]-command["time"] <= .29+pulse["button_s"]*1.5
                or not command["pulse"] == pulse["direction"] == observed["direction"]
                or abs(block[0][0].trim-command["trim"]) > .0001
                or abs(pulse["delta"]-observed["delta"]) > .0001
                or any(abs(f.flaps-command["flaps"]) > .005 for _, f in block)):
            raise ValueError("Switch and motion disagree")
        output.append(dict(observed, phase=command["phase"], delay=delay,
                           requested_wall_s=pulse["button_s"], api_rate=pulse["rate"]))
    return dict(observer=name, parent=PARENTS[name], weight=weight, cg=cg, summary=info, pulses=output,
                api_failures=score["failures"],
                frame_rates_and_load=all(p["within_rate"] and not p["missing_load"] for p in output))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def report(source, paths):
    windows = decode(source.read_text(encoding="utf8", errors="replace").splitlines())
    if len(windows) != len(paths):
        raise ValueError("Need every observer flight in the original session order")
    results = []
    for (info, frames), path in zip(windows, paths, strict=True):
        r = pair(json.loads(path.read_bytes()), info, frames)
        results.append(dict(r, flight_sha256=digest(path)))
    if len({x["flight_sha256"] for x in results}) != len(results):
        raise ValueError("Duplicate trim flight")
    return dict(log_sha256=digest(source), flights=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("flights", nargs="+", type=Path)
    opt = parser.parse_args()
    print(json.dumps(report(opt.log, opt.flights), indent=1, allow_nan=False))
