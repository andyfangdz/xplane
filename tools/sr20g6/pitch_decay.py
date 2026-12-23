"""Pair opposite pitch pulses. Identify oscillations in the response, not climb drift."""
import argparse
from itertools import pairwise
import json
import math
from pathlib import Path
from statistics import fmean

from maneuver_checks import check_setup, offset_m, t


def span(values):
    return max(values) - min(values)


def turning_points(series, step=.25, threshold=.15):
    """Reversal times after one second of smoothing and a noise dead band."""
    values = [fmean(series[max(0, i-2):i+3]) for i in range(len(series))]
    trend, peak = 0, 0
    turns = []
    for i, y in enumerate(values):
        if not trend:
            if abs(y-values[0]) >= threshold:
                trend = 1 if y > values[0] else -1
                peak = i
        elif trend*(y-values[peak]) >= 0:
            peak = i
        elif trend*(y-values[peak]) < -threshold:
            turns.append((step*peak, values[peak]))
            trend, peak = -trend, i
    return turns


def response(series):
    """A pair of matched runs suppresses common drift as pressure altitude rises."""
    turns = turning_points(series)
    periods = [b[0]-a[0] for a, b in zip(turns, turns[2:])]
    swings = [abs(b[1]-a[1]) for a, b in zip(turns, turns[1:])]
    spans = [span(series[i:i+121]) for i in (0, 120, 240)]
    # Reject a ratio for a very small or shifted first peak. A period
    # needs two peaks in the same direction, one cycle apart.
    ratios = [b[1]/a[1] for a, b in zip(turns, turns[2:])
              if a[1]*b[1] > 0. and abs(a[1]) >= .15]
    return dict(turns=turns, periods_s=periods, swings_kt=swings, spans_kt=spans,
                cycle_ratios=ratios,
                final_to_first=spans[-1]/spans[0] if spans[0] > .1 else None)


def sample(rows, key):
    """Resample a complete 90 s record without extrapolating or filling gaps."""
    t0 = rows[0]["time"]
    if (not 90 <= rows[-1]["time"]-t0 <= 90.25
            or any(not 0 < b["time"]-a["time"] <= .25 for a, b in pairwise(rows))):
        raise ValueError("Short release, clock reset or incomplete sampling")
    result, i = [rows[0][key]], 1
    for n in range(1, 361):
        stamp = t0 + n*.25
        while rows[i]["time"] < stamp:
            i += 1
        a, b = rows[i-1:i+1]
        u = (stamp-a["time"])/(b["time"]-a["time"])
        result.append(a[key] + u*(b[key]-a[key]))
    return result


def pulse(card, *, reference=False):
    check_setup(card)
    a = card["args"]
    if (card["mode"] != "stability" or card["status"] != "observation_pending_log_review"
            or a["acf"] != card["acf"] or a["version"] != card["version"]
            or a["baseline"] or card.get("settings_before")
            or a["set"] or a["ramp"] or a["pulse"] not in ((0.,) if reference else (-.04, .04))
            or a["kias"] != 95.
            or a["flaps"] or a["trim"] != .16 or a.get("release_seconds") != 90.):
        raise ValueError("Expected fixed-trim 90-second pulse test")
    stick = card["summary"]["points"]["100"]["elevator"]["mean"]
    pulse = [r for r in card["trace"] if r["phase"] == "pulse"]
    free = [r for r in card["trace"] if r["phase"] == "release"]
    before = [r for r in card["trace"] if r["phase"] == "climb_100"]
    if not before or not pulse or not free or card["trace"][-len(pulse)-len(free)-1:] != [before[-1], *pulse, *free]:
        raise ValueError("Missing input or response")
    length = pulse[-1]["time"]-before[-1]["time"]
    if (not 1.5 <= length <= 1.75 or not abs(before[-1]["kias"]-100.) <= .8
            or not math.isfinite(before[-1]["alt_ft"]) or not math.isfinite(stick)
            or any(not 0 < y["time"]-x["time"] <= .25 for x, y in pairwise([before[-1], *pulse]))
            or any(not abs(s["elevator"]-stick-a["pulse"]) <= .002 for s in pulse)
            or any(not abs(s["elevator"]-stick) <= .002 for s in free)):
        raise ValueError("Invalid entry, applied pulse or stick drift")
    cg = offset_m(a["weight"], a["cg"])
    for r in pulse+free:
        if not (r["active"] and r["coupled"] and not r["conflict"] and r["version"] == card["version"]
                and r["lock"] == r["prop_override"] == r["throttle_override"] == 1
                and r["sim_rate"] == r["ground_rate"] == 1 and r["actual_rate"] > 0.
                and not r["servos"] and not r["path_override"] and not r["paused"]
                and r["wind_mps"] < .5 and r["flaps"] < .005 and abs(r["trim"]-.16) < .002
                and r["throttle"] >= .999 and r["running"] and not r["warning"] and r["stalled"] < .12
                and abs(r["bank"]) < 10 and abs(r["cg_offset_m"]-cg) < .005
                and abs(r["kg"]/t.KG-a["weight"]) < 10 and math.isfinite(r["kias"])
                and math.isfinite(r["alt_ft"])):
            raise ValueError("Invalid aircraft or flight condition")
    rows = [pulse[-1]] + free
    speeds = sample(rows, "kias")
    # The original short test ends on the first sample at or after 18 s.
    # Preserve that measurement and show the later excursion separately.
    elapsed = lambda r: r["time"]-rows[0]["time"]
    early = rows[:1+next(i for i, r in enumerate(rows) if elapsed(r) >= 18.)]
    outside = next((elapsed(r) for r in rows if abs(r["kias"]-100.) > 5.), None)
    return dict(pulse_s=length, entry_kias=before[-1]["kias"], stick=stick, entry_ft=before[-1]["alt_ft"],
                min_kias=min(r["kias"] for r in rows), max_kias=max(r["kias"] for r in rows),
                min_first_18=min(r["kias"] for r in early), max_first_18=max(r["kias"] for r in early),
                first_outside_s=outside, peak_speed_s=elapsed(max(rows, key=lambda r: r["kias"])),
                height_gain_ft=rows[-1]["alt_ft"]-rows[0]["alt_ft"], kias=speeds)


def compare_reference(push, pull, reference):
    """Where would the speed go without either input?

    Keep the independent unperturbed climb alongside the paired signal.
    The latter cancels common drift only to the extent the two starting
    points agree and the response is symmetric.
    """
    series = (push, pull, reference)
    if (span([r["entry_ft"] for r in series]) > 30.
            or span([r["entry_kias"] for r in series]) > .8
            or span([r["stick"] for r in series]) > .01):
        raise ValueError("Reference entry does not match the two pulses")
    plain = reference["kias"]
    mean = [(a+b)*.5 for a, b in zip(push["kias"], pull["kias"], strict=True)]
    difference = [y-x for x, y in zip(plain, mean, strict=True)]
    peak = max(range(len(plain)), key=pull["kias"].__getitem__)
    return dict(stick_span=span([r["stick"] for r in series]),
                entry_ft_span=span([r["entry_ft"] for r in series]),
                entry_kt_span=span([r["entry_kias"] for r in series]),
                mean_minus_reference_rms_kt=math.sqrt(fmean(v*v for v in difference)),
                largest_difference_kt=max(difference, key=abs), reference_end_kt=plain[-1],
                pair_mean_end_kt=mean[-1], pull_peak_s=peak*.25, pull_peak_kt=pull["kias"][peak],
                reference_at_peak_kt=plain[peak], pull_minus_reference_kt=pull["kias"][peak]-plain[peak])


def evaluate(cards, *, reference=None):
    pair, identity = {}, None
    for name, card in cards:
        a = card["args"]
        current = (card["version"], card["acf"], card["script_sha256"], a["weight"], a["cg"])
        if identity and current != identity or a["pulse"] in pair:
            raise ValueError("Mismatched or repeated run")
        identity = current
        pair[a["pulse"]] = dict(card=name, **pulse(card))
    if pair.keys() != {-.04, .04}:
        raise ValueError("Both pulse directions required")
    push, pull = pair[-.04], pair[.04]
    if abs(push["stick"]-pull["stick"]) > .01:
        raise ValueError("Different starting equilibria")
    extra = {}
    if reference is not None:
        name, card = reference
        a = card["args"]
        if (card["version"], card["acf"], card["script_sha256"], a["weight"], a["cg"]) != identity:
            raise ValueError("Reference aircraft, loading or pilot mismatch")
        plain = dict(card=name, **pulse(card, reference=True))
        extra["comparison"] = compare_reference(push, pull, plain)
        plain.pop("kias")
        extra["reference"] = plain
    delta = [(a-b)/2. for a, b in zip(push.pop("kias"), pull.pop("kias"), strict=True)]
    return dict(identity=identity, push=push, pull=pull, half_difference=response(delta), **extra)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", type=Path, nargs=2, help="A matched pair of maneuver.json files")
    p.add_argument("--reference", type=Path, help="Optional separate 90-second climb with --pulse 0")
    args = p.parse_args()
    ref = (args.reference.parent.name, json.loads(args.reference.read_bytes())) if args.reference else None
    result = evaluate(((path.parent.name, json.loads(path.read_bytes())) for path in args.files), reference=ref)
    print(json.dumps(result, indent=2, allow_nan=False))
