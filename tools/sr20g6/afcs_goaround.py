"""Check actual native AP continuity across an airborne TO/GA selection.

Operate only a hidden offshore SR20 systems trial after a fresh HDG/ALT
entry. No AP engagement, pilot controls, failure, servo, override, pitch
target or mode writes. Restore the altitude dial with both channels off.
The brief observation does not constitute a missed approach.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
from afcs_director import mode_glyphs
import afcs_power as power
import afcs_trim
import air_sensors as air
from backup_card import require
import capture
from lifecycle import verify_aircraft
from sensor_labels import frame_at
import toga_card as toga
import trial as t

REFS = {
    **power.REFS,
    **{k: toga.REFS[k] for k in ("target", "lateral", "vertical", "height")},
    **{k: afcs_trim.REFS[k] for k in ("side", "override_fd", "override_nav")},
    **{k: t.MOD+k for k in ("afcs_faults", "afcs_releases", "afcs_release_blocked")},
    "override_fd_pitch": "sim/operation/override/override_flightdir_ptch",
    "override_fd_roll": "sim/operation/override/override_flightdir_roll",
}
GUARDS = (*power.PRISTINE, "side", "override_fd", "override_fd_pitch", "override_fd_roll",
          "override_nav", "external", "pfd_overlay", "afcs_faults")


def guard(s, paused, *, site=(32., -121.)):
    require(s["enabled"] and s["aircraft_match"] and s["version"] == 139
            and not s["replay"] and not s["path_override"] and not s["on_ground"]
            and s["paused"] == paused and (paused or s["active"]) and not s["gpu"]
            and s["running"] and s["avionics"] and s["autopilot_has_power"]
            and not any(s[k] for k in GUARDS if k != "disc_held") and not any(s["backup"])
            and not any(s["override_"+k] for k in a.OVERRIDES), "Lost healthy pilot director")
    require(abs(s["latitude"]-site[0]) < 1 and abs(s["longitude"]-site[1]) < 1 and s["view"] == 1026
            and abs(s["bank"]) < 15 and abs(s["pitch"]) < 14 and 103 < s["kias"] < 145
            and abs(s["fpm"]) < 2100 and 5650 < s["pa_ft"] < 6380 and abs(s["flaps"]) < .01,
            "Go-around outside offshore conditions")


def assess(log, folder):
    rows = log["trace"]
    held = [r for r in rows if r["phase"] == "hold"]
    entry = log["entry"] == "coupled"
    require(held and len(held) >= 6 and held[-1]["time"]-held[0]["time"] >= 5,
            "No sustained go-around sample")
    late = [r for r in held if held[-1]["time"]-r["time"] < .75]
    active = [s for s in rows if s["phase"] in ("ready", "hold", "ga_before", "ga_after", "nudge")]
    require(len(late) >= 3, "Insufficient bar observations")
    before, after = log["initial"], log["after"]
    require(before["paused"] and a.heading_alt(before) and after["paused"]
            and not after["servos"] and not after["flight_director_mode"]
            and abs(after["altitude_dial_ft"]-before["altitude_dial_ft"]) < 1,
            "Initial state or restoration")
    frame = frame_at(folder, log, "ga")
    pixels = air.ap_pixels(frame)
    return dict(
        continuity=all(s["servos"] == entry and s["flight_director_mode"] == (2 if entry else 1)
                       for s in active),
        pitch_response=(not entry or (held[-1]["pitch"] > before["pitch"]+1.
                                      and held[-1]["fpm"] > 150)),
        modes=all(r["vertical_mode"] == r["heading_mode"] == 10 and r["lateral"] == r["vertical"] == 2
                  and r["altitude_hold_armed"] == 1 for r in late),
        guidance=all(abs(r["target"]-7.) <= .01 and abs(r["flight_director_pitch_deg"]-7.) <= .25
                     and abs(r["flight_director_roll_deg"]) < .5 for r in late),
        annunciations=mode_glyphs(frame) == ["GA", "GA"],
        indication=pixels["ap" if entry else "fd"] and not pixels["fd" if entry else "ap"]
                   and max(pixels["amber"], pixels["red"]) < 12,
        release=all(s[k] == before[k] for s in rows
                    for k in ("ap_disc_events", "afcs_releases", "afcs_release_blocked")),
        pilot=log["adjusted"]["vertical_mode"] == 3 and log["adjusted"]["pitch_status"] == 2
              and abs(log["adjusted"]["flight_director_pitch_deg"]-(7.5 if log["nudge"] == "up" else 6.5)) < .1,
    )


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    api.require_datarefs(set(REFS.values()))
    log["refs"] = REFS
    for cmd in (toga.TOGA, a.YOKE_DISCONNECT, toga.OFF, toga.POP, toga.NUDGE[args.nudge], capture.SHOT):
        require(cmd in api.commands, "Missing "+cmd)

    def observe(label, duration=0., paused=False):
        start = None
        end = time.monotonic()+duration*2+4
        while time.monotonic() < end:
            s = a.sample(api, log, label)
            guard(s, paused)
            if start is None:
                start = s["time"]
            if s["time"]-start >= duration:
                return s
            time.sleep(.028)
        raise TimeoutError(label)

    before = log["initial"] = observe("initial", paused=True)
    a.guard(before, args.version)
    a.check_capture(api, args, before)
    power.verify_faults(before, None)
    toga.setup(before, False)
    require(not before["disc_held"] and not before["ap_disc_events"], "Not a clean start")
    changed = False
    capture.command(api, toga.POP)
    try:
        t.pause(api, False, 10)
        try:
            observe("live")
            api.set_dataref(toga.DIAL, 7000.)
            changed = True
            if args.entry == "manual":
                a.key(api, log, a.YOKE_DISCONNECT, wait=.42)
            s = observe("ready", 1.)
            require(s["servos"] == (args.entry == "coupled") and abs(s["altitude_dial_ft"]-7000.) < 1
                    and not s["disc_held"], "Unexpected preselection")
            a.key(api, log, toga.TOGA, wait=.01)
            # Both M traces showed the FD slewing by about 2 deg/s.
            # Preserve the whole transition and score the settled final 0.75 s.
            held = observe("hold", 5.2)
            print("AP, FD, GA, pitch", *(held[k] for k in ("servos", "flight_director_mode",
                  "vertical", "target", "flight_director_pitch_deg", "pitch", "fpm")), flush=True)
            t.pause(api, True, 10)
            start = observe("ga_before", paused=True)
            capture.screenshot(api, args.xplane/"Output"/"screenshots", args.out, "ga", log, paused=True)
            log["captures"]["ga"].update(before=start, after=observe("ga_after", paused=True))
            t.pause(api, False, 10)
            a.key(api, log, toga.NUDGE[args.nudge], wait=.02)
            log["adjusted"] = observe("nudge", 1.35)
        finally:
            try:
                verify_aircraft(api, args.acf)
                if api.get_scalar(t.PAUSED):
                    t.pause(api, False, 10)
                a.key(api, log, toga.OFF, wait=.4)
            finally:
                t.pause(api, True, 10)
            if changed:
                require(abs(api.get_scalar(toga.DIAL)-7000.) < 1 and not api.get_scalar(REFS["servos"])
                        and not api.get_scalar(REFS["flight_director_mode"]), "Altitude selector not free")
                api.set_dataref(toga.DIAL, before["altitude_dial_ft"])
    finally:
        capture.command(api, toga.POP)
    log["after"] = observe("after", paused=True)
    log["checks"] = assess(log, args.out)
    print(log["checks"], flush=True)
    if args.verify:
        require(all(log["checks"].values()), "GA result outside S57")
    log["status"] = "passed" if args.verify else "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--entry", choices=("manual", "coupled"), required=True)
    p.add_argument("--nudge", choices=tuple(toga.NUDGE), default="down")
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, entry=args.entry, nudge=args.nudge, status="incomplete", trace=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"ga.json").open("x", encoding="utf8") as out:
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
