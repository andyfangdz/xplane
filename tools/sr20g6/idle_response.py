"""Diagnostic hot power reductions in a disposable 1.38 trial.

Use the original warm start and idle stop. Vary mixture only after the
first reduction. This is a standalone simulator experiment, outside the
checklist and performance scores. Do not use as an aircraft procedure.
"""
import argparse
import hashlib
from itertools import pairwise
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

import idle_load
import reference_circuits
import reference_garmin
import reference_idle
import start_card as sc
import trial as t

LEVELS = (1., .80, .66, 1.)
REFS = {**idle_load.PRESSURE, **idle_load.EXTRA}
CHANNELS = ("rpm", "mixture", "throttle", "gph", "oil_f", "eis_oil_psi", "ambient_pa",
            "pressure_alt_ft", "map_inhg", "gauge_map_inhg", "field_map_inhg", "oat_c")


def check(row, mixture):
    if (not all(math.isfinite(row[k]) for k in CHANNELS)
            or not all(row[k] == 1 for k in ("running", "coupled", "active", "aircraft_match",
                                              "prop_override", "throttle_override", "avionics",
                                              "nav", "landing", "strobe"))
            or any(row[k] for k in ("paused", "path_override", "pump", "starter", "pitot", "interruptions"))
            or row["key"] != 3 or row["generators"] != [1, 1] or row["battery"] != [1, 1]
            or not abs(row["mixture"]-mixture) <= .01
            or not all(abs(row[k]-1.316) <= .0001 for k in ("low_ratio", "high_ratio"))
            or not 90000 <= row["ambient_pa"] <= 108000 or not -500 <= row["pressure_alt_ft"] <= 1500
            or not 0 <= row["throttle"] <= .8 or not 0 < row["gph"] < 20
            or row["gear"] != [1, 1, 1] or not 0 <= row["groundspeed"] < .25
            or not 0 <= row["drift_m"] < .5 or row["applied"] < .97
            or not 158 <= row["oil_f"] <= 200 or not 25 <= row["eis_oil_psi"] <= 115
            or not all(0 < row[f"cht{i}_f"] < 410 for i in range(1, 5))
            or not 450 <= row["rpm"] <= 1900 or not 3 < row["map_inhg"] < 33
            or not 19 <= row["oat_c"] <= 21):
        raise ValueError("Lost the parked engine or electrical conditions")


def endpoint(rows):
    subset = [s for s in rows if rows[-1]["time"]-s["time"] <= 6]
    speeds = [s["rpm"] for s in subset]
    if len(subset) < 12 or subset[-1]["time"]-subset[0]["time"] < 5.3:
        raise ValueError("Short endpoint")
    return dict(samples=len(subset), range_rpm=max(speeds)-min(speeds),
                **{k: median(s[k] for s in subset) for k in CHANNELS})


def alignment(rows):
    """Check the same six-sample pairs as in reference_idle at one Hz."""
    samples = []
    for phase in range(25):
        clock = rows[-1]["time"]-40-phase/25
        if clock < rows[0]["time"]:
            raise ValueError("Short sample history")
        pos = 0
        ticks = []
        for i in range(41):
            while rows[pos]["time"] < clock+i:
                pos += 1
            r = rows[pos]
            ticks.append(dict(t=i, new_run=i == 0, gs_kt=r["groundspeed"]*3600/1852,
                              pa_ft=r["pressure_alt_ft"], oil_psi=r["eis_oil_psi"],
                              **{k: r[k] for k in ("rpm", "oil_f", "oat_c", "gph", "map_inhg")}))
        choices = list(reference_idle.reductions(ticks, ground_verified=True))
        if len(choices) > 1:
            raise ValueError("Multiple power reductions")
        samples.extend(choices)
    keys = sorted({k for row in samples for k in row})
    return dict(eligible=len(samples), matched=sum(map(reference_idle.matched, samples)),
                medians={k: reference_garmin.describe([r[k] for r in samples if k in r]) for k in keys})


def score(high, low, mixture):
    if (not high or not low or high[-1]["time"]-high[0]["time"] < 13
            or low[-1]["time"]-low[0]["time"] < 29
            or not all(0 < b["time"]-a["time"] < .8 for a, b in pairwise(high+low))
            or any(r["throttle"] > .01 for r in low)
            or any(not 1400 <= r["rpm"] <= 1800 for r in high)):
        raise ValueError("Expected a continuous hold and a closed lever")
    for r in high+low:
        check(r, mixture)
    a, b = endpoint(high), endpoint(low)
    if not 1550 <= a["rpm"] <= 1650 or a["range_rpm"] > 40:
        raise ValueError("Unstable entry speed")
    return dict(mixture=mixture, high=a, low=b, change=a["map_inhg"]-b["map_inhg"],
                stopped_match=alignment(high+low))


def restrict(acf):
    return re.fullmatch(r"Aircraft/SR20 G6 Field Trials/r138[a-z]/SR20_G6\.acf", acf) is not None


def hashes():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (Path(m.__file__) for m in (idle_load, sc, t, reference_idle,
                                                 reference_garmin, reference_circuits))}


def review(log):
    if (log["status"] != "diagnostic_only" or log.get("error") or log["version"] != 138
            or not restrict(log["acf"]) or log["request"] != sc.ground.request(log["acf"], oat=20)
            or any(log["sample_refs"].get(k) != v for k, v in REFS.items())
            or log["sample_refs"]["map_inhg"] != t.REFS["map_inhg"]
            or not log["hot_reached"] or log["restore_errors"] or not log["idle"]["stable"]
            or not log["starter_seen"] or log["prime_elapsed_sec"] != 0
            or log["restored"]["running"] or log["restored"]["coupled"]
            or log["restored"]["throttle_override"] or log["restored"]["prop_override"]
            or any(log["restored"][k] for k in ("starter", "key", "pump", "avionics", "selector", "tanks"))
            or any(log["restored"]["battery"]+log["restored"]["generators"])
            or not max(log["restored"]["mixture"], log["restored"]["throttle"]) < .01):
        raise ValueError("Unverified hot restart or cleanup")
    trace = log["trace"]
    results = []
    end = log["warm_stopped"]["time"]
    for i, mix in enumerate(LEVELS):
        high = [r for r in trace if r["phase"] == (f"high_{i}" if i else "warmup")]
        low = [r for r in trace if r["phase"] == (f"low_{i}" if i else "idle")]
        if not high or not low or high[0]["time"] <= end:
            raise ValueError("Missing or out-of-order runs")
        if i == 0:
            high = [r for r in high if high[-1]["time"]-r["time"] <= 15.]
        if high+low != [r for r in trace if high[0]["time"] <= r["time"] <= low[-1]["time"]]:
            raise ValueError("Unexpected intervening phase")
        results.append(score(high, low, mix))
        end = low[-1]["time"]
    if end >= log["restored"]["time"]:
        raise ValueError("Expected a shutdown after the last run")
    return results


def additional(card, index, fraction):
    card.set_rpm(1600)
    card.api.set_dataref(t.MIXTURE, fraction)
    card.set_rpm(1600)
    checked = card.trace[-1]["time"]

    def hold(row, elapsed):
        nonlocal checked
        check(row, fraction)
        if row["time"]-checked >= 4:
            sc.verify_aircraft(card.api, card.args.acf)
            checked = row["time"]
        return elapsed >= (15 if row["phase"] == f"high_{index}" else 30)

    card.wait(f"high_{index}", 17., hold, .2)
    card.api.set_dataref(t.THROTTLE, 0.)
    card.wait(f"low_{index}", 32., hold, .2)
    card.api.set_dataref(t.MIXTURE, 1.)


def main():
    if sys.argv[1:2] == ["review"]:
        saved = json.loads(Path(sys.argv[2]).read_bytes())
        if (saved["script_sha256"] != hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
                or saved["sources"] != hashes() or review(saved) != saved["result"]):
            raise ValueError("Pressure comparison changed")
        print(json.dumps(saved["result"], indent=1))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--version", type=int, required=True, choices=[138])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--acf", required=True)
    args = parser.parse_args()
    if not restrict(args.acf):
        parser.error("Use a disposable uninstrumented 1.38 trial")
    args.baseline = args.rich_crank = args.intake = args.hot_mixture = False
    args.warm_restart = args.warmup = args.hot_hold = True
    args.crank_sec, args.idle_ratio = 2., None
    args.out.mkdir(parents=True)
    log = dict(status="incomplete", version=138, request=sc.ground.request(args.acf, oat=20),
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), sources=hashes())
    with (args.out/"idle_response.json").open("x", encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port, timeout=25, workers=12) as api:
                t.load(api, args, log)
                card = sc.Card(api, args, log)
                card.refs.update(REFS)
                try:
                    card.preflight()
                    card.start()
                    card.warmup()
                    sc.require(log["hot_reached"] and log["idle"]["stable"], "Unstable initial hot idle")
                    for i, fraction in enumerate(LEVELS[1:], 1):
                        additional(card, i, fraction)
                    card.shutdown()
                finally:
                    card.restore()
            log["status"] = "diagnostic_only"
            log["result"] = review(log)
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, stream, indent=1)


if __name__ == "__main__":
    main()
