"""Score every stall, including outliers. Simulator development only."""
import argparse
from collections import Counter
import json
from math import cos, isfinite, radians
from pathlib import Path
from statistics import mean

from airframe import EMPTY_FS
from maneuver_checks import check_setup, offset_m
from maneuvers import broke, c, poh_stall, recovery_clear, stall_entry_kias, t, wrap


def cases():
    """(weight, loading, lever, flap percentage, bank, aileron) in flight order."""
    for repeat in range(3):
        for lever in (0., .5, .75, 1.):
            for weight, cg in ((3150, "fwd"), (2600, "aft"), (2600, "fwd"), (3150, "aft")):
                yield weight, cg, lever, 0, 0, 0
        for flaps in (50, 100):
            for cg in ("aft", "fwd"):
                yield 3150, cg, 0., flaps, 0, 0
    for flaps in (50, 100):
        for cg in ("aft", "fwd"):
            yield 2600, cg, 0., flaps, 0, 0
            yield 3150, cg, .5, flaps, 0, 0
    for cg in ("aft", "fwd"):
        for flaps, lever in ((0, 0.), (50, 0.), (100, 0.), (0, .75)):
            for bank in (-30, 30):
                yield 3150, cg, lever, flaps, bank, 0
    for flaps, lever in ((0, 0.), (0, .75), (50, 0.), (100, 0.)):
        for aileron in (-.5, .5):
            yield 3150, "aft", lever, flaps, 0, aileron


def configuration(a):
    return tuple(a[k] for k in ("weight", "cg", "power", "flaps", "bank", "aileron"))


def check_envelope(card, approach, hold, rec):
    """Validate the flown test, independently of pass or miss."""
    a = card["args"]
    check_setup(card)
    if (configuration(a) not in set(cases()) or not a["onset_recovery"] or not a["confirm_recovery"]
            or a.get("limit_study") or (a.get("track_turn") and not a["bank"])
            or a["version"] != card["version"] or a["acf"] != card["acf"]):
        raise ValueError("Unexpected envelope card, aircraft or pilot")
    entry = card["entries"][-1]
    target = stall_entry_kias(a["flaps"], a["bank"], a["pull"])
    if (not abs(entry["kias"]-target) < 2 or not abs(entry["bank"]-a["bank"]) < 2
            or not abs(entry["beta"]) < 2 or not abs(entry["fpm"]) < 300
            or entry["phase"] != "entry" or not approach or entry not in card["trace"]):
        raise ValueError("Unstable or mismatched entry")
    measured = approach + hold + rec
    if (not rec or measured != card["trace"][-len(measured):] or card["unloaded"] not in rec
            or card.get("warning") != next((r for r in approach if r["warning"]), None)
            or any(not isfinite(r[k]) for r in measured for k in
                   ("alt_ft", "alpha", "P", "Q", "g", "shaft_w", "warning", "prop_override", "throttle_override"))
            or any(r["prop_override"] != 1 or r["throttle_override"] != 1 for r in measured)):
        raise ValueError("Incomplete phases, warning, unload or engine control")
    if any(abs(r["throttle"]-1.) > .002 for r in rec[1:]):
        raise ValueError("Incorrect recovery power")
    brk = approach[-1]
    if not (broke(brk, 1/cos(radians(a["bank"])), a["bank"])
            or (brk["stalled"] >= .12 and brk["fpm"] < -800 and brk["time"]-approach[0]["time"] > 3)):
        raise ValueError("Break not supported by separation and motion")
    first_unload = next((r for r in rec if (r["stalled"] < .03 or r["alpha"] < brk["alpha"]-4)
                         and r["kias"] > brk["kias"]+5), None)
    if first_unload != card["unloaded"]:
        raise ValueError("Unload does not match the trace")


def score(card, *, envelope=False):
    """Recompute the hold excursions and check the full recovery from the raw trace."""
    a = card["args"]
    if (card["mode"] != "stall" or card["status"] != "observation_pending_log_review"
            or a["set"] or card["restore_errors"] or not card["after"][t.PAUSED] or card["after"][c.LOCK]):
        raise ValueError("Expected a completed and restored maneuver at default settings")
    if (a["trim"], a["rate"], a["pull"], a["hold"]) != (.16, 1, None, 1.5):
        raise ValueError("Expected the fixed trim, 1 kt/s approach and 1.5 s hold")
    weight, cg, power, flaps, bank, pulse = configuration(a)
    if not envelope and configuration(a) != (3150, "aft", .75, 0, 0, 0):
        raise ValueError("Expected the nominal 3150 lb aft, clean, 0.75 lever stall")
    brk = card["break"]
    rows = [r for r in card["trace"] if r["phase"] in ("approach", "hold", "recovery")]
    hold = [r for r in rows if r["phase"] == "hold"]
    if (len(hold) < 2 or not 1.5 <= hold[-1]["time"]-brk["time"] <= 1.71
            or any(not 0 < r["time"]-prev["time"] <= .21 for prev, r in zip(rows, rows[1:]))):
        raise ValueError("Incomplete hold or trace gap")
    # The tighter turn pilot neutralizes both axes immediately. In earlier
    # recordings the first hold sample triggers the neutral command.
    steady = hold if a.get("track_turn") else hold[1:]
    if any(abs(r["aileron"]-pulse) > .002 or abs(r["rudder"]) > .002
           or abs(r["elevator"] - brk["elevator"]) > .002 or abs(r["throttle"]-power) > .002
           for r in steady):
        raise ValueError("Unexpected controls during the fixed hold")
    if any(r["version"] != card["version"] or not r["active"] or not r["running"] or not r["coupled"]
           or r["conflict"] or r["paused"] or r["servos"] or r["path_override"] or r["lock"] != 1
           or abs(r["kg"]/t.KG - weight) >= 10 or abs(r["trim"]-.16) >= .002 or abs(r["flaps"]-flaps/100) > .005
           or r["wind_mps"] >= .5 for r in rows):
        raise ValueError("Control ownership, loading or configuration changed")
    approach = [r for r in rows if r["phase"] == "approach"]
    if (len(approach) < 2 or approach[-1] != brk or not card.get("unloaded")
            or any(abs(r["throttle"]-power) > .002 for r in approach[1:])):
        raise ValueError("Missing break, unload or approach power")
    if any(not isfinite(r[k]) for r in rows for k in
           ("time", "bank", "hdg", "kias", "kcas", "stalled", "fpm", "kg", "trim", "throttle", "cg_offset_m",
            "aileron", "rudder", "elevator", "flaps", "wind_mps")):
        raise ValueError("Invalid stall telemetry")
    expected = offset_m(weight, cg)
    if any(abs(r["cg_offset_m"] - expected) >= .005 for r in rows):
        raise ValueError("Incorrect CG for the selected loading")
    rec = [r for r in rows if r["phase"] == "recovery"]
    if envelope:
        check_envelope(card, approach, hold, rec)
    pre_bank = max(abs(r["bank"]-bank) for r in approach)
    rate = (approach[0]["kias"] - brk["kias"]) / (brk["time"] - approach[0]["time"])
    roll = max(abs(r["bank"] - brk["bank"]) for r in hold)
    heading = max(abs(wrap(r["hdg"] - brk["hdg"])) for r in hold)
    margin = card["warning"]["kias"] - brk["kias"] if card.get("warning") else 0.
    clear_since = confirmed = None
    attached = returned = False
    for r in rows:
        if r["phase"] != "recovery" or r["time"] < card["unloaded"]["time"]:
            continue
        attached |= r["stalled"] < .03
        returned |= attached and r["stalled"] >= .12
        if not recovery_clear(r):
            clear_since = None
        elif clear_since is None:
            clear_since = r["time"]
        elif r["time"] - clear_since >= 2. and confirmed is None:
            confirmed = r["time"] - brk["time"]
    failures = []
    secondary = card["summary"]["secondary_stall"]
    extra = {}
    if envelope:
        secondary = any(r["alpha"] >= brk["alpha"]-1 for r in rec if r["time"] > card["unloaded"]["time"])
        # The command is deliberate. Measure its direction, not spontaneous wing drop.
        response = mean(r["P"] for r in hold if r["time"]-brk["time"] >= .3) if pulse else None
        # Keep the two loading labels for comparison with 1.31. The front seats
        # at gross produce FS 146.12, not the FS 141.1 forward envelope limit.
        metric = "kias" if bank else "kcas"
        ref = poh_stall(flaps, abs(bank), cg)[metric] if weight == 3150 and power == 0 else None
        delta = brk[metric]-ref if ref is not None else None
        direction = 1 if bank >= 0 else -1
        # The screen is an angle from level, not an extra 60 degrees
        # beyond the turn at the break. Keep the additional roll separate.
        into = max(direction*r["bank"] for r in [brk, *hold, *rec])
        opposite = max(0., max(-direction*r["bank"] for r in [brk, *hold, *rec]))
        separated = max(sum(1 for i in r["separated_elements"] if i//10 in (4, 5) and 1 <= i%10 <= 5)
                        for r in approach+hold)
        extra = dict(case=configuration(a), kias=brk["kias"], arm_in=EMPTY_FS+brk["cg_offset_m"]/.0254,
                     track_turn=bool(a.get("track_turn")), pre_hold_aileron=max(abs(r["aileron"]) for r in approach),
                     kcas_delta=brk["kcas"]-poh_stall(flaps, abs(bank), cg)["kcas"] if ref is not None else None,
                     shaft_hp=brk["shaft_w"]/745.7, reference=ref, metric=metric, error_kt=delta,
                     hold_rate_dps=response, separated_aileron_elements=separated,
                     loss_ft=brk["alt_ft"]-min(r["alt_ft"] for r in hold+rec),
                     peak_bank_deg=max(abs(r["bank"]) for r in [brk, *hold, *rec]),
                     additional_roll_deg=into-direction*brk["bank"] if bank else None,
                     into_deg=into if bank else None, opposite_deg=opposite if bank else None)
        if delta is not None and abs(delta) > 3.:
            failures.append("break speed")
        if bank and (into > 60 or opposite > 30):
            failures.append("turning roll")
        if pulse and pulse*response <= 0:
            failures.append("aileron direction")
    for failed, label in ((pre_bank > 3, "pre-break bank"), (not .1 <= rate <= 1.5, "entry rate"),
                          (not bank and not pulse and roll > 15, "roll"),
                          (not bank and not pulse and heading > 15, "heading"),
                          (margin < 5 or (not power and margin > 10), "warning"),
                          (confirmed is None or confirmed > 15., "sustained recovery"),
                          (secondary, "secondary stall"),
                          (returned, "renewed separation")):
        if failed:
            failures.append(label)
    return dict(kcas=brk["kcas"], pre_bank_deg=pre_bank, rate_kt_s=rate,
                bank_at_break_deg=brk["bank"], roll_deg=roll, heading_deg=heading,
                warning_kt=margin, confirmed_s=confirmed, failures=failures, **extra)


def evaluate(cards, *, envelope=False, turns=False):
    results, seen = [], set()
    traces = set()
    pilots = set()
    envelope = envelope or turns
    identity = None
    for name, card in cards:
        key = (card["acf"], card["version"], card["args"].get("onset_recovery", False))
        if envelope:
            key += (card["script_sha256"],)
            if card["args"]["bank"]:
                pilots.add(bool(card["args"].get("track_turn")))
            elif turns:
                raise ValueError("Unexpected straight stall in the turns-only series")
            if len(pilots) > 1:
                raise ValueError("Do not mix turning stall pilots")
        identity = identity or key
        if key != identity:
            raise ValueError("Mixed installations, versions, scripts or pullout techniques")
        if name in seen:
            raise ValueError("Duplicate run")
        seen.add(name)
        if envelope:
            # Moving a recording to a differently named folder must not turn
            # one stall into three repetitions. Use samples, not the file path.
            signature = tuple((r["time"], r["kias"], r["bank"], r["hdg"], r["kg"], r["throttle"])
                              for r in card["trace"] if r["phase"] in ("approach", "hold", "recovery"))
            if signature in traces:
                raise ValueError("Repeated stall trace")
            traces.add(signature)
        results.append(dict(card=name, **score(card, envelope=envelope)))
    if envelope:
        required = Counter(case for case in cases() if not turns or case[4])
        missing = list((required-Counter(r["case"] for r in results)).elements())
        return dict(identity=identity, runs=results, missing=missing,
                    passed=not missing and all(not r["failures"] for r in results))
    if len(results) < 3:
        raise ValueError("Supply at least three independent powered stalls")
    rolls = [r["roll_deg"] for r in results]
    return dict(version=identity[1], onset_recovery=identity[2], runs=results,
                mean_roll_deg=mean(rolls), max_roll_deg=max(rolls),
                passed=all(not r["failures"] for r in results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--envelope", action="store_true", help="Require the complete loading, turn and pulse series")
    mode.add_argument("--turns", action="store_true", help="Require just the 16 turning cases")
    parser.add_argument("cards", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        report = evaluate(((str(p.resolve()), json.loads((p/"maneuver.json").read_bytes())) for p in args.cards),
                          envelope=args.envelope, turns=args.turns)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, TypeError, KeyError, ValueError, ArithmeticError, IndexError) as exc:
        parser.error(str(exc))
    raise SystemExit(int(not report["passed"]))
