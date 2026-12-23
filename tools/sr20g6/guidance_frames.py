"""Inspect paired flight-model callbacks from tests/afcs_probe.cpp.

Run on an archived Log.txt from a separate observer aircraft. The observer
outputs an interval when the simulator pauses. Each line pairs measurements
from before and after a flight-model update. There can be several windows
per test. Gaps across pauses or a speed gate are not measured time.
"""
import argparse
from itertools import pairwise
import json
import math
from pathlib import Path
import re
from typing import NamedTuple

START = "[SR20 guidance] "
LINE = "[SR20 G] "
BITS = ("electric_trim", "trim_fault", "up", "down", "ann_fail", "ann_off", "pitch_override",
        "trim_override", "joystick_override", "esp_override", "warning", "trim_fail", "servo_fail", "runaway")


class Frame(NamedTuple):
    index: int
    before: int
    cycle: int
    kind: int
    vertical: int
    demand: int
    bits: int
    pre_time: float
    pre_pitch: float
    pre_servo: float
    pre_trim: float
    time: float
    kias: float
    pitch: float
    servo: float
    trim: float
    indicated: float
    rate: float
    g: float
    alpha: float
    fpm: float
    bar: float
    actual: float
    surface: float
    combined: float
    physical: float
    elevator: float
    pilot: float
    usp: float
    amps: float
    held: float
    ele: float

    def has(self, key):
        return bool(self.bits & (1 << BITS.index(key)))


def decode(lines):
    """Reject truncated, duplicated, overrun or misplaced output."""
    windows, need = [], 0
    for line in lines:
        if START in line:
            m = re.fullmatch(r"count=(\d+) dropped=0", line.split(START, 1)[1].strip())
            if need or not m or not 0 < int(m[1]) <= 42000:
                raise ValueError("Missing samples or invalid observer header")
            need = int(m[1])
            windows.append([])
        elif LINE in line:
            fields = line.split(LINE, 1)[1].split()
            if not need or len(fields) != len(Frame._fields):
                raise ValueError("Misplaced or invalid frame")
            f = Frame(*map(int, fields[:7]), *map(float, fields[7:]))
            if (f.index != len(windows[-1]) or not all(map(math.isfinite, f)) or f.before < 0
                    or f.cycle-f.before not in (0, 1) or f.kind not in (1, 2) or f.kind == 1 and f.vertical != 4
                    or not 60 <= f.kias <= 168 or abs(f.trim) > 1. or abs(f.pre_trim) > 1.
                    or f.demand not in (-1, 0, 1) or not 0 <= f.bits < 1 << len(BITS)):
                raise ValueError("Frame number, callback pair or simulator value")
            windows[-1].append(f)
            need -= 1
    if need or not windows:
        raise ValueError("Truncated or absent observer output")
    return windows


def segments(rows):
    """Verify callback order and split a gate exit from a continuous record."""
    start = 0
    sep = rows[0].cycle-rows[0].before
    for i, (a, b) in enumerate(pairwise(rows), 1):
        if b.cycle-b.before != sep or b.before <= a.cycle or b.time <= a.time:
            raise ValueError("Nonmonotonic clock or callback sequence")
        if b.before != a.cycle+1 or b.kind != a.kind:
            yield rows[start:i]
            start = i
        elif b.time-a.time > .07:
            raise ValueError("Long frame")
    yield rows[start:]


def fixed(rows):
    """Longest exact plateau. Return the observed extent only."""
    first = low = high = 0
    for index, frame in enumerate(rows):
        if frame.trim != rows[first].trim:
            first = index
        if frame.time-rows[first].time > rows[high].time-rows[low].time:
            low, high = first, index
    return rows[low:high+1]


def analyze(rows):
    first, last = rows[0], rows[-1]
    report = dict(frames=len(rows), start=first.time, end=last.time, kind=first.kind,
                  kias=[first.kias, last.kias], worst_g=[min(r.g for r in rows), max(r.g for r in rows)],
                  pitch=[min(r.pitch for r in rows), max(r.pitch for r in rows)],
                  max_rate=max(abs(r.rate) for r in rows), grip_frames=sum(bool(r.held) for r in rows),
                  flags={flag: sum(r.has(flag) for r in rows) for flag in BITS},
                  inputs=max(abs(r.pilot) for r in rows),
                  trim_step=max(abs(r.trim-r.pre_trim) for r in rows),
                  servo=[min(r.servo for r in rows), max(r.servo for r in rows)])
    if first.kind == 1:
        plateau = fixed(rows)
        report.update(still_start=plateau[0].time, still_end=plateau[-1].time, trim=plateau[0].trim,
                      still_frames=len(plateau), still_s=plateau[-1].time-plateau[0].time,
                      still_step=max(abs(r.trim-r.pre_trim) for r in plateau[1:]) if len(plateau) > 1 else None,
                      still_servo=[min(r.servo for r in plateau), max(r.servo for r in plateau)],
                      still_amps=max(r.amps for r in plateau), any_usp=any(r.usp for r in plateau),
                      still_flags={flag: sum(r.has(flag) for r in plateau) for flag in BITS})
    else:
        # In this comparison each maneuver moves toward one pitch limit.
        # Use the last quiet frame and the first observed servo response.
        n = next((i for i, r in enumerate(rows) if abs(r.servo) >= .001), None)
        if n is not None:
            report.update(first_servo=dict(rows[n]._asdict()),
                          previous=dict(rows[n-1]._asdict()) if n else None)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("log", type=Path)
    p.add_argument("--out", type=Path, help="Write JSON to a new file")
    args = p.parse_args()
    with args.log.open(encoding="utf8", errors="replace") as src:
        windows = decode(src)
    data = [dict(window=i, segment=n, **analyze(rows))
            for i, group in enumerate(windows, 1) for n, rows in enumerate(segments(group), 1)]
    text = json.dumps(data, indent=2, allow_nan=False)
    if args.out:
        with args.out.open("x", encoding="utf8") as dst:
            dst.write(text+"\n")
    else:
        print(text)


if __name__ == "__main__":
    main()
