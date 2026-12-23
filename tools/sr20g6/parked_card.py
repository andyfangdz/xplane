"""Continuity of a battery-powered breaker on a parked, unfired trial.

Observe the initial load while the propeller settles. Never drive the shaft,
the trim motor or a failure dataref. A missing reverse sample is inconclusive
about recoil, even if the circuit passed its entire observation window.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time

import controls
import electrical_card as e
import trial as t
from release import VERSION

REFS = {k: t.REFS[k] for k in ("time", "running", "tach_rad_s", "paused", "path_override",
                                "prop_override", "throttle_override", "servos")}
REFS.update(gs=t.POS+"groundspeed", rate="sim/time/sim_speed", lock=controls.LOCK,
            key=t.ACT+"ignition_key", starter=t.ACT+"starter_hit", gear="sim/flightmodel/failures/onground_any",
            battery=e.REFS["battery"], failure=e.FAIL+"rel_trim_elv")
REFS.update({k: t.MOD+k for k in ("electrics_ready", "electrics_interruptions",
                                  "active", "parked", "rpm", "cb_pitch_trim_open", "version",
                                  "aircraft_match", "coupled", "m1_volts", "cb_pitch_trim_amps")})
TRIP = t.MOD+"cb_pitch_trim"


def check(s, version):
    if (not all(math.isfinite(v) for v in s.values()) or not s["aircraft_match"] or s["version"] != version
            or s["rate"] != 1 or not s["gear"] or s["gs"] >= .25 or abs(s["tach_rad_s"]) > 30.
            or any(s[k] for k in ("running", "key", "starter", "lock", "servos", "paused", "path_override",
                                  "prop_override", "throttle_override", "coupled"))):
        raise RuntimeError("Expected a stationary trial with ignition, starter and engine off")


def score(rows, version):
    if (not rows or rows[0]["time"] > 8 or rows[-1]["time"]-rows[0]["time"] < 20
            or any(not 0 < b["time"]-a["time"] < .2 for a, b in zip(rows, rows[1:]))):
        raise ValueError("Incomplete parked observation")
    for s in rows:
        check(s, version)
    def shaft(s):
        return s["tach_rad_s"]*30/math.pi
    worst = min(rows, key=shaft)
    rev = [s for s in rows if shaft(s) <= -30.]
    failures = []
    for key, test in (
            ("missing battery", lambda s: not s["battery"] or s["m1_volts"] < 20),
            ("interruption", lambda s: s["electrics_interruptions"] != rows[0]["electrics_interruptions"]),
            ("dropped model", lambda s: not s["active"] or not s["electrics_ready"]),
            ("lost breaker", lambda s: s["cb_pitch_trim_open"] != 1 or s["failure"] != 6
             or s["cb_pitch_trim_amps"] > .05),
            ("service available in reverse", lambda s: shaft(s) <= -30. and s["parked"])):
        if any(test(s) for s in rows):
            failures.append(key)
    return dict(seconds=rows[-1]["time"]-rows[0]["time"], min_rpm=shaft(worst), at_s=worst["time"],
                dynamic_samples=len(rev), interrupted_s=[s["time"] for s in rows if not s["electrics_ready"]],
                interruptions=rows[-1]["electrics_interruptions"]-rows[0]["electrics_interruptions"],
                lost_failure_flag=sum(s["failure"] != 6 for s in rows), failures=failures)


def run(api, args, log):
    args.engine = args.baseline = False
    log["request"] = e.scene(args.acf, False)
    t.load(api, args, log)
    card = e.Card(api, args, log)
    card.verify()
    api.require_datarefs(set(e.REFS.values()) | set(REFS.values()) | set(controls.FOREIGN))
    if (api.get_scalar(t.MOD+"version") != args.version or not api.get_scalar(t.PAUSED)
            or any(api.get_scalar(k) for k in (controls.LOCK, *controls.FOREIGN))
            or api.get_scalar(REFS["failure"])):
        raise RuntimeError("Wrong aircraft, active controls or existing fault")
    t.pause(api, False, 120)
    try:
        if card.read("cold", 2.5)["breakers_open"]:
            raise RuntimeError("Expected all breakers in")
        card.send(e.BAT+"1_on", TRIP)
        time.sleep(.6)
        rows = log["trace"]
        end = time.monotonic()+38
        while not rows or rows[-1]["time"]-rows[0]["time"] < 21.:
            if time.monotonic() > end:
                raise TimeoutError("Parked clock stopped")
            time.sleep(.028)
            raw = api.get_batch(REFS.values())
            row = {k: raw[v][0] if isinstance(raw[v], list) else raw[v] for k, v in REFS.items()}
            rows.append(row)
            check(row, args.version)
        log["summary"] = score(rows, args.version)
        print(log["summary"], flush=True)
        log["errors"] += log["summary"]["failures"]
        card.send(TRIP)
        if card.read("reset")["breakers_open"] or api.get_scalar(REFS["failure"]):
            log["errors"].append("failed to restore trim circuit")
    finally:
        e.restore(card)
    log["errors"] += log["restore_errors"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--version", type=int, default=VERSION)
    p.add_argument("--acf", required=True)
    args = p.parse_args()
    if (args.version < 137 or not args.acf.startswith("Aircraft/SR20 G6 Field Trials/")
            or not args.acf.endswith("/SR20_G6.acf") or ".." in args.acf or "\\" in args.acf):
        p.error("Use a separate 1.37+ test aircraft")
    log = dict(version=args.version, trace=[], errors=[], sample_refs=REFS,
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    args.out.mkdir(parents=True)
    with (args.out/"parked.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, timeout=45, workers=16) as api:
                run(api, args, log)
            log["status"] = "miss" if log["errors"] else "pass_pending_log_review"
            return 2 if log["errors"] else 0
        except Exception as exc:
            log.update(status="rejected", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1)


if __name__ == "__main__":
    raise SystemExit(main())
