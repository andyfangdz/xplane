"""Replay the two-weight clean glide sweep. Preserve failed and rejected runs.

The existing geometric 9:1 +/- 10% check applies at 100 and 92 KIAS only.
Observations either side compare ranges. They do not locate an exact peak.
Use --paired to require the two matched flight-idle checks as well.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean

import glide as g

SPEEDS = {3150: (100, 90, 95, 105, 110, 115, 120, 125, 100),
          2600: (92, 85, 90, 95, 100, 105, 110, 92)}


def score(j, *, windmill=True):
    weight = j.get("weight_lb", 3150)
    version = j["version"]
    if weight not in g.LOADINGS or j["acf"] != j["request"]["data"]["aircraft"]["path"]:
        raise ValueError("Weight or aircraft mismatch")
    if (j["restore_errors"] or not j["after"][g.t.PAUSED] or not j["before"]
            or any(not abs(j["after"][k]-v) <= .01 for k, v in j["before"].items())):
        raise ValueError("Unverified pause or control restoration")
    mode = "windmill" if windmill else "idle"
    if (not isinstance(windmill,bool) or j["status"] != mode + "_observation_pending_log_review"
            or j["windmill"] is not windmill
            or j.get("friction") is not None or j["flaps_pct"] != 0 or not 10 <= j["window_s"] <= 30
            or not 75 <= j["target_kias"] <= 125):
        raise ValueError(f"Expected an untuned, completed, clean {mode} glide")
    if not windmill and (j["target_kias"] != g.BEST_KIAS[weight] or "cutoff_s" in j or "windmill_s" in j):
        raise ValueError("Expected flight idle at the matching handbook speed")
    loads, fs = g.LOADINGS[weight]
    if not math.isclose(j["target_fs"], fs, abs_tol=.001):
        raise ValueError("Incorrect target arm")
    for key, weights in loads.items():
        actual = j[key + "_kg"]
        if len(actual) < len(weights) or any(
                not abs(v - (weights[i] * g.t.KG if i < len(weights) else 0.)) <= .12
                for i, v in enumerate(actual)):
            raise ValueError("Incorrect station or tank")
    target = dict(weight=weight, kias=j["target_kias"], flaps=0., window=j["window_s"])
    original = j["measurement"]
    trace = j["trace"]
    if windmill and not 0 < j["cutoff_s"] < j["windmill_s"] <= original["start_s"]:
        raise ValueError("Invalid cutoff or windmilling sequence")
    if windmill and not any(r["time"] <= j["cutoff_s"] and r["fuel_kg_s"] > 0 and r["running"] for r in trace):
        raise ValueError("No fuelled engine before cutoff")
    if any(a["time"] >= b["time"] for a,b in zip(trace,trace[1:])):
        raise ValueError("Invalid observation clock")
    valid_from = j["windmill_s"] if windmill else original["start_s"]
    for r in trace:
        if not all(math.isfinite(v) for v in r.values()):
            raise ValueError("Non-finite sample")
        if (r["version"] != version or not r["aircraft_match"] or not r["active"]
                or r["lock"] != 1 or r["paused"] or r["servos"] or r["path_override"]
                or r["starter"] or r["mixture_override"] or r["fuel_flow_override"]
                or any(v for k,v in r.items() if k.startswith("foreign_"))):
            raise ValueError("Invalid flight or control ownership")
        if r["time"] >= valid_from and (
                not g.configured(r, version, windmill, target) or r["warning"]
                or (not windmill and (r["fuel_kg_s"] <= 0 or min(r["mixture"],r["mixture_engine"]) <= 0))
                or not 3900 < r["pa_ft"] < 6500 or abs(r["bank"]) > 18
                or abs(r["pitch"]) > 15 or abs(r["fpm"]) > 3000):
            raise ValueError(f"Invalid {mode} glide or outside envelope")
    rows = [r for r in trace if original["start_s"] <= r["time"] <= original["end_s"]]
    if not rows or rows[-1] is not trace[-1]:
        raise ValueError("Scored window missing or truncated")
    m = g.measure(rows, windmill, target)
    ratio_key = mode + "_glide_ratio"
    if not m or any(not math.isclose(original[k],m[k],abs_tol=1e-6) for k in
                    ("samples","start_s","end_s","horizontal_m","loss_m",ratio_key)):
        raise ValueError("Reported window disagrees with telemetry")
    v = m["mean"]
    ratio = m[ratio_key]
    reference = m.get("reference_approx_ratio")
    return dict(weight=weight,target=target["kias"],kias=v["kias"],window=m["seconds"],pa_ft=v["pa_ft"],
                geometric=ratio,energy=m["energy_ratio"],tas_change_mps=m["tas_change_mps"],
                sink_fpm=m["sink_fpm"],rpm=v["rpm"],prop_drag_n=-v["thrust_n"],pitch_deg=v["blade_deg"],
                reference=reference,pass_at_reference=(8.1 <= ratio <= 9.9) if reference else None)


def evaluate(cards, *, paired=False):
    runs, idle, rejected, seen = [], [], [], set()
    identity = None
    for name,j in cards:
        here = j["acf"], j["version"], j["script_sha256"], j["window_s"]
        identity = identity or here
        if identity != here:
            raise ValueError("Mixed aircraft, card revision or window length")
        key = hashlib.sha256(json.dumps(j["trace"], sort_keys=True).encode()).digest()
        if name in seen or key in seen:
            raise ValueError("Duplicate evidence")
        seen.update((name,key))
        try:
            windmill = not paired or j["windmill"]
            group = runs if windmill else idle
            group.append(dict(run=name,**score(j,windmill=windmill)))
        except (ValueError, ArithmeticError, KeyError, TypeError, IndexError) as e:
            rejected.append(dict(run=name,reason=str(e),error=j.get("error")))
    wanted = Counter((w,k) for w,speeds in SPEEDS.items() for k in speeds)
    observed = Counter((r["weight"],r["target"]) for r in runs)
    missing = list((wanted-observed).elements())
    comparisons = []
    for weight, best in g.BEST_KIAS.items():
        at_weight = [r for r in runs if r["weight"] == weight]
        for metric in ("geometric","energy"):
            values = {k:fmean(r[metric] for r in at_weight if r["target"] == k)
                      for k in sorted({r["target"] for r in at_weight})}
            if best not in values:
                continue
            peak = max(values, key=values.get)
            comparisons.append(dict(metric=metric,weight=weight,poh_kias=best,ratio_at_poh=values[best],
                                    highest_sample_kias=peak,highest_sample=values[peak],
                                    advantage_pct=100*(values[peak]/values[best]-1)))
    report = dict(identity=identity,runs=runs,rejected=rejected,missing=missing,comparisons=comparisons,
                  passed=not missing and not rejected and not any(r["pass_at_reference"] is False for r in runs))
    if paired:
        # Compare every repetition. A good mean can hide an inversion.
        checks = []
        for weight,best in g.BEST_KIAS.items():
            off = [r["geometric"] for r in runs if r["weight"] == weight and r["target"] == best]
            on = [r["geometric"] for r in idle if r["weight"] == weight]
            margin = min(on)-max(off) if on and off else None
            checks.append(dict(weight=weight,target=best,idle=on,windmill=off,margin=margin,
                               passed=margin is not None and margin >= 0))
        report.update(idle=idle,idle_checks=checks,passed=report["passed"] and all(c["passed"] for c in checks))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cards",nargs="+",type=Path,help="Individual glide.json files")
    p.add_argument("--paired",action="store_true",help="Include and require matched flight-idle glides")
    a = p.parse_args()
    try:
        report = evaluate(((f.parent.name,json.loads(f.read_bytes())) for f in a.cards),paired=a.paired)
        print(json.dumps(report,indent=2,allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError) as error:
        p.error(f"Invalid evidence ({error})")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
