"""Compare entire monitored 1.38 runway series. Keep every repeat and rejection.

This is an offline supplement to runway_gate. It requires the 58 normal
tests and the five accelerated screens, preserved in two or more logs or
in one uninterrupted session. It never substitutes another takeoff.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PureWindowsPath

import rebound_replay
import runway_gate as gate
from runway_limits import pilot_id
import startup_review

PROBE = "c03fd5b9f238d3bf09409678bc79de326f6d4f815c48423934067209d9e84584"
AIRCRAFT = "6216e72c56801510d89343be30e41c3a8d8cd9edaa893928a15a82430ff2e868"
PLUGINS = {
    "q138k": "30e4e0bbf01c9a181ebb6c10352397ef8999c578d9cf28febadeaffda724accf",
    "q138v": "ffd42390a2b9ae94e738fd6a8fdd673127852d95029f4e1393d107c1549051a4",
    "q138y": "074d00e70f9cb786e090ddb35f2a1a5d390061dd6c11039a71aa9e7391c364d9",
    "q138z": "696528167a287611f360320dc55c333f6ffe58a8690729d573dfa1e793b9ee82",
    "q138u": "164ce7044484d8343299e3090d1638edf68d1b1a6cf19172f41399bd290e5d83",
}


def conditions():
    expected = Counter()
    for field in ("KCDW", "KEWR", "KMMU", "KTEB", "KSLC"):
        days = ("ISA", "5", "22", "30") if field == "KCDW" else ("ISA", "30")
        for day in days:
            for weight in ("3150", "2600"):
                expected[field, "takeoff-"+weight, day, False, False] = 1
            if field == "KCDW":
                for flaps in ("50", "100"):
                    expected[field, "landing-"+flaps, day, False, False] = 1
    for field, point, day, n in (("KCDW", "takeoff-3150", "5", 15), ("KEWR", "takeoff-3150", "ISA", 9),
                                 ("KEWR", "takeoff-2600", "30", 3), ("KCDW", "landing-100", "30", 3)):
        expected[field, point, day, False, False] = n
    for field, weight, day, interp in (("KCDW", 3150, "5", False), ("KCDW", 3150, "5", True),
                                       ("KEWR", 3150, "ISA", False), ("KEWR", 2600, "30", False),
                                       ("KCDW", 2600, "30", False)):
        expected[field, "takeoff-"+str(weight), day, True, interp] = 1
    return expected


def validate_session(meta, startup):
    trial = startup["trial"]
    acf = PureWindowsPath(meta["aircraft"])
    probe = acf.parent / "plugins/TouchdownProbe/64/win.xpl"
    hashes = [f["sha256"].lower() for f in meta["source_hashes"] if PureWindowsPath(f["path"]) == probe]
    args = set(meta["simulator"]["arguments"])
    if (trial not in PLUGINS or startup["plugin"] != PLUGINS[trial] or startup["acf"] != AIRCRAFT
            or acf.parent.name != trial or hashes != [PROBE] or meta["mode"] != "Field"
            or meta["visible_simulator"] or meta["keep_custom_scenery"]
            or not {"--no_sound", "--no_joysticks", "--no_save_prefs"} <= args
            or float(meta["rendering_preferences"]["_fms_per_frame"]) != 2):
        raise ValueError("Unexpected installation, observer or simulator configuration")


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def request_signature(card):
    request = dict(card["request"]["data"])
    if request.pop("aircraft") != {"path": card["acf"]}:
        raise ValueError("Aircraft request mismatch")
    setup = {k: card.get(k) for k in (
        "script_sha256", "pilot_profile", "pilot", "light_rotation", "interpolate_cue", "weight_lb",
        "flaps_pct", "roundout_ft", "brake_profile", "pedal_rate", "brake_limit", "technique",
        "stations_kg", "fuel_kg", "stations", "fuel", "requested_oat_c")}
    kind = "takeoff" if "runway_start" in request else "landing"
    setup["script_sha256"] = pilot_id(kind, setup["script_sha256"])
    return digest([request, setup])


def check_manifest(rows):
    expected = set(range(6, 65)) | set(range(81, 85))
    if (len(rows) != len(expected) or {int(k[:4]) for k in rows} != expected
            or len({r["trace_sha256"] for r in rows.values()}) != len(rows)):
        raise ValueError("Incomplete, extra or duplicated runway series")
    measured = Counter((r["field"], r["point"], r["day"], r["screen"], r["interpolate"])
                       for r in rows.values())
    if measured != conditions():
        raise ValueError("Different field, loading, weather or repeat distribution")


def series(roots):
    starts = startup_review.review(roots, require_samples=True)["sessions"]
    trials = {s["trial"] for s in starts}
    if len(trials) != 1:
        raise ValueError("Mixed trial packages")
    trial = trials.pop()
    for source, start in zip(roots, starts, strict=True):
        validate_session(json.loads((source/"session.json").read_bytes()), start)
    aircraft = f"Aircraft/SR20 G6 Field Trials/{trial}/SR20_G6.acf"
    scheduled = (item for root in roots for item in rebound_replay.assignments(root))
    cards = gate.load_session(*roots, require_impacts=True)
    normal, screens, meta = [], [], {}
    for (name, kind, card), (path, init, events) in zip(cards, scheduled, strict=True):
        if ((name, kind) != (path.parent.name, path.stem) or card["acf"] != aircraft or card["version"] != 138
                or card["pilot_profile"] != "later" or card.get("pilot_variant")):
            raise ValueError("Unexpected pilot, flight order or aircraft")
        screen = bool(card.get("screen"))
        returns = None
        if kind == "takeoff":
            returns = rebound_replay.verify_departure(card, init, events)
            if card["light_rotation"] != "whole" or screen and card["screen"]["rate"] != 4:
                raise ValueError("Takeoff profile mismatch")
        entry = (name, kind, card)
        if screen:
            screens.extend(gate.evaluate([entry], screen_only=True)["runs"])
        else:
            normal.append(entry)
        distances = card["measured"] if kind == "takeoff" else card["comparison"]["observed"]
        meta[name] = dict(screen=screen, interpolate=card.get("interpolate_cue", False),
                          trace_sha256=digest(card["trace"]), input_sha256=request_signature(card),
                          status=card["status"], returns=returns, roll_ft=distances["roll_ft"],
                          total_ft=distances["total_ft"])
    report = gate.evaluate(normal)
    if report["brake_profile"] != "gradual" or report["interpolate_cue"]:
        raise ValueError("Unexpected braking or cue timing")
    results = {}
    for r in report["runs"]+screens:
        row = meta[r["run"]]
        row.update(field=r["field"], point=r["point"], day=r["day"], failures=r["failures"],
                   roll_error_pct=r["errors"]["roll_ft"], total_error_pct=r["errors"]["total_ft"])
        if "impact" in r:
            impact = r["impact"]
            row.update(peak_g=impact["peak_g"], peak_vertical_n=impact["peak_gear_N"],
                       sink_fpm=impact["sink_fpm"], impact_frames=impact["frames"],
                       frame_roll_ft=r["rollout"]["frame_roll_ft"])
        else:
            if "return_impacts" in r["contact"]:
                row["return_impacts"] = r["contact"]["return_impacts"]
            row.update(liftoff_kias=r["speeds"]["liftoff_kias"], crossing_kias=r["speeds"]["crossing_kias"])
        results[r["run"]] = row
    check_manifest(results)
    return dict(trial=trial, plugin=PLUGINS[trial], starts=starts,
                startup_ok=any(s["status"] == "verified" for s in starts) and all(
                    not s["losses"] and s["status"] in ("verified", "no_reset_observed") for s in starts),
                runway_ok=gate.passed(report, ("independent", "holdout", "newark", "elevated")),
                screens_ok=not any(r["failures"] for r in screens), runs=results)


def compare(first, second):
    a, b = first["runs"], second["runs"]
    if (a.keys() != b.keys() or first["trial"] == second["trial"]
            or {r["trace_sha256"] for r in a.values()} & {r["trace_sha256"] for r in b.values()}):
        raise ValueError("Require distinct matched trials")
    delta = {}
    for name, left in sorted(a.items()):
        right = b[name]
        if any(left[k] != right[k] for k in ("field", "day", "point", "input_sha256", "screen", "interpolate")):
            raise ValueError("Unmatched condition or pilot at "+name)
        keys = ["roll_ft", "total_ft", "roll_error_pct", "total_error_pct"]
        keys += (["liftoff_kias", "crossing_kias"] if left["returns"] is not None
                 else ["peak_g", "peak_vertical_n", "sink_fpm", "frame_roll_ft"])
        delta[name] = dict(screen=left["screen"], first_failures=left["failures"],
                           second_failures=right["failures"], **{k: right[k]-left[k] for k in keys})
    return delta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, nargs="+", required=True)
    parser.add_argument("--candidate", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    before, after = series(args.reference), series(args.candidate)
    result = dict(reference=before, candidate=after, candidate_minus_reference=compare(before, after))
    with args.out.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
    for item in (before, after):
        print(item["trial"], "startup", item["startup_ok"], "runway", item["runway_ok"],
              "screens", item["screens_ok"])
    raise SystemExit(0 if after["startup_ok"] and after["runway_ok"] else 2)
