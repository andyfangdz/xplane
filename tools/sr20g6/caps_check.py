"""Disposable simulator deployment test after a paused, high-altitude cruise card."""
import argparse
import json
from pathlib import Path
import time

import caps
from lifecycle import field_path, verify_aircraft
import trial as t
from release import VERSION


DISCONNECT = "sim/autopilot/servos_off_any"
READ = {k: t.REFS[k] for k in ("time","paused","path_override","heading_status","alt_status",
    "vertical_mode","servos","running","kias","pitch","bank","hdg","fpm","throttle","rpm",
    "tas_mps","elevation_m","kg")}
READ.update(version=t.MOD+"version", active=t.MOD+"active", matched=t.MOD+"aircraft_match",
            height_m=t.POS+"y_agl", vy=t.POS+"local_vy", replay="sim/time/is_in_replay",
            pin=caps.REFS[0], cover=caps.REFS[1], handle=caps.REFS[2], deployed=caps.REFS[3],
            native=caps.SWITCH,area="sim/aircraft/specialcontrols/acf_chute_area",
            axial_pitot=t.MOD+"caps_axial_pitot", raw_ias=t.POS+"indicated_airspeed",
            standby="sim/cockpit2/gauges/indicators/airspeed_kts_stby",
            alpha=t.POS+"alpha",beta=t.POS+"beta",
            opening_seconds="sr20g6/caps/opening_seconds",
            attach_y="sim/aircraft/specialcontrols/acf_chute_Y",
            attach_z="sim/aircraft/specialcontrols/acf_chute_Z", pitch_rate=t.POS+"Q",
            normal_g="sim/flightmodel/forces/g_nrml",axial_g="sim/flightmodel/forces/g_axil")


def sample(api, log, phase):
    rows = api.get_batch(READ.values())
    s = {k:rows[r][0] if isinstance(rows[r],list) else rows[r] for k,r in READ.items()}
    s.update(phase=phase, epoch=time.time(), agl_ft=s["height_m"]/.3048, actual_fpm=s["vy"]*60/.3048)
    log["trace"].append(s)
    if (s["version"] != log["version"] or s["matched"] != 1 or s["path_override"] or s["replay"]
            or (phase == "initial") != bool(s["paused"]) or (not s["paused"] and not s["active"])):
        raise RuntimeError("Lost flight identity or readiness")
    if s["agl_ft"] < 1800:
        raise RuntimeError("Reached test altitude floor")
    return s


def run(api, log):
    api.refresh_catalogs()
    acf = field_path(log.get("acf", t.PATH), log["version"])
    verify_aircraft(api, acf)
    api.require_datarefs(READ.values())
    for cmd in (DISCONNECT,*caps.COMMANDS,"sim/operation/pause_on","sim/operation/pause_off"):
        if cmd not in api.commands:
            raise RuntimeError(f"Missing command {cmd}")
    initial = sample(api,log,"initial")
    if (not t.mode_ok(initial,False) or not initial["running"] or initial["agl_ft"] <= 5000
            or not 95 < initial["kias"] < 165 or abs(initial["fpm"]) > 300 or abs(initial["bank"]) > 4
            or any(initial[k] for k in ("native","deployed","cover","pin","handle"))):
        raise RuntimeError("Requires a paused, stable, unpinned HDG/ALT cruise above 5000 ft AGL")
    try:
        t.pause(api,False,6)
        time.sleep(.3)
        sample(api,log,"live")
        api.set_dataref(t.THROTTLE,0.)
        api.command(caps.COMMANDS[1],.2)
        deadline = time.monotonic()+30
        while time.monotonic()<deadline:
            time.sleep(.12)
            s = sample(api,log,"decelerate")
            if (not t.mode_ok(s,False) or s["native"] or s["deployed"] or s["agl_ft"]<4800
                    or s["kias"]<90 or abs(s["bank"])>8):
                raise RuntimeError("Lost level-flight setup")
            if s["kias"] <= 125 and s["cover"] and s["throttle"] < .01:
                break
        else:
            raise TimeoutError("Did not reach the simulator test entry speed")
        api.command(DISCONNECT,.2)
        time.sleep(.35)
        verify_aircraft(api, acf)
        entry = log["entry"] = sample(api,log,"entry")
        if (entry["servos"] or entry["pin"] or not entry["cover"] or entry["handle"]
                or entry["native"] or entry["deployed"] or not 85 < entry["kias"] < 130
                or entry["agl_ft"] < 4700 or abs(entry["bank"]) > 10 or entry["throttle"]>.01):
            raise RuntimeError("Unsafe or ambiguous test state before the simulated pull")
        api.command(caps.COMMANDS[2],1.6)
        deadline = time.monotonic()+55
        release = None
        while time.monotonic()<deadline:
            time.sleep(.09)
            s = sample(api,log,"descent" if release else "pull")
            if s["servos"]:
                raise RuntimeError("Autopilot re-engaged")
            if release is None:
                if s["native"] == 1 and s["deployed"] == 1 and s["handle"] >= .99:
                    release = log["release"] = s
                elif s["time"]-entry["time"]>4:
                    raise RuntimeError("No native deployment readback")
            elif not s["native"] or not s["deployed"]:
                raise RuntimeError("Native parachute released unexpectedly")
            if s["agl_ft"] < 2200 or (release and s["time"]-release["time"]>=30):
                break
        else:
            raise TimeoutError("Deployment observation timed out")
        if not release or release["agl_ft"]-s["agl_ft"] < 100:
            raise RuntimeError("No measurable descent after release")
        rows = [r for r in log["trace"] if r["time"] >= release["time"]]
        log["observed"] = dict(duration_s=s["time"]-release["time"],
            loss_ft=release["agl_ft"]-s["agl_ft"], final_kias=s["kias"],
            final_actual_fpm=s["actual_fpm"], minimum_fpm=min(r["actual_fpm"] for r in rows),
            maximum_bank_deg=max(abs(r["bank"]) for r in rows),
            pitch_range_deg=[min(r["pitch"] for r in rows),max(r["pitch"] for r in rows)])
        print(log["observed"],flush=True)
    finally:
        t.pause(api,True,6)
        log["paused_after"] = api.get_scalar(t.PAUSED)
    log["status"] = "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version",type=int,default=VERSION)
    p.add_argument("--acf", default=t.PATH)
    p.add_argument("--port",type=int,required=True)
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    log = dict(status="incomplete",version=args.version,trace=[],refs=READ,acf=args.acf)
    with (args.out/"caps.json").open("x",encoding="utf8") as stream:
        try:
            with t.XPlaneApi(args.port,workers=24,timeout=5) as api:
                run(api,log)
        except Exception as exc:
            log["error"]=repr(exc)
            raise
        finally:
            json.dump(log,stream,indent=2)
            print(log["status"],args.out,flush=True)


if __name__ == "__main__":
    main()
