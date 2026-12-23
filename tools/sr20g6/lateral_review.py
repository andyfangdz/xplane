"""Replay roll reversals and stepped sideslips from raw pilot and surface samples."""
import argparse
from collections import Counter
import itertools
import json
import math
from pathlib import Path
from statistics import mean

import maneuvers as m
from maneuver_checks import centered_entry, check_setup, offset_m


def steady_entry(rows, end, start, config, side, lever):
    """Validate the full final three seconds before a fixed-power reversal."""
    if not rows or rows[-1] != end or not 0 < start["time"]-end["time"] <= .21:
        raise ValueError("Gap at reversal entry")
    i = len(rows)-1
    while i and end["time"]-rows[i]["time"] < 3.:
        i -= 1
    window = rows[i:]
    if (end["time"]-window[0]["time"] < 3.
            or any(not 0 < b["time"]-a["time"] <= .21 for a, b in zip(window, window[1:]))
            or any(not m.steady_turn(s, m.ROLL_CONFIG[config], side, lever) for s in window)):
        raise ValueError("Unsteady fixed-power turn entry")


def validate(card, centered=False):
    a = card["args"]
    if (card["status"] != "observation_pending_log_review" or a.get("set") or card.get("settings")
            or ("set" not in a and card["version"] >= 131)
            or card["mode"] not in ("roll", "slip") or card["mode"] != a["mode"]
            or (a["weight"], a["cg"], a["trim"]) != (3150, "aft", .16)
            or a["acf"] != card["acf"] or a["version"] != card["version"]):
        raise ValueError("Expected a completed unmodified 3150 lb rear roll or slip")
    check_setup(card)
    roll = card["mode"] == "roll"
    if bool(a.get("center_entry")) != centered:
        raise ValueError("Unexpected trim technique")
    trim = .16
    if centered:
        if not roll or a.get("roll_lever") is not None or a["config"] not in ("takeoff", "approach"):
            raise ValueError("Expected a reversal at measured climb or approach power")
        datum = centered_entry(card, m.ROLL_CONFIG[a["config"]]["kias"], a["config"] == "takeoff")
        trim = datum["trim"]
        after = card["trace"][card["trace"].index(datum)+1:]
        if any(not abs(r["trim"]-trim) < .001 or not abs(r["throttle"]-datum["throttle"]) < .002
               for r in after[1:]):
            raise ValueError("Power or trim changed after the reference entry")
    flaps = m.ROLL_CONFIG[a["config"]]["flaps"] if roll else a["flaps"]
    ignore = ("entry", "approach") if centered else ("entry",)
    phases = {k: list(g) for k, g in itertools.groupby(card["trace"], lambda r: r["phase"]) if k not in ignore}
    expected = ["roll+1", "roll-1"] if roll else [f"slip{i/4:.2f}" for i in range(5)]
    if (list(phases) != expected or sum(map(len, phases.values())) != sum(
            r["phase"] not in ignore for r in card["trace"]) or len(card["entries"]) != (2 if roll else 1)):
        raise ValueError("Missing, duplicate or disordered maneuver phase")
    fields = ("time", "bank", "P", "kias", "beta", "throttle", "flaps", "fpm", "trim", "kg",
              "cg_offset_m", "wind_mps", "aileron", "rudder", "hdg", "stalled", "rpm")
    for rows in phases.values():
        if len(rows) < 4 or any(not 0 < r["time"]-p["time"] <= .21 for p, r in zip(rows, rows[1:])):
            raise ValueError("Missing samples or time gap")
        for r in rows:
            if (not all(math.isfinite(r[k]) for k in fields)
                    or r["version"] != a["version"] or r["paused"] or r["servos"] or r["path_override"]
                    or not all(r[k] == 1 for k in ("active", "lock", "running", "prop_override", "throttle_override"))
                    or (a["version"] >= 137 and (r["coupled"] != 1 or r["conflict"]))
                    or abs(r["kg"]/m.t.KG-3150) >= 10 or abs(r["cg_offset_m"]-offset_m(3150, "aft")) > .005
                    or r["wind_mps"] >= .5 or abs(r["flaps"]-flaps/100) > .005 or abs(r["trim"]-trim) >= .002):
                raise ValueError("Loading, configuration or controls changed")
    if roll and (centered or a.get("roll_lever") is not None):
        lever = datum["throttle"] if centered else a["roll_lever"]
        holds = [list(group) for phase, group in itertools.groupby(card["trace"], lambda r: r["phase"])
                 if phase == "entry"]
        if card.get("entry_feedback") != "attitude_rates" or len(holds) != 2:
            raise ValueError("Missing fixed-power turn entry records")
        for side, hold, end, turn in zip((-1, 1), holds, card["entries"], phases.values(), strict=True):
            steady_entry(hold, end, turn[0], a["config"], side, lever)
    return phases


def reversal(rows, side, config, coordinated, fixed):
    """Keep the original upper crossing sample as the test value. Also report the bracket."""
    first, last = rows[0], rows[-1]
    if (abs(first["bank"]+30*side) > 2.5 or abs(first["kias"]-m.ROLL_CONFIG[config]["kias"]) > 2.5
            or last["bank"]*side < 30 or any(r["bank"]*side >= 30 for r in rows[:-1])):
        raise ValueError("Incorrect bank entry, speed or terminal sample")
    for prev, r in zip(rows, rows[1:]):
        rudder = m.clamp(-.05*prev["beta"], -1., 1.) if coordinated else 0.
        if abs(r["aileron"]-side) > .002 or abs(r["rudder"]-rudder) > .002:
            raise ValueError("Unexpected roll or rudder command")
    power = first["throttle"] if fixed is None else fixed
    if any(abs(r["throttle"]-power) > .002 for r in rows):
        raise ValueError("Lever changed during the reversal")
    lower, upper = (r["time"]-first["time"] for r in rows[-2:])
    limit = m.ROLL_TIME_LIMIT.get(config)
    late = limit is not None and upper > limit
    near = limit is not None and abs(upper-limit) < upper-lower
    return dict(direction="right" if side > 0 else "left", config=config, coordinated=coordinated,
                lever=power, fixed=fixed, kias=first["kias"], entry_fpm=first["fpm"],
                rpm=first["rpm"], bank=first["bank"], peak_rate=max(abs(r["P"]) for r in rows),
                adverse_beta=max(-side*r["beta"] for r in rows), lower_s=lower, seconds=upper,
                limit_s=limit, margin_under_one_sample=near,
                straddles=limit is not None and lower <= limit < upper,
                failures=(["roll time"] if late else []) +
                         (["stall margin"] if any(r["warning"] or r["stalled"] >= .12 for r in rows) else []))


def roll_surfaces(rows, side):
    """Read actual surface travel after the command and delivered shaft power."""
    held = rows[1:]
    if (not held or side not in (-1, 1) or any(
            not all(math.isfinite(r[k]) for k in ("ail_l", "ail_r", "rud_deg", "shaft_w", "beta", "P"))
            for r in held)):
        raise ValueError("Invalid roll surface observation")
    return dict(samples=len(held), max_aileron_error_deg=max(
        max(abs(r["ail_l"]-12.5*side), abs(r["ail_r"]+12.5*side)) for r in held),
        peak_rudder_deg=max(abs(r["rud_deg"]) for r in held),
        mean_hp=mean(r["shaft_w"] for r in held)/745.699872,
        mean_kias=mean(r["kias"] for r in held),
        mean_rate=mean(side*r["P"] for r in held),
        mean_adverse_beta=mean(-side*r["beta"] for r in held))


def energy_rate(rows):
    """Change in geometric height plus kinetic energy height, in ft/min."""
    if (len(rows) < 2 or any(not math.isfinite(r["elevation_m"]) or
                             not 0 < r["tas_mps"] < 200 for r in rows)
            or any(not 0 < b["time"]-a["time"] <= .21 for a, b in zip(rows, rows[1:]))):
        raise ValueError("Invalid speed, height or clock in slip window")
    a, b = rows[0], rows[-1]
    seconds = b["time"]-a["time"]
    geometric = (b["elevation_m"]-a["elevation_m"])/seconds/.00508
    kinetic = (b["tas_mps"]**2-a["tas_mps"]**2)/(2*9.80665*seconds*.00508)
    return dict(seconds=seconds, geometric_fpm=geometric, kinetic_fpm=kinetic,
                energy_fpm=geometric+kinetic, tas_change_mps=b["tas_mps"]-a["tas_mps"])


def slip(phases, entry, side, flaps):
    steps = []
    for i, rows in enumerate(phases.values()):
        target = side*i/4
        if (not 9 <= rows[-1]["time"]-rows[0]["time"] < 9.21
                or any(abs(r["throttle"]-entry["throttle"]) > .002 or abs(r["rudder"]-target) > .002
                       for r in rows[1:])):
            raise ValueError("Incorrect rudder schedule, power or duration")
        window = [r for r in rows if r["time"]-rows[0]["time"] >= 4]
        step = {k: mean(r[k] for r in window) for k in ("kias", "aileron", "bank", "beta", "fpm")}
        step.update(energy_rate(window))
        # A good steady mean can hide a roll-axis stop during the
        # rudder change. Keep the original score and expose both intervals.
        errors = [m.wrap(r["hdg"]-entry["hdg"]) for r in window]
        hits = [abs(r["aileron"]) >= .999 for r in rows]
        longest = 0.
        start = None
        for hit, row in zip(hits, rows):
            if hit:
                if start is None:
                    start = row["time"]
                longest = max(longest, row["time"]-start)
            else:
                start = None
        step.update(rudder=target, heading_error=mean(errors),
                    heading_span=max(errors)-min(errors),
                    peak_heading_error=max(abs(m.wrap(r["hdg"]-entry["hdg"])) for r in rows),
                    peak_aileron=max(abs(r["aileron"]) for r in rows),
                    window_peak_aileron=max(abs(r["aileron"]) for r in window),
                    stop_samples=sum(hits), window_stop_samples=sum(hits[-len(window):]),
                    longest_stop_observed_s=longest)
        steps.append(step)
    errors = []
    if not m.slip_without_reversal(steps):
        errors.append("reversal")
    margin = 1-max(abs(r["aileron"]) for r in steps)
    if margin <= .001:
        errors.append("aileron stop")
    if any(r["warning"] or r["stalled"] >= .12 for rows in phases.values() for r in rows):
        errors.append("stall margin")
    return dict(flaps=flaps, side=side, steps=steps, aileron_margin=margin,
                drift=max(abs(r["heading_error"]) for r in steps),
                stop_samples=sum(r["stop_samples"] for r in steps),
                window_stop_samples=sum(r["window_stop_samples"] for r in steps),
                window_sample_margin=1-max(r["window_peak_aileron"] for r in steps),
                energy_loss_fpm=steps[0]["energy_fpm"]-steps[-1]["energy_fpm"],
                sink_increase_fpm=steps[0]["fpm"]-steps[-1]["fpm"], failures=errors)


def cases(fixed=False, centered=False):
    """Configuration, rudder feedback, lever. An empty lever uses the level pilot."""
    if centered:
        if fixed:
            raise ValueError("Choose either measured trim or the separate fixed-lever series")
        for name in ("takeoff", "approach"):
            for coord in (False, True, True, True):
                yield ("roll", name, coord, None)
        return
    for name in ("cruise", "takeoff", "approach"):
        for lever in ({"cruise": (.72,), "takeoff": (1.,), "approach": (.63, .30)}[name] if fixed else (None,)):
            for coord in (False, True):
                yield ("roll", name, coord, lever)
            if fixed and name != "cruise":
                yield ("roll", name, False, lever)
                yield ("roll", name, False, lever)
    if not fixed:
        for flap in (0, 50, 100):
            for side in (-1, 1):
                yield ("slip", flap, side)


def evaluate(cards, fixed=False, centered=False):
    identity, rolls, slips, traces = None, [], [], set()
    expected = Counter(cases(fixed, centered))
    for name, card in cards:
        current = card["acf"], card["version"], card["script_sha256"]
        identity = identity or current
        if current != identity:
            raise ValueError("Different aircraft or pilot")
        phases = validate(card, centered)
        a = card["args"]
        readings = tuple((r["time"], r["bank"], r["kias"], r["P"]) for rows in phases.values() for r in rows)
        if readings in traces:
            raise ValueError("Duplicate flight trace")
        traces.add(readings)
        if card["mode"] == "roll":
            key = "roll", a["config"], a["coordinate"], a.get("roll_lever")
            lever = card["trimmed_entry"]["throttle"] if centered else key[-1]
            for side, rows in zip((1, -1), phases.values(), strict=True):
                result = reversal(rows, side, *key[1:3], lever)
                if card["version"] >= 137:
                    result["surfaces"] = roll_surfaces(rows, side)
                rolls.append(dict(card=name, trim=rows[0]["trim"], **result))
        else:
            key = "slip", a["flaps"], a["side"]
            slips.append(dict(card=name, **slip(phases, card["entries"][0], a["side"], a["flaps"])))
        if key not in expected:
            raise ValueError("Unexpected exercise")
        expected[key] -= 1
    missing = list(expected.elements())
    return dict(identity=identity, rolls=rolls, slips=slips, missing=missing,
                passed=not missing and all(not r["failures"] for r in rolls+slips))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cards", type=Path, nargs="+", help="Individual roll or slip directories")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--fixed", action="store_true", help="Require the separate fixed-lever series")
    mode.add_argument("--centered", action="store_true", help="Require reversals at measured straight-flight trim")
    args = p.parse_args()
    report = evaluate(((str(f), json.loads((f/"maneuver.json").read_bytes())) for f in args.cards),
                      args.fixed, args.centered)
    print(json.dumps(report, indent=2, allow_nan=False))
    raise SystemExit(int(not report["passed"]))
