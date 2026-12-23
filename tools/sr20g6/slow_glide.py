"""Low-speed trim sensitivity after the 80 KIAS scripted-pilot limit.

Fly 80 and 82.5 KIAS at 2,600 lb with +0.32 pitch trim. Keep the original
glide pilot, aft pilot limit, configuration, speed guards and stability test.
The evidence stays separate from the original +0.16 polar.
"""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import fmean

import glide as g
import glide_polar as polar


TRIM = .32
SPEEDS = (80., 82.5)


def score(j):
    if (j["target_kias"] not in SPEEDS or j["weight_lb"] != 2600 or j["window_s"] != 10
            or j["entry_pitch_axis"] != 0 or j["pitch_trim"] != TRIM
            or any(not abs(s["trim"]-TRIM) <= .002 for s in j["trace"] if s["time"] >= j["cutoff_s"])):
        raise ValueError("Wrong loading, speed, initial input or pitch trim")
    result = polar.score(j)
    rows = [r for r in j["trace"] if r["time"] >= j["measurement"]["start_s"]]
    if any(abs(s["pitch_in"]) > .351 for s in rows):
        raise ValueError("Unexpected pitch authority")
    result.update(trim=TRIM, pitch=fmean(s["pitch_in"] for s in rows),
                  maximum_pull=max(r["pitch_in"] for r in rows),
                  at_limit=sum(r["pitch_in"] >= .3499 for r in rows))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--kias", type=float, choices=SPEEDS, required=True)
    a = p.parse_args()
    if (a.version < 137 or not a.acf.startswith("Aircraft/SR20 G6 Field Trials/")
            or not a.acf.endswith("/SR20_G6.acf") or ".." in a.acf or "\\" in a.acf):
        p.error("Requires a disposable 1.37 or later trial")
    a.alt, a.offset, a.climbing, a.baseline, a.lead = 6000, 790., False, False, 0.
    request = g.t.request(a, {"ktas": a.kias*1.1})
    request["data"]["lle_air_start"]["pitch_in_degrees"] = 3.
    log = dict(status="incomplete", version=a.version, windmill=True, request=request, sample_refs=g.REFS,
               friction=None, trace=[], target_kias=a.kias, flaps_pct=0, window_s=10.,
               weight_lb=2600, target_fs=g.LOADINGS[2600][1], pitch_trim=TRIM,
               pilot_sha256=hashlib.sha256(Path(g.__file__).read_bytes()).hexdigest(),
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    a.out.mkdir(parents=True, exist_ok=False)
    control = g.t.REFS["trim"]
    previous, target = g.SETTINGS[control], g.TARGET.copy()
    with (a.out/"slow_glide.json").open("x", encoding="utf8") as out:
        try:
            g.TARGET.update(weight=2600, kias=a.kias, window=10., flaps=0.)
            g.SETTINGS[control] = TRIM
            with g.t.XPlaneApi(a.port, timeout=15, workers=12) as api:
                g.run(api, a, log)
            log["result"] = score(log)
            print(log["result"])
            return 2 if log["result"]["at_limit"] else 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            g.SETTINGS[control] = previous
            g.TARGET.clear()
            g.TARGET.update(target)
            json.dump(log, out, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
