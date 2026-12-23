"""Screen a build's clean-flight stability cards before flap calibration.

Development thresholds for the simulated pitch axis, not G6 flight limits.
Pass a sweep and both pulse directories from the same test installation.
"""
import argparse
import json
import math
from pathlib import Path

from maneuvers import stick_trend


def evaluate(cards, *, light=False):
    weight, cg = (2600, "aft") if light else (3150, "mid")
    failures, results, seen = [], [], set()
    identity = None
    for name, card in cards:
        a = card["args"]
        if (card["mode"] != "stability" or card["status"] != "observation_pending_log_review"
                or card["restore_errors"] or a["set"] or a.get("ramp") or a["flaps"] or a["kias"] != 95.
                or a["weight"] != weight or a["cg"] != cg or a["trim"] != .16):
            raise ValueError(f"{name}: expected a completed, untuned {weight} lb {cg} stability card")
        current = card["version"], card["acf"], card.get("script_sha256")
        identity = identity or current
        if current != identity:
            raise ValueError(f"{name}: mixed versions or aircraft")
        s = card["summary"]
        step = s["step"]
        result = dict(card=name, pitch_deg=step["pitch_change"], peak_g=step["peak_g"])
        results.append(result)
        if not 4. <= step["elapsed"] <= 4.25:
            raise ValueError(f"{name}: invalid step duration")
        if not (abs(step["pitch_change"]) <= 8. and 0.8 <= step["peak_g"] <= 1.20):
            failures.append(f"{name}: excessive response to full power")
        points = s["points"]
        pulse = a["pulse"]
        if pulse is None:
            speeds = [90, 100, 110] if a.get("interleave") else [85, 95, 105, 115]
            if sorted(map(int, points)) != speeds:
                raise ValueError(f"{name}: missing speed points")
            if not a.get("interleave") and not a["descending"]:
                seen.add("sweep")
            result["changes"] = stick_trend(points)
            for pair in result["changes"]:
                if not pair["delta_stick"] <= -.01:
                    failures.append(f"{name}: flat or reversed trend near {pair['from_kias']:.1f} KIAS")
        else:
            if pulse not in (-.04, .04) or set(points) != {"100"}:
                raise ValueError(f"{name}: expected a 4% pulse at 100 KIAS")
            seen.add(pulse)
            p = s["pulse"]
            if (a.get("release_seconds", 18.) != 18. or not 18. <= p.get("elapsed", 18.) <= 18.25
                    or not 1.5 <= p["pulse_s"] <= 1.75 or len(p["kias"]) != 4
                    or not all(math.isfinite(v) for v in p["kias"])):
                raise ValueError(f"{name}: invalid pulse or release")
            result.update(min_kias=p["min_kias"], max_kias=p["max_kias"], end_kias=p["kias"][-1])
            if not 95. <= p["min_kias"] <= p["max_kias"] <= 105.:
                failures.append(f"{name}: speed left the 95 to 105 KIAS band")
        for target, point in points.items():
            if not (abs(point["kias"]["mean"] - int(target)) <= .8
                    and math.isfinite(point["elevator"]["mean"])):
                raise ValueError(f"{name}: invalid {target} KIAS window")
    if seen != {"sweep", -.04, .04}:
        raise ValueError("Supply the standard sweep and both pulse directions")
    return dict(version=identity[0], acf=identity[1], weight=weight, cg=cg, results=results, failures=failures)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--light", action="store_true", help="Require the 2,600 lb rear preset on all three runs")
    p.add_argument("cards", nargs="+", type=Path)
    args = p.parse_args()
    try:
        cards = ((f.name, json.loads((f / "maneuver.json").read_bytes())) for f in args.cards)
        report = evaluate(cards, light=args.light)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(report, indent=2, allow_nan=False))
    return int(bool(report["failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
