"""Exercise a low-speed coupled TO/GA transition at a safe simulator altitude.

Hidden 1.39 systems trial after systems_entry.py. Uses a heading and native
VS descent as a reproducible proxy. No real approach, navigator sequencing,
pilot input, direct mode, servo, trim or override writes. The optional
coupled function in SR20 11934-S57 is distinct from the base POH 4-22
manual balked landing. A fresh flight is required after each observation.
"""
import argparse
import hashlib
import json
from pathlib import Path

import afcs_card as a
import afcs_goaround as ga
import afcs_minimum as m
import afcs_power as power
import afcs_usp as slow
import air_sensors as air
from backup_card import require
import capture
from lifecycle import verify_aircraft
from sensor_labels import frame_at
import toga_card as toga
import trial as t

REFS = {**ga.REFS, **slow.REFS, **{k: t.REFS[k] for k in ("rpm", "map_inhg", "kg")}}
DIALS = ("altitude_dial_ft", "vvi_dial_fpm")


class Approach(m.SpeedRun):
    def read(self, name, paused=False):
        s = a.sample(self.api, self.log, name)
        require(all(s[k] == 1 for k in ("enabled", "aircraft_match", "avionics", "running",
                                       "autopilot_has_power", "servos"))
                and not any(s[k] for k in (*slow.GUARDS, "ap_disc_cause", "warning", "gpu"))
                and s["paused"] == paused and (paused or s["active"]) and s["version"] == 139
                and s["feed"] > .01 and s["view"] == self.initial["view"] and not any(s["backup"])
                and s["flight_director_mode"] == 2 and abs(s["pilot"]) < .01
                and abs(s["mixture"]-self.initial["mixture"]) < .02, name+" AP, sensor or ownership")
        require(abs(s["bank"]) < 16 and -12 < s["pitch"] < 16 and abs(s["Q"]) < 18
                and 74 < s["kias"] < (108 if s["flaps"] > .52 else 145)
                and -8 < s["alpha"] < 13 and .57 < s["g"] < 1.5 and 5510 < s["pa_ft"] < 6450
                and abs(s["fpm"]) < 2100, name+" approach guard")
        return s

    def watch(self, name, duration):
        first = self.read(name)
        return self.until(name, lambda s: s["time"]-first["time"] >= duration, duration+2.)

    def picture(self, name):
        self.snap(name)
        s = self.log["captures"][name]["before"]
        print(" ".join(f"{k}={s[k]:.2f}" for k in
                       ("kias", "flaps", "pitch", "fd_pitch", "fpm", "pa_ft", "vvi_dial_fpm",
                        "heading_mode", "vertical_mode", "trim", "rpm")), flush=True)
        return s

    def descent(self):
        self.read("frozen", True)
        t.pause(self.api, False, 10)
        self.read("entry")
        self.api.set_dataref(toga.DIAL, 7000.)
        self.set_power(.14)
        self.until("first", lambda s: s["kias"] <= 119, 35)
        self.set_flaps(.5)
        if self.args.flaps == 100:
            self.until("second", lambda s: s["kias"] <= 99 and s["flaps"] >= .49, 42)
            self.set_flaps(1.)
        self.until("configure", lambda s: s["kias"] <= 95
                   and abs(s["flaps"]-self.args.flaps/100) < .01, 48)
        self.set_power(.38 if self.args.flaps == 100 else .25)
        self.until("slow", lambda s: s["kias"] < 93., 22)
        a.key(self.api, self.log, slow.VS, duration=.12, wait=.2)
        for _ in range(10):
            s = self.read("select")
            require(s["vertical_mode"] == 4 and s["vvi_status"] == 2 and s["heading_mode"] == 1
                    and abs(s["altitude_dial_ft"]-7000.) < 1., "Unable to select descent")
            delta = s["vvi_dial_fpm"]+500.
            if abs(delta) <= 50:
                break
            a.key(self.api, self.log, toga.NUDGE["down" if delta > 0 else "up"], duration=.12, wait=.14)
        else:
            raise RuntimeError("VS did not converge")
        self.until("approach", lambda s: -750 < s["fpm"] < -300 and 82 < s["kias"] < 92, 12)
        self.watch("stable", 1.2)
        s = self.picture("descent")
        require(-840 < s["fpm"] < -235 and 80 < s["kias"] < 94 and s["vertical_mode"] == 4,
                "No measured descent")

    def climb(self):
        t.pause(self.api, False, 10)
        decision = self.read("decision")
        a.key(self.api, self.log, toga.TOGA, duration=.13, wait=.02)
        entry = self.read("select_ga")
        # Use the same nominal 3 s power-lever travel as the staged
        # manual comparison. Let the native pitch bars slew in parallel.
        s = entry
        for _ in range(160):
            travel = (s["time"]-decision["time"])/3.
            self.set_power(decision["throttle"]+(1-decision["throttle"])*min(1., travel))
            s = self.read("power")
            if travel >= 1.:
                break
        else:
            raise RuntimeError("No observed power travel")
        require(s["throttle"] > .998, "Power incomplete before retraction")
        if self.handle > .51:
            self.set_flaps(.5)
        self.until("recover", lambda s: s["time"]-entry["time"] > 6.5
                   and abs(s["flaps"]-.5) < .01 and s["kias"] >= 85 and s["fpm"] > 160, 20)
        self.picture("climbing")
        t.pause(self.api, False, 10)
        self.set_flaps(0.)
        self.until("retract", lambda s: s["flaps"] < .01, 12)
        self.watch("clean", 6.)
        self.picture("clear")


def assess(log, folder):
    cs = log["captures"]
    require(set(cs) == {"descent", "climbing", "clear"}, "Incomplete go-around")
    rows = log["trace"]
    for k, v in cs.items():
        pix = air.ap_pixels(frame_at(folder, log, k))
        require(pix["ap"] and not pix["fd"] and max(pix["amber"], pix["red"]) < 12, k+" AP cell")
        for s in (v["before"], v["after"]):
            if k == "descent":
                require(80 <= s["kias"] <= 94 and -840 < s["fpm"] < -235 and s["vvi_status"] == 2
                        and abs(s["flaps"]-log["flaps"]/100) < .01, "Entering VS descent")
            else:
                require(s["heading_mode"] == s["vertical_mode"] == 10 and s["lateral"] == s["vertical"] == 2
                        and abs(s["target"]-7) < .01 and abs(s["fd_pitch"]-7) < .25
                        and abs(s["flight_director_roll_deg"]) < .5 and s["altitude_hold_armed"]
                        and s["fpm"] > 150 and s["throttle"] > .98
                        and abs(s["flaps"]-(.5 if k == "climbing" else 0.)) < .01, k+" coupled GA")
    require(all(s["servos"] and s["flight_director_mode"] == 2 and not s["warning"]
                and s["ap_disc_events"] == rows[0]["ap_disc_events"] for s in rows), "Lost AP")
    decision = next(s for s in rows if s["phase"] == "decision")
    active = [r for r in rows if r["time"] >= decision["time"]]
    climb = next(s for s in active if s["fpm"] > 0)
    peak = max(s["rpm"] for s in active)
    full = next(s for s in active if s["throttle"] >= .999)
    travel = full["time"]-decision["time"]
    if log.get("ramp_s"):
        ramp = [s for s in active if s["time"] <= full["time"]]
        require(log["ramp_s"] == 3 and 2.98 <= travel <= 3.42 and len(ramp) >= 12,
                "Insufficient evidence of 3 s lever travel")
        require(all(abs(s["flaps"]-log["flaps"]/100) < .01 for s in ramp)
                and all(0 < r["time"]-s["time"] <= .24 and s["throttle"]-.001 <= r["throttle"]
                        and r["throttle"]-s["throttle"] < .10 for s,r in zip(ramp,ramp[1:])),
                "Lever travel or flap schedule")
        require(peak < 2710., f"Governor overshoot {peak:.2f} RPM")
    return dict(peak_rpm=peak, power_s=travel, kias=decision["kias"], fpm=decision["fpm"], minimum=min(s["kias"] for s in active),
                loss_ft=decision["pa_ft"]-min(s["pa_ft"] for s in active),
                positive_s=climb["time"]-decision["time"], end_fpm=rows[-1]["fpm"])


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    api.require_datarefs(set(REFS.values()))
    for cmd in (slow.VS, toga.TOGA, toga.OFF, toga.POP, *toga.NUDGE.values()):
        require(cmd in api.commands, "Missing "+cmd)
    log["refs"] = REFS
    before = log["initial"] = a.sample(api, log, "start")
    a.guard(before, args.version)
    ga.guard(before, True)
    a.check_capture(api, args, before)
    power.verify_faults(before, None)
    toga.setup(before, False)
    require(abs(before["handle"]) < .01 and .55 < before["throttle"] < .95, "Unexpected entry controls")
    aircraft = Approach(api, args, log)
    capture.command(api, toga.POP)
    try:
        aircraft.descent()
        aircraft.climb()
    finally:
        try:
            t.pause(api, True, 10)
            verify_aircraft(api, args.acf)
            require(api.get_scalar(t.PAUSED) == 1, "Restoration requires pause")
            try:
                aircraft.set_power(before["throttle"])
            finally:
                if aircraft.handle:
                    aircraft.set_flaps(0.)
            if api.get_scalar(REFS["flight_director_mode"]) or api.get_scalar(REFS["servos"]):
                a.key(api, log, toga.OFF, wait=.3)
            require(not api.get_scalar(REFS["flight_director_mode"]) and not api.get_scalar(REFS["servos"]),
                    "Director still selected")
            require(min(abs(api.get_scalar(toga.DIAL)-val) for val in (7000., before["altitude_dial_ft"])) < 1.,
                    "Selected altitude changed externally")
            for key in DIALS:
                if abs(api.get_scalar(REFS[key])-before[key]) > .01:
                    api.set_dataref(REFS[key], before[key])
        finally:
            capture.command(api, toga.POP)
        log["after"] = a.sample(api, {"trace": [], "refs": REFS}, "restored")
        end = log["after"]
        require(end["paused"] and not end["flight_director_mode"] and not end["servos"]
                and all(abs(before[k]-end[k]) < .012 for k in (*DIALS, "throttle", "handle")),
                "Restoration incomplete")
    if args.verify:
        log["result"] = assess(log, args.out)
    log["status"] = "passed" if args.verify else "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--flaps", choices=(50, 100), required=True, type=int)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, flaps=args.flaps, ramp_s=3, status="incomplete", trace=[], commands=[],
               captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"approach.json").open("x", encoding="utf8") as out:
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
