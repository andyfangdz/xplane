"""Compare the three simulated inputs to parked FLC at two key durations.

No servo, failure, mode, axis or engagement writes. Start from a stationary
1.39 trial via the hidden joystick-disabled harness after idle.py. The only
test values seeded are the two documented speed limits in native FLC.
"""
import argparse
import hashlib
import json
from pathlib import Path

import afcs_card as a
import afcs_director as d
import afcs_ground as g
import afcs_limits as limits
import afcs_parked as park
import backup_card as b
from backup_card import require
import trial as t

INPUTS = {
    "pilot": [b.key(1, code) for code in ("flc", "nose_up", "nose_down")],
    "multi": [b.key(3, code) for code in ("flc", "nose_up", "nose_down")],
    "native": ["sim/autopilot/"+code for code in ("level_change", "nose_up", "nose_down")],
}
DURATIONS = (.01, .17)


def check(log):
    expected = {unit+str(i) for unit in INPUTS for i in range(len(DURATIONS))}
    require(set(log["cases"]) == expected, "Missing a control or duration")
    for name, results in log["cases"].items():
        require(len(results) == 3, name+" incomplete test")
        for value, target in zip(results, (80, 80, 185)):
            require(abs(value["ias"]-target) < .1 and value["mode"] == 5, name+" "+str(value))
    require(all(not r["servos"] and not r["ap_lamp"] for r in log["observations"]), "Unexpected AP")


def run(api, args, log):
    c = limits.Bench(api, args, log)
    first = c.read("initial")
    require(first["paused"] and not first["flight_director_mode"] and not first["mode"]
            and not any(first[k] for k in g.CLEAN) and first["backup"] == [0, 0], "Needs idle")
    try:
        t.pause(api, False, 10)
        c.normal()
        c.wait("ready", lambda s: s["state"] == 4 and not s["sensor_compare"]
               and min(s["spin"][:2]) >= .97 and not any(s["gyro_flag"][:2]), 50)
        for unit, keys in INPUTS.items():
            for i, duration in enumerate(DURATIONS):
                name = unit+str(i)
                results = log["cases"][name] = []
                c.command(b.key(1, "vs"))
                c.observe(name+"_ready", 4)
                for k, (button, seed) in enumerate(zip(keys, (None, 80., 185.))):
                    if seed is not None:
                        c.observe(name+"_active", 5, .1)
                        api.set_dataref(c.refs["ias"], seed)
                        before = c.observe(name+"_seed", 5, .2)
                        require(abs(before["ias"]-seed) < .1, name+" incorrect seed")
                    a.key(api, log, button, duration=duration, wait=.015)
                    s = c.watch(name+"_"+str(k), duration+.45)
                    results.append(dict(mode=s["vertical_mode"], ias=s["ias"], changes=s["ref_limits"],
                                        state=s["ref_state"], inputs=s["ref_inputs"]))
                    require(s["flight_director_mode"] == 1 and not s["servos"], "Lost uncoupled FD")
                    if s["vertical_mode"] != 5:
                        break
                print(name, results, flush=True)
                c.command(park.CLEAR)
                c.wait(name+"_clear", lambda s: s["flight_director_mode"] == 0)
    finally:
        try:
            if api.get_scalar(c.refs["flight_director_mode"]):
                c.command(park.CLEAR)
        finally:
            t.pause(api, True, 10)
        off = c.read("isolated")
        require(off["paused"] and not off["flight_director_mode"], "Director remained active")
        for key in d.DIALS:
            if abs(off[key]-first[key]) > .01:
                api.set_dataref(c.refs[key], first[key])
        last = c.read("restored")
        require(all(abs(last[k]-first[k]) <= .01 for k in d.DIALS)
                and last["ap_disc_events"] == first["ap_disc_events"], "Unexpected dial or AP change")
    if args.verify:
        check(log)
    log["status"] = "passed" if args.verify else "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--verify", action="store_true")
    p.set_defaults(messages=False)
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, cases={}, status="incomplete", observations=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"keys.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                run(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
