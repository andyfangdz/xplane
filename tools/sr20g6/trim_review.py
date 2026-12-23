"""Review steady pitch inputs at fixed and centered trim, without a hardware connection."""
import argparse
from functools import cache
from itertools import groupby, pairwise, product
import json
import math
from pathlib import Path
from statistics import fmean
from types import SimpleNamespace

from forces.audit_response import offset
import maneuvers as m
from maneuver_checks import check_setup, offset_m
from rigging_card import expected

ARM = "sr20g6/field/tune/wash_arm_m"


@cache
def spring(trim):
    """Unit-axis prediction with interpolation of the actual profile points."""
    return offset("pitch", trim)


def grip_for_elevator(degrees, trim):
    """Grip position for a given elevator angle, assuming a linear unit axis.

    Invert the pitch mixer before adding the installed trim-following offset.
    The slope changes at zero *input*, which need not be zero deflection.
    A result beyond either end of the grip represents unavailable travel.
    """
    if not -25 <= degrees <= 15 or not -1 <= trim <= 1:
        raise ValueError("Outside modeled elevator or trim travel")
    mixed = degrees/(-25 if degrees <= 0 else -15)
    neutral = trim*(17/25 if trim >= 0 else 10.5/15)
    axis = (mixed-neutral)/(1-neutral if mixed >= neutral else 1+neutral)
    if not math.isclose(expected({"pitch": axis}, {"pitch": trim})[0], degrees, abs_tol=1.e-9):
        raise ValueError("Pitch mixer inversion disagrees with rigging")
    return axis+spring(trim)


def window(phase, rows, report, args):
    if rows[-1]["time"] != report["end"]:
        raise ValueError("Window must include the last sample")
    data = [r for r in rows if r["time"] >= report["start"]]
    if (not data or len(data) != report["samples"] or data[0]["time"] != report["start"]
            or any(not (r["lock"] == r["throttle_override"] == r["prop_override"] == 1
                        and r["sim_rate"] == r["ground_rate"] == 1 and not r["paused"]
                        and not r["servos"] and not r["path_override"] and abs(r["elevator"]) <= 1.
                        and 0.1 <= r["rho"] <= 1.6 and 0. < r["tas_mps"] <= 150.) for r in data)):
        raise ValueError("Incomplete trim measurement or control handover")
    stats = m.point_stats(data)
    means = {k: v["mean"] for k, v in stats.items()}
    centered = phase == "centered"
    trim = means["trim"] if centered else args.trim
    if (any(v != report[k] for k, v in stats.items())
            or not m.balance_window(data, args, trim, offset_m(args.weight, args.cg), centered)):
        raise ValueError("Unsteady trim window or changed summary")
    error = max(abs(r["elev_deg"] - expected({"pitch": r["elevator"]}, {"pitch": r["trim"]})[0])
                for r in data)
    predicted = [r["elevator"]+spring(r["trim"]) for r in data]
    # What trim would give this mean elevator angle at exactly zero input?
    # This removes the pilot's dead band algebraically. It cannot establish
    # either another flight equilibrium or the grip's breakout force.
    degrees = means["elev_deg"]
    equivalent = -degrees / (17. if degrees <= 0 else 10.5)
    return dict(**means, samples=len(data), duration_s=data[-1]["time"]-data[0]["time"],
                equivalent_trim=equivalent, q_pa=fmean(.5*r["rho"]*r["tas_mps"]**2 for r in data),
                relative_deg=fmean(r["pitch"]-m.path_angle(r) for r in data),
                peak_surface_error_deg=error, grip_required=fmean(predicted),
                max_grip=max(map(abs, predicted)))


def score(card, *, arm_off=False):
    a = SimpleNamespace(**card["args"])
    if (card["mode"] != "balance" or a.mode != "balance" or a.acf != card["acf"]
            or a.version != card["version"] or a.baseline or a.trim != .16):
        raise ValueError("Unexpected aircraft or balance setup")
    if arm_off:
        if (card["status"] != "diagnostic_only" or a.set != [ARM+"=0"]
                or set(card["settings_before"]) != {ARM} or not abs(card["settings_before"][ARM]-1.1) < 1.e-5
                or card["settings"][ARM] != 0.):
            raise ValueError("Expected only the residual pitch arm disabled")
    elif card["status"] != "observation_pending_log_review" or a.set or card.get("settings_before"):
        raise ValueError("Unexpected temporary setting or observation state")
    check_setup(card)
    groups = [(p, list(g)) for p, g in groupby(card["trace"], key=lambda r: r["phase"])]
    if ([p for p, _ in groups] != ["entry", "fixed", "centered"]
            or any(not 0 < y["time"]-x["time"] <= .25 for x, y in pairwise(card["trace"]))):
        raise ValueError("Missing, repeated or interrupted measurement phase")
    pair = {p: window(p, rows, card["summary"][p], a) for p, rows in groups[1:]}
    fixed, centered = pair["fixed"], pair["centered"]
    if abs(fixed["kias"]-centered["kias"]) > .4:
        raise ValueError("Different speeds")
    # Isolate the nonlinear mixing effect at the original predicted grip
    # position, without attributing speed differences between windows to trim.
    axis = fixed["grip_required"]-spring(centered["trim"])
    if abs(axis) > 1.:
        raise ValueError("Profile would run out of travel at fixed grip")
    surface = expected({"pitch": axis}, {"pitch": centered["trim"]})[0]
    # Hold the first mean surface angle constant as trim changes. Both
    # endpoints use the inverse mixer so an average of fluctuating inputs
    # cannot itself create an apparent difference with unchanged trim.
    original = grip_for_elevator(fixed["elev_deg"], fixed["trim"])
    required = grip_for_elevator(fixed["elev_deg"], centered["trim"])
    shift = required-original
    total = centered["grip_required"]-fixed["grip_required"]
    return dict(weight=a.weight, cg=a.cg, flaps=a.flaps, speed=a.kias,
                grip_change=total, constant_elevator_grip_change=shift,
                remaining_grip_change=total-shift, constant_elevator_margin=1.-max(abs(original), abs(required)),
                fixed_grip_change_deg=surface-fixed["elev_deg"],
                surface_change_deg=centered["elev_deg"]-fixed["elev_deg"], **pair)


def compare_arm(baseline, off):
    """Compare matched equilibria. Only the residual term is disabled, not propeller effects."""
    on, diag = score(baseline), score(off, arm_off=True)
    if (any(baseline[k] != off[k] for k in ("version", "acf", "script_sha256"))
            or any(on[k] != diag[k] for k in ("weight", "cg", "flaps", "speed"))
            or any(not abs(s["wash_nm"]) <= .001 for s in off["trace"] if s["phase"] != "entry")
            or any(not abs(on[p]["kias"]-diag[p]["kias"]) <= 1. for p in ("fixed", "centered"))):
        raise ValueError("Mismatched flights or active slipstream correction")
    return dict(on=on, off=diag, delta={phase: {
        k: on[phase][k]-diag[phase][k] for k in (
            "kias", "elevator", "trim", "equivalent_trim", "elev_deg", "grip_required", "wash_nm", "throttle")
        } for phase in ("fixed", "centered")})


def evaluate(cards, *, load=(3150, "mid")):
    identity, rows = None, []
    remaining = set(product((0, 50, 100), (85, 90, 95)))
    for name, card in cards:
        row = score(card)
        current = (card["version"], card["acf"], card["script_sha256"])
        key = row["flaps"], row["speed"]
        if ((identity and identity != current) or key not in remaining
                or (row["weight"], row["cg"]) != load):
            raise ValueError("Incompatible or duplicate trim point")
        remaining.remove(key)
        identity = current
        rows.append(dict(label=name, **row))
    return dict(identity=identity, windows=rows, missing=sorted(remaining))


def interpolate(points, field, target, *, reciprocal=False):
    """Adjacent measured points only. Preserve the order of the commanded speeds."""
    if len(points) != 3 or any(not 0 < a[field] < b[field] for a, b in pairwise(points)):
        raise ValueError("Expected three increasing observations")
    for a, b in pairwise(points):
        lo, hi = a[field], b[field]
        if lo <= target <= hi:
            ratio = (target-lo)/(hi-lo)
            if reciprocal:
                ratio *= hi/target
            return a["relative_deg"]+ratio*(b["relative_deg"]-a["relative_deg"])
    raise ValueError("Comparison would require extrapolation")


def pressure_comparison(cards):
    """Compare each flap setting at 90 KIAS and the pressure for 90 KEAS."""
    cards = list(cards)
    if not cards:
        raise ValueError("Missing comparison flights")
    args = cards[0][1]["args"]
    load = args["weight"], args["cg"]
    data = evaluate(cards, load=load)
    if data["missing"]:
        raise ValueError("Need the full three-speed series")
    pressure = .5*1.225*(90*1852/3600)**2
    results = {}
    for phase in ("fixed", "centered"):
        groups = [[r[phase] for r in sorted(data["windows"], key=lambda w: w["speed"])
                   if r["flaps"] == flap] for flap in (0, 50, 100)]
        estimates = {}
        for label, key, target in (("indicated", "kias", 90.), ("pressure", "q_pa", pressure),
                                   ("inverse_pressure", "q_pa", pressure)):
            angles = [interpolate(g, key, target, reciprocal=label == "inverse_pressure")
                      for g in groups]
            estimates[label] = dict(angles=angles, half=angles[0]-angles[1], full=angles[0]-angles[2])
        results[phase] = estimates
    return dict(identity=data["identity"], load=load, q_pa=pressure, phases=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+", help="balance maneuver.json recordings")
    parser.add_argument("--compare-arm", action="store_true",
                        help="Pass one normal recording followed by its zero-arm diagnostic")
    parser.add_argument("--pressure", action="store_true",
                        help="Interpolate flap differences at equal indicated speed and dynamic pressure")
    args = parser.parse_args()
    if args.pressure:
        if args.compare_arm:
            parser.error("Use the ordinary trim flights without arm diagnostics")
        result = pressure_comparison((p.parent.name, json.loads(p.read_bytes())) for p in args.files)
    elif args.compare_arm:
        if len(args.files) != 2:
            parser.error("The arm comparison needs two recordings")
        result = compare_arm(*(json.loads(p.read_bytes()) for p in args.files))
    else:
        result = evaluate((p.parent.name, json.loads(p.read_bytes())) for p in args.files)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(2 if result.get("missing") else 0)
