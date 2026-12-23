"""Check X-Plane's unpowered single-lever fallback on a parked Field trial.

The ignition, engine, starter and both linkage overrides must remain off.
Only the pilot's power lever is moved. Actual rotating response requires
separate simulator flights.
"""
import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path
from statistics import fmean
import time

import parked_card as parked
from parked_card import controls, e, t


DEMANDS = (0., .25, .50, .75, .875, 1., .875, .75, .50, .25, 0.)
REFS = parked.REFS | {k: t.REFS[k] for k in ("throttle", "thro_in", "thro_use", "gov_rad_s", "mixture")}
REFS.update(conflict=t.MOD+"conflict", enabled=t.MOD+"enabled", prop_handle=t.ACT+"prop_rotation_speed_rad_sec")


def validate(row, version):
    parked.check(row, version)
    if row["conflict"] or row["enabled"] != 1:
        raise RuntimeError("Unexpected lever ownership")


def score(j):
    rows = j["trace"]
    groups = [(i, list(group)) for i, group in itertools.groupby(rows, lambda s: s["step"])]
    if (j["acf"] != j["request"]["data"]["aircraft"]["path"] or j["after"][t.PAUSED] != 1
            or not j["before"] or any(not abs(j["after"][k]-v) < .002 for k, v in j["before"].items())
            or [i for i, _ in groups] != list(range(len(DEMANDS)))
            or any(not 0 < y["time"]-x["time"] < .35 for x, y in zip(rows, rows[1:]))):
        raise ValueError("Incomplete or unrestored sweep")
    for s in rows:
        validate(s, j["version"])
    points, misses = [], []
    for i, group in groups:
        last = group[-1]["time"]
        hold = [s for s in group if last-s["time"] <= .5]
        if last-group[0]["time"] < 1.2 or len(hold) < 4 or last-hold[0]["time"] < .30:
            raise ValueError("Insufficient readback")
        target = DEMANDS[i]
        if any(abs(s["throttle"]-target) > .002 or abs(s["thro_in"]-target) > .002 for s in hold):
            raise ValueError("Unverified pilot lever input")
        points.append(dict(lever=target, effective=fmean(s["thro_use"] for s in hold),
                           gov=fmean(s["gov_rad_s"] for s in hold)*30/math.pi,
                           handle=fmean(s["prop_handle"] for s in hold)*30/math.pi))
    if points[0]["effective"] > .02 or points[-1]["effective"] > .02 or points[5]["effective"] < .98:
        misses.append("Missing effective throttle endpoint")
    if any(b["effective"] < a["effective"]-.01 or
           (a["lever"] <= .5 and b["effective"]-a["effective"] < .05)
           for leg in (points[:6], points[5:][::-1]) for a, b in zip(leg, leg[1:])):
        misses.append("Nonmonotonic or stuck throttle")
    if any(abs(a["effective"]-b["effective"]) > .01 or abs(a["gov"]-b["gov"]) > 2.
           for a, b in zip(points[:5], reversed(points))):
        misses.append("Irreversible response")
    if j.get("field_schedule"):
        if any(abs(p["effective"]-min(1., p["lever"]/.875)) > .002 for p in points):
            misses.append("Effective opening differs from the Field lever")
        if any(abs(p[key]-(2500.+200.*p["lever"])) > 1.
               for p in points for key in ("gov", "handle")):
            misses.append("Wrong native governor schedule")
    return dict(points=points, failures=misses)


def run(api, a, log):
    a.engine = a.baseline = False
    log["request"] = e.scene(a.acf, False)
    t.load(api, a, log)
    api.require_datarefs(set(REFS.values()) | set(controls.FOREIGN))
    names = [controls.LOCK, *controls.FOREIGN, t.THROTTLE, t.MIXTURE]
    before = log["before"] = api.get_batch(names)
    if (not api.get_scalar(t.PAUSED) or api.get_scalar(t.MOD+"version") != a.version
            or api.get_scalar(t.MOD+"aircraft_match") != 1
            or any(before[k] for k in (controls.LOCK, *controls.FOREIGN))):
        raise RuntimeError("Expected a fresh, paused Field trial")
    limit = time.monotonic()+70.
    def sample():
        if time.monotonic() > limit:
            raise TimeoutError("Stopped sweep clock")
        time.sleep(.040)
        raw = api.get_batch(REFS.values())
        row = {k: raw[v][0] if isinstance(raw[v], list) else raw[v] for k, v in REFS.items()}
        validate(row, a.version)
        return row

    try:
        t.pause(api, False, 45)
        time.sleep(3.)
        sample()
        for step, lever in enumerate(DEMANDS):
            api.set_dataref(t.THROTTLE, lever)
            start = None
            while True:
                row = sample()
                start = row["time"] if start is None else start
                log["trace"].append(dict(step=step, **row))
                if row["time"]-start >= 1.5:
                    break
    finally:
        t.pause(api, True, 12)
        api.set_dataref(t.THROTTLE, before[t.THROTTLE])
        log["after"] = api.get_batch([t.PAUSED, *names])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--field-schedule", action="store_true", help="Require the 2500/2675/2700 native map")
    a = p.parse_args()
    if (a.version < 137 or not a.acf.startswith("Aircraft/SR20 G6 Field Trials/")
            or not a.acf.endswith("/SR20_G6.acf") or ".." in a.acf or "\\" in a.acf):
        p.error("Requires a disposable 1.37 or later test aircraft")
    log = dict(version=a.version, trace=[], sample_refs=REFS, field_schedule=a.field_schedule,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    a.out.mkdir(parents=True)
    with (a.out/"native_sweep.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(a.port, timeout=45, workers=12) as api:
                run(api, a, log)
            log["result"] = score(log)
            print(log["result"])
            log["status"] = "miss" if log["result"]["failures"] else "pass_pending_log_review"
            return 2 if log["result"]["failures"] else 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
