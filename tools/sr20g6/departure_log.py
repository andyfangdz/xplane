"""Extract synchronized 1.36 wheel traces from X-Plane Log.txt, in log order.

The short trace is for diagnosis. The cumulative flight-loop counters in
wheel_log.py remain the acceptance test for the entire takeoff.
"""
import argparse
import json
import math
from pathlib import Path
import re

PREFIX = "[SR20 wheels] "
HEADER = re.compile(r"departure frames=(\d+) order=nose,left,right")
FRAME = re.compile(r"t=(\S+) dt=(\S+) ground=(\[.*?\]) gear_N=(\S+) vy_mps=(\S+) "
                   r"load_N=(\[.*?\]) def_m=(\[.*?\]) rate_mps=(\[.*?\])")
KEYS = ("t", "dt", "ground", "gear_N", "vy_mps", "load_N", "def_m", "rate_mps")


def parse_frame(text):
    match = FRAME.fullmatch(text)
    if not match:
        raise ValueError("Malformed departure frame")
    frame = {}
    for key, value in zip(KEYS, match.groups()):
        if value.startswith("["):
            array = json.loads(value)
            if len(array) != 3 or not all(math.isfinite(v) for v in array):
                raise ValueError("Missing wheel readings")
            frame[key] = array
        else:
            frame[key] = float(value)
            if not math.isfinite(frame[key]):
                raise ValueError("Missing motion or gear reading")
    if frame["dt"] <= 0 or any(v not in (0, 1) for v in frame["ground"]):
        raise ValueError("Invalid time step or wheel state")
    return frame


def main_travel(rows, lift, last):
    """Compare position and integrated rate up to maximum compression after liftoff.

    The simulator channels may use different reference points or filtering.
    The difference cannot be interpreted as runway height or ignored contact.
    """
    readings = {}
    for wheel, side in ((1, "left"), (2, "right")):
        peak = max(range(lift, last+1), key=lambda i: rows[i]["def_m"][wheel])
        delta = rows[peak]["def_m"][wheel] - rows[lift]["def_m"][wheel]
        integrated = sum(.5 * (a["rate_mps"][wheel] + b["rate_mps"][wheel]) * b["dt"]
                         for a, b in zip(rows[lift:peak], rows[lift+1:peak+1]))
        readings[side] = dict(peak_frame=peak, change_mm=1000.*delta,
                              integrated_mm=1000.*integrated, difference_mm=1000.*(delta-integrated))
    return readings


def summarize(rows):
    for a, b in zip(rows, rows[1:]):
        if abs(b["t"] - a["t"] - b["dt"]) > .000002:
            raise ValueError("Discontinuous departure trace")
    lift = next((i for i, r in enumerate(rows) if r["t"] == 0), None)
    if not lift or any(rows[lift]["ground"]) or not all(any(r["ground"]) for r in rows[:lift]):
        raise ValueError("Missing first liftoff")
    contacts = []
    for i in range(lift + 1, len(rows)):
        r = rows[i]
        if any(r["ground"]):
            if not any(rows[i-1]["ground"]):
                contacts.append(dict(first=i, duration_s=0., peak=i))
            event = contacts[-1]
            event["duration_s"] += r["dt"]
            event["last"] = i
            if rows[event["peak"]]["gear_N"] < r["gear_N"]:
                event["peak"] = i
    travel = main_travel(rows, lift, contacts[-1]["last"]) if contacts else None
    return dict(lift=lift, returns=contacts, main_travel=travel, frames=rows)


def departures(lines):
    expected = 0
    rows = []
    for line in lines:
        if PREFIX not in line:
            continue
        text = line.partition(PREFIX)[2].strip()
        header = HEADER.fullmatch(text)
        if header:
            if expected:
                raise ValueError("Incomplete departure before next header")
            expected = int(header[1])
            if not 2 <= expected <= 160:
                raise ValueError("Invalid frame count")
        elif expected:
            rows.append(parse_frame(text))
            if len(rows) == expected:
                yield summarize(rows)
                rows, expected = [], 0
        else:
            raise ValueError("Orphan departure frame")
    if expected:
        raise ValueError("Incomplete departure at end of log")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    with args.log.open(encoding="utf-8", errors="replace") as source:
        records = list(departures(source))
    if not records:
        parser.error("No departure traces")
    print(json.dumps(records, allow_nan=False, indent=2))
