"""Measure native servo release commands during one AP SERVOS breaker trip.

Diagnostic only. Requires the dedicated 1.39K trial in the paused offshore
HDG/ALT fixture. Only a disconnect command is possible. The command runs
while the breaker is still open. The initial states of the selected modes
and servos are observed again after power returns. Reload between runs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_power as power
from backup_card import require
from lifecycle import verify_aircraft
import trial as t


REQUESTS = {"off": a.AP+"servos_off_any", "down": a.AP+"fdir_servos_down_one"}
EXTRA = {
    "side": t.AP+"autopilot_source", "on_or_cws": t.AP+"autopilot_on_or_cws",
    "override_fd": "sim/operation/override/override_flightdir",
    "override_nav": "sim/operation/override/override_nav_heading",
}
CASE = "ap_servos"


def authorize(s, method):
    """Never send a toggle or a step-down to an already released director."""
    a.guard(s, 139, interrupted_feed=CASE)
    power.verify_faults(s, CASE)
    require(s["active"] and not s["paused"] and s["autopilot_has_power"]
            and not any(s[k] for k in ("servos", "side", "disc_held", "override_fd", "override_nav",
                                       "approach_status", "glideslope_status", "external"))
            and s["flight_director_mode"] == 2 and s["ap_disc_cause"] == 4
            and s["heading_mode"] == 1 and s["vertical_mode"] == 6
            and s["source"] == 2 and abs(s["latitude"]-32) < 1 and abs(s["longitude"]+121) < 1,
            "No outstanding servo demand on the failed pilot unit")
    return REQUESTS[method]


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    log["refs"] = {**power.REFS, **EXTRA}
    api.require_datarefs(set(log["refs"].values()))
    for cmd in (REQUESTS[args.method], a.YOKE_DISCONNECT, t.MOD+"cb_"+CASE):
        require(cmd in api.commands, "Missing "+cmd)
    init = log["initial"] = a.sample(api, log, "initial")
    a.guard(init, args.version)
    a.check_capture(api, args, init)
    power.verify_faults(init, None)
    require(init["paused"] and a.heading_alt(init) and init["source"] == 2 and init["on_or_cws"]
            and init["gps_solution"] == 3 and init["gps_id"] in ("", "KLAX")
            and abs(init["latitude"]-32) < 1 and abs(init["longitude"]+121) < 1
            and abs(init["pa_ft"]-6000) < 80 and abs(init["bank"]) < 3 and abs(init["fpm"]) < 200
            and not any(init[k] for k in (*power.PRISTINE, "side", "override_fd", "override_nav")),
            "Requires clean paused offshore HDG/ALT cruise")

    def read(label, interrupted=False):
        s = a.sample(api, log, label)
        a.guard(s, args.version, interrupted_feed=CASE if interrupted else None)
        power.verify_faults(s, CASE if interrupted else None)
        require(s["active"] and not s["paused"] and 60 < s["tas_mps"] < 88
                and not any(s[k] for k in ("side", "override_fd", "override_nav",
                                           "external", "pfd_overlay", "disc_held"))
                and all(s[k] == init[k] for k in power.FIXED), "Outside cruise fixture")
        print(label, "servo/FD/lat/vert/CWS/warning", *(s[k] for k in
              ("servos", "flight_director_mode", "heading_mode", "vertical_mode", "on_or_cws",
               "ap_disc_cause")), flush=True)
        return s

    try:
        t.pause(api, False, 8)
        time.sleep(.65)
        require(a.heading_alt(read("normal")), "Unstable cruise")
        with power.interrupt(api, log, CASE):
            cmd = authorize(read("failed", True), args.method)
            a.key(api, log, cmd, duration=.11, wait=.12)
            read("requested", True)
            time.sleep(.45)
            read("held", True)
        read("reset")
        time.sleep(.7)
        last = read("restored")
        if not last["servos"] and last["ap_disc_cause"]:
            a.key(api, log, a.YOKE_DISCONNECT, duration=.28, wait=.40)
            read("ack")
    finally:
        t.pause(api, True, 8)
        final = log["after"] = a.sample(api, log, "paused")
        a.guard(final, args.version)
        power.verify_faults(final, None)
        require(final["paused"] and not any(final[k] for k in power.PRISTINE),
                "Incomplete test cleanup")
    log["status"] = "observations_only"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--acf", required=True, choices=("Aircraft/SR20 G6 Field Trials/r139k/SR20_G6.acf",))
    p.add_argument("--version", type=int, required=True, choices=(139,))
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--method", choices=REQUESTS, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               status="incomplete", method=args.method, acf=args.acf, trace=[], commands=[])
    with (args.out/"interlock.json").open("x", encoding="utf8") as out:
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
