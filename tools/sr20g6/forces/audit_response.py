"""Audit SR20 control doublets, trim following or signed Rhino force sweeps offline."""
import argparse
from bisect import bisect_left
import csv
from itertools import groupby
import json
import math
from pathlib import Path
import sys

if __package__:
    from . import telemffb_profile as field
else:
    import telemffb_profile as field


RATES = {"pitch": "Q", "roll": "P", "yaw": "R"}
SURFACES = ("elevator_l", "elevator_r", "aileron_l", "aileron_r", "rudder")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def expected_surfaces(row):
    # Reversible trim. The roll bias is a fitted neutral on the original
    # doublet card, where native roll trim was not separately recorded.
    pitch, roll, yaw = (row["input_" + axis] for axis in RATES)
    trim = row["trim"]
    d = pitch + (1 - abs(pitch)) * trim * (field.PITCH_UP if trim >= 0 else field.PITCH_DOWN)
    elevator = d * (-25 if d > 0 else -15)
    left = 12.5 * (roll + (1 - abs(roll)) * .01)
    return elevator, elevator, left, -left, 20 * yaw


def trace(log, trial=None):
    """Recompute all six pulse responses from controls.py samples."""
    path = log["acf"].replace("\\", "/")
    if trial is None:
        require(path.endswith("/SR20 G6 Field Edition/SR20_G6.acf"), "Wrong aircraft")
    else:
        require(trial.isascii() and trial.isalnum(), "Invalid trial folder")
        expected = f"Aircraft/SR20 G6 Field Trials/{trial}/SR20_G6.acf"
        require(path == expected and log["request"]["data"]["aircraft"]["path"] == expected,
                "Wrong trial aircraft")
    require(log["status"] == "observations_only" and log["restore_errors"] == [],
            "Incomplete control card or restoration error")
    phases = [(name, list(rows)) for name, rows in groupby(log["trace"], key=lambda r: r["phase"])]
    if phases and phases[0][0] == "entry":
        phases.pop(0)
    plan = [(a, phase, value, duration) for a in RATES for phase, value, duration in
            (("neutral", 0, .12), ("+0.10", .1, .24), ("-0.10", -.1, .24), ("released", 0, .15))]
    require([p for p, _ in phases] == [a + "_" + p for a, p, _, _ in plan],
            "Expected pitch, roll, yaw doublets and releases in order")
    pulses, speeds = [], []
    maximum = 0.
    prior = None
    for (axis, phase, command, duration), (name, samples) in zip(plan, phases):
        require(len(samples) >= 2, f"{name} has insufficient samples")
        rate = RATES[axis]
        start = samples[0] if phase == "neutral" else prior
        for row in samples:
            require(all(math.isfinite(v) for k, v in row.items() if k != "phase"),
                    f"{name} contains nonfinite data")
            require(prior is None or row["time"] > prior["time"], "Invalid sample clock")
            require(row["version"] == log["version"]
                    and row["running"] == row["matched"] == row["active"] == row["lock"] == 1
                    and row["servos"] == row["paused"] == row["path_override"] == 0,
                    f"{name} invalid aircraft or control ownership")
            require(abs(row["kg"] - 2600 * .45359237) < 1 and 95 < row["kias"] < 165
                    and 5000 < row["pa_ft"] < 7000 and 0 <= row["wind_mps"] < .3
                    and abs(row["flaps"]) < .01 and abs(row["trim"] + .017) < .0001,
                    f"{name} outside controls.py test conditions")
            speeds.append(row["kias"])
            for key in RATES:
                target = command if key == axis else 0
                require(abs(row["input_" + key] - target) <= .01, f"{name} unexpected {key} input")
            for surface, expected in zip(SURFACES, expected_surfaces(row)):
                error = abs(row[surface] - expected)
                require(error <= .01, f"{name} {surface} differs by {error:.5f} deg")
                maximum = max(maximum, error)
            prior = row
        elapsed = prior["time"] - start["time"]
        require(elapsed >= duration - 1e-6, f"{name} ended early")
        if command:
            delta = prior[rate] - start[rate]
            require(command * delta > 0, f"{name} absent or reversed body-rate change")
            pulses.append(dict(phase=name, dt_s=elapsed, rate=rate, delta_deg_s=delta))
    return dict(scope="simulator doublets only", version=log["version"], samples=len(speeds),
                kias=[min(speeds), max(speeds)], peak_surface_error_deg=maximum, pulses=pulses)


def interpolate(points, x):
    for (a, y), (b, z) in zip(points, points[1:]):
        if a <= x <= b:
            return y + (z - y) * ((x - a) / (b - a))
    raise ValueError(f"Missing coverage at grip {x:g}. Extrapolation disabled.")


def offset(axis, trim):
    """Interpolate the proposed profile without reading any installed settings."""
    profile = field.settings()
    if axis == "roll":
        return float(profile["joystick_trim_follow_gain_physical_x"]) * trim
    points = json.loads(profile["joystick_trim_follow_curve_y"])["curves"][0]["points"]
    return interpolate([(p["t"], p["offs"]) for p in points], trim)


def sweeps(stream, reference=False):
    rows = csv.DictReader(stream)
    columns = ["source", "axis", "kias", "trim", "sweep", "grip_ratio", "force_n"]
    if not reference:
        columns.append("input_ratio")
    require(rows.fieldnames == columns, "Expected CSV header " + ",".join(columns))
    groups = {}
    source = None
    for line, row in enumerate(rows, 2):
        require(None not in row and all(row.values()), f"Malformed row {line}")
        source = source or row["source"].strip()
        require(source and source == row["source"].strip(), "Use a single named source per file")
        axis, direction = row["axis"], row["sweep"]
        speed, trim, grip, force = (float(row[k]) for k in ("kias", "trim", "grip_ratio", "force_n"))
        require(axis in ("pitch", "roll") and direction in ("inc", "dec")
                and 0 <= speed < math.inf and abs(trim) <= 1 and abs(grip) <= 1
                and math.isfinite(force), f"Invalid sweep or value at row {line}")
        virtual = None if reference else float(row["input_ratio"])
        require(reference or abs(virtual) <= 1, f"Invalid input at row {line}")
        group = groups.setdefault((axis, speed, trim), {"inc": [], "dec": []})
        branch = group[direction]
        if branch:
            change = grip - branch[-1][0]
            require(change > 0 if direction == "inc" else change < 0,
                    f"Repeated or out-of-order grip at row {line}")
        branch.append((grip, force, virtual))
    require(groups, "No sweep records")
    return source, groups


def zero(points):
    require(len(points) >= 3 and points[0][1] < 0 < points[-1][1],
            "Need at least three points bracketing signed restoring effort per sweep")
    crossings = [x for x, y in points if y == 0]
    for (a, y), (b, z) in zip(points, points[1:]):
        if y * z < 0:
            crossings.append(a - y * (b - a) / (z - y))
    require(len(crossings) == 1, "Ambiguous force zero, check signs or dead zone")
    return crossings[0]


def bench(device, reference=None):
    source, groups = sweeps(device)
    ref_source, refs = sweeps(reference, True) if reference is not None else (None, {})
    if reference is not None:
        require(ref_source != source and refs.keys() == groups.keys(),
                "Reference requires distinct source and matching axis, KIAS and trim groups")
    results = []
    for key, group in sorted(groups.items()):
        axis, speed, trim = key
        target = offset(axis, trim)
        branches, zeros, span_slopes, input_errors, differences = {}, {}, {}, [], []
        for direction, rows in group.items():
            points = branches[direction] = sorted((x, y) for x, y, _ in rows)
            zeros[direction] = zero(points)
            a, b = points[0], points[-1]
            span_slopes[direction] = (b[1] - a[1]) / (b[0] - a[0])
            for x, _, virtual in rows:
                input_errors.append(abs(virtual - max(-1, min(1, x - target))))
            if refs:
                curve = sorted((x, y) for x, y, _ in refs[key][direction])
                zero(curve)
                for x, y in points:
                    differences.append(y - interpolate(curve, x))
        lo = max(branch[0][0] for branch in branches.values())
        hi = min(branch[-1][0] for branch in branches.values())
        require(lo < hi and all(lo <= z <= hi for z in zeros.values()), "Insufficient sweep overlap")
        grid = {x for branch in branches.values() for x, _ in branch if lo <= x <= hi}
        gap = max(abs(interpolate(branches["inc"], x) - interpolate(branches["dec"], x)) for x in grid)
        center = sum(zeros.values()) / 2
        item = dict(axis=axis, kias=speed, trim=trim, profile_center_ratio=target,
                    force_zero_ratio=zeros, center_minus_profile_ratio=center - target,
                    peak_input_error_ratio=max(input_errors), common_grip_range=[lo, hi],
                    peak_hysteresis_n=gap, secant_n_per_ratio=span_slopes)
        if differences:
            item.update(reference_peak_abs_n=max(map(abs, differences)),
                        reference_rms_n=math.hypot(*differences) / math.sqrt(len(differences)))
        results.append(item)
    return dict(scope="signed static effort only", source=source, reference=ref_source, results=results)


def following(points):
    """Reconstruct the ideal grip and spring center. Time is simulator time.

    The pilot commanded a virtual pitch input. Invert the profile's trim
    subtraction to see if that command would still fit on a physical axis.
    Do not clip the inferred grip. A negative margin identifies lost travel.
    """
    rows = list(points)
    require(len(rows) > 3 and all(math.isfinite(t) and abs(trim) <= 1 and abs(u) <= 1
                                  for t, trim, u in rows), "Invalid pitch input")
    times = [t for t, _, _ in rows]
    require(times[-1]-times[0] >= .5 and all(0 < y-x <= .21 for x, y in zip(times, times[1:])),
            "Short trace or interrupted spring motion")
    profile = field.settings()
    table = json.loads(profile["joystick_trim_follow_curve_y"])["curves"][0]["points"]
    curve = [(p["t"], p["offs"]) for p in table]
    centers = [interpolate(curve, trim) for _, trim, _ in rows]
    grip = [u+c for (_, _, u), c in zip(rows, centers)]
    fixed = []
    for (_, trim, _), c in zip(rows, centers):
        # Hold physical grip at geometric zero while moving trim.
        d = -c + (1-abs(c))*trim*(field.PITCH_UP if trim >= 0 else field.PITCH_DOWN)
        fixed.append(d*(-25 if d >= 0 else -15))

    def position(t):
        i = bisect_left(times, t)
        if i == 0 or i == len(times):
            return centers[0] if i == 0 else centers[-1]
        return interpolate([(times[i-1], centers[i-1]), (times[i], centers[i])], t)

    # Exact extrema for a piecewise linear record occur when at least one
    # end of the averaging window is a sampled breakpoint.
    speeds = [abs(position(t+.5)-position(t))/.5 for s in times for t in (s, s-.5)
              if times[0] <= t and t+.5 <= times[-1]]
    return dict(samples=len(times), seconds=times[-1]-times[0],
                center_range=[min(centers), max(centers)], center_delta=centers[-1]-centers[0],
                peak_center_per_s_500ms=max(speeds),
                grip_range=[min(grip), max(grip)], remaining_travel=1-max(map(abs, grip)),
                fixed_grip_peak_deg=max(map(abs, fixed)))


def spring(log):
    """Require the original rigging or electric trim flight review first."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        import rigging_card
        import trim_flight
    finally:
        sys.path.pop(0)
    if "pitch_travel" in log:
        result = rigging_card.review(log)
        phases = ("stop_up", "stop_down")
        trim, axis = "trim_pitch", "input_pitch"
        failures = result["errors"]
    else:
        result = trim_flight.score(log)
        phases = ("approach", "go", "retrim")
        trim, axis = "trim", "elevator"
        failures = result["failures"]
    data = {p: following((r["time"], r[trim], r[axis]) for r in log["trace"] if r["phase"] == p)
            for p in phases}
    return dict(scope="profile prediction in axis ratios, without hardware measurements",
                version=log["version"], acf=log["acf"], source_failures=failures, phases=data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="action")
    recording = commands.add_parser("trace")
    recording.add_argument("controls_json", type=Path)
    recording.add_argument("--trial", help="Exact subfolder of SR20 G6 Field Trials")
    tracking = commands.add_parser("spring")
    tracking.add_argument("recording", type=Path, help="rigging.json or rocker.json")
    measure = commands.add_parser("bench")
    measure.add_argument("device_csv", type=Path)
    measure.add_argument("--reference", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "trace":
            result = trace(json.loads(args.controls_json.read_text(encoding="utf-8-sig")), args.trial)
        elif args.action == "spring":
            result = spring(json.loads(args.recording.read_bytes()))
        else:
            with args.device_csv.open(encoding="utf-8-sig", newline="") as stream:
                if args.reference:
                    with args.reference.open(encoding="utf-8-sig", newline="") as ref:
                        result = bench(stream, ref)
                else:
                    result = bench(stream)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError, csv.Error, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
