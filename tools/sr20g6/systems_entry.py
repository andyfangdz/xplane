"""Create an offshore systems-test entry, never a POH performance result.

Use only on a fresh 1.39 trial in the hidden test harness. Start the same
6,000 ft flight (2,000 ft on the isolated ILS exercise), synchronize the bug after the first moving frame and use
the normal power, authority and stability checks. Stop when HDG/ALT,
sensors and avionics are ready for fault injection. No steady-state speed
or consumption is reported. For those use the full trial.py cruise window.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_power as p
import air_sensors as air
from backup_card import require
import trial as t


STANDARD = (32., -121.)
# South of Santa Catalina, in range of the simulator's SXC VORTAC.
SXC = (33.025, -118.600)
# Deliberately offset over the ocean, below the simulated 06R glideslope.
# Start about 33 seconds farther back along the same inbound track.
# Gyro and power stabilization can take the entire first 34 seconds.
# Allow time to observe white LOC before capture without delaying APR.
ILS = (33.900, -118.664)


def entry_site(args):
    if getattr(args, "ils", False):
        return ILS
    return SXC if args.vor else STANDARD


def guard_entry(s, args):
    if entry_site(args) != ILS:
        a.guard(s, args.version)
        return
    a.guard_equipment(s, args.version)
    require(abs(s["latitude"]-ILS[0]) < .06 and abs(s["longitude"]-ILS[1]) < .08
            and 1930 < s["pa_ft"] < 2070 and 115 < s["kias"] < 143
            and abs(s["bank"]) < 8 and abs(s["pitch"]) < 8 and abs(s["fpm"]) < 350
            and abs(s["flaps"]) < .01, "Outside the ILS entry area")


def setup_target(args):
    target = t.targets(args)
    if getattr(args, "headroom", False):
        require(not args.vor and not args.ils and args.alt == 6000 and args.map == 22.3,
                "Additional height is for the offshore VS check only")
        # Reuse the ordinary 6,000 ft power setting for an observation
        # at 6,200 ft. There is no published cruise score at this point.
        args.alt = 6200
        target = dict(target, pa_ft=args.alt, power_setting_from_ft=6000, systems_only=True)
    return target


def flight_request(args, target):
    request = t.request(args, target)
    if entry_site(args) != STANDARD:
        lat, lon = entry_site(args)
        data = request["data"]
        data["lle_air_start"].update(latitude=lat, longitude=lon)
        data["weather"]["definition"].update(latitude_in_degrees=lat, longitude_in_degrees=lon)
    return request


def settled(s, target):
    """Conditions required on every reading in the final acquisition window."""
    return (t.mode_ok(s, False) and abs(s["bank"]) < 2 and abs(s["pitch"]) < 6
            and abs(s["fpm"]) < 55 and abs(s["pa_ft"]-target["pa_ft"]) < 30
            and 125 < s["kias"] < 134 and abs(s["flaps"]) < .005
            and abs(s["kg"]-target["weight_lb"]*t.KG) < 1.25
            and s["wind_mps"] < .25 and abs(s["isa_delta"]) < .75
            and min(s["fuel_0"], s["fuel_1"]) > 0)


def acquire(api, args, log):
    entry = log["paused"][-1]["time"]
    target = log["target"]
    deadline = time.monotonic()+55
    stable = 0
    while time.monotonic() < deadline:
        s = t.snapshot(api, log, "acquisition")
        age = s["time"]-entry
        require(0 <= age < 45 and not s["paused"] and not s["path_override"], "Air start interrupted")
        if age < 2.5 or not (t.mode_ok(s, False) and s["kias"] > 70 and s["rpm"] > 1500):
            require(not stable and age <= 12 and (age < 6 or 70 < s["kias"] < 195), "Failed to acquire")
            time.sleep(.2)
            continue
        t.safety(s, args)
        stable = stable+1 if t.adjust(api, s, args, target) and settled(s, target) else 0
        recent = log["acquisition"][-4:]
        if (stable >= 4 and s["time"]-recent[0]["time"] >= 1.6
                and t.power_stable(recent, args, target)):
            t.correct_mass(api, target["weight_lb"])
            return
        time.sleep(.62)
    raise TimeoutError("No stable power or AP")


def ready(s, gyros, site=STANDARD):
    return (a.heading_alt(s) and s["flight_director_mode"] == 2 and s["source"] == 2
            and s["gps_id"] in ("", "KLAX") and s["gps_solution"] == 3 and s["ap_lamp"]
            and abs(s["latitude"]-site[0]) < 1 and abs(s["longitude"]-site[1]) < 1
            and min(gyros["spin"][:2]) >= .97 and not any(gyros["gyro_flag"][:2])
            and not any(s[k] for k in (*p.PRISTINE, "afcs_faults", "ap_disc_events", "pfd_overlay"))
            and s["afcs_pft_state"] == 4 and not any(s["backup"]))


def verify_entry(api, args, log):
    site = entry_site(args)
    refs = {k: air.REFS[k] for k in ("spin", "gyro_flag")}
    panel = log["panel"] = dict(refs=dict(p.REFS, afcs_faults=t.MOD+"afcs_faults",
                                          afcs_pft_state=t.MOD+"afcs_pft_state"), trace=[], gyros=[])
    api.require_datarefs([*refs.values(), *panel["refs"].values()])
    end = time.monotonic()+40
    valid_since = None
    while time.monotonic() < end:
        s = t.snapshot(api, log, "checks")
        t.safety(s, args)
        panel_state = a.sample(api, panel, "checks")
        guard_entry(panel_state, args)
        raw = api.get_batch(refs.values())
        gyros = {k: raw[v][:2] for k, v in refs.items()}
        panel["gyros"].append(gyros)
        if (settled(s, log["target"]) and ready(panel_state, gyros, site)
                and t.power_stable((log["acquisition"]+log["checks"])[-4:], args, log["target"])):
            if valid_since is None:
                valid_since = s["time"]
            if s["time"]-valid_since >= 1.0:
                t.pause(api, True, 10)
                last = a.sample(api, panel, "paused")
                guard_entry(last, args)
                p.verify_faults(last, None)
                require(last["paused"] and ready(last, gyros, site), "Lost entry at pause")
                t.show(s)
                return
        else:
            valid_since = None
        time.sleep(.22)
    raise TimeoutError("Instruments, power or guidance did not stabilize")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--acf", required=True)
    parser.add_argument("--version", type=int, required=True)
    sites = parser.add_mutually_exclusive_group()
    sites.add_argument("--headroom", action="store_true", help="6,200 ft entry for the long VS descent")
    sites.add_argument("--vor", action="store_true", help="start south of SXC for the VOR course check")
    sites.add_argument("--ils", action="store_true", help="dedicated offshore 2,000 ft localizer intercept")
    parser.set_defaults(case="cruise", alt=6000, map=22.3, rpm=2500, flaps=0, isa=0, set=None,
                        wb_route=True, baseline=False, offset=None, lead=55., climbing=False, throttle=None, mixture=None)
    args = parser.parse_args()
    if not t.field_trial(args.acf, 139, probe=True) or args.version != 139:
        parser.error("Use a separate 1.39 systems trial")
    if args.vor and args.acf.split("/")[-2] < "r139x":
        parser.error("VOR entry requires the 1.39X or later trial")
    if args.ils:
        if args.acf.split("/")[-2] < "r139y":
            parser.error("ILS entry requires the 1.39Y or later trial")
        args.alt, args.map = 2000, 21.6
    target = setup_target(args)
    log = dict(args=vars(args), target=target, request=flight_request(args, target), status="incomplete",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               trial_sha256=hashlib.sha256(Path(t.__file__).read_bytes()).hexdigest(), started=time.time())
    args.out.mkdir(parents=True, exist_ok=False)
    with (args.out/"entry.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, timeout=45, workers=16) as api:
                try:
                    t.load(api, args, log)
                    t.setup(api, args, log)
                    acquire(api, args, log)
                    verify_entry(api, args, log)
                finally:
                    if "sim/operation/pause_on" in api.commands:
                        t.pause(api, True, 10)
                    t.restore(api, log)
                log["status"] = "systems_entry_only"
        except Exception as exc:
            log.update(error=repr(exc), status="failed")
            raise
        finally:
            log["finished"] = time.time()
            json.dump(log, out, indent=1, default=str, allow_nan=False)
            print(log["status"], "wall seconds", round(log["finished"]-log["started"], 2), flush=True)


if __name__ == "__main__":
    main()
