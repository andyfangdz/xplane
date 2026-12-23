"""Check coupled TO/GA when power is initially insufficient.

Fresh offshore entry at 6,000 ft in a hidden, joystick-disabled 1.39
Field trial. The same VS descent as afcs_approach is followed by TO/GA
with approach power retained until the stall warning or a test bound.
This simulated exercise does not specify real aircraft procedures.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_approach as approach
import afcs_card as a
import afcs_goaround as ga
import afcs_power as power
import afcs_usp as slow
import air_sensors as air
from backup_card import require
import capture
from lifecycle import verify_aircraft
from sensor_labels import frame_at
import toga_card as toga
import trial as t

FLC = slow.b.key(1, "flc")
DIALS = (*approach.DIALS, "speed_ref")
REFS = {**approach.REFS, **slow.PROTECTION}


class Limited(approach.Approach):
    selected = False

    def read(self, name, paused=False):
        if not self.selected:
            s = super().read(name, paused)
            require(not s["usp"] and not s["usp_events"], "Unexpected protection before TO/GA")
            return s
        s = a.sample(self.api, self.log, name)
        if not slow.owned(s, "alt") and not paused:
            self.log.setdefault("split", []).append(self.log["trace"].pop())
            s = a.sample(self.api, self.log, name)
        require(slow.owned(s, "alt") and s["usp"] in (0, 1) and not s["usp_conflicts"]
                and all(s[k] == 1 for k in ("enabled", "aircraft_match", "avionics", "running",
                                             "autopilot_has_power", "servos"))
                and s["version"] == 139 and s["paused"] == paused and (paused or s["active"])
                and not any(s[k] for k in (*slow.stall.CLEAN, "override_esp", "ap_disc_cause", "gpu"))
                and s["feed"] > .01 and s["view"] == self.initial["view"] and not any(s["backup"])
                and abs(s["pilot"]) < .01 and s["flight_director_mode"] == 2
                and abs(s["mixture"]-self.initial["mixture"]) < .02, name+" AP, sensor or ownership")
        require(abs(s["bank"]) < 16 and -14 < s["pitch"] < 17 and abs(s["Q"]) < 18
                and 56 < s["kias"] < (106 if s["flaps"] > .52 else 141)
                and -9 < s["alpha"] < 14.5 and .58 < s["g"] < 1.47
                and 5370 < s["pa_ft"] < 6550 and abs(s["fpm"]) < 2290, name+" flight guard")
        return s

    def climb(self):
        t.pause(self.api, False, 10)
        decision = self.read("decision")
        self.selected = True
        a.key(self.api, self.log, toga.TOGA, duration=.13, wait=.12)
        # Pilot TO/GA press with the power still at its initial setting.
        # Keep watching the state until the bar and protection readbacks
        # are recorded, then advance even if a threshold was missed.
        event = mark = None
        deadline = time.monotonic()+76.
        while time.monotonic() < deadline:
            s = self.read("underpowered")
            now = s["time"]
            if mark is None or now-mark > .75:
                print(*(f"{k}={s[k]:.2f}" for k in ("time", "kias", "warning", "pitch", "fd_pitch",
                                                      "alpha", "fpm", "usp", "usp_kias")), flush=True)
                mark = now
            if event is None and (s["warning"] or s["usp"]):
                event = now
                self.log["event"] = s
                self.picture("onset")
                t.pause(self.api, False, 10)
            if (event is not None and now-event >= 2.5 or s["kias"] < 61 or s["alpha"] > 12.
                    or s["pa_ft"] < 5710 or s["fpm"] < -1480 or now-decision["time"] > 36.):
                break
            time.sleep(.022)
        else:
            raise TimeoutError("No usable GA speed change")
        self.picture("response")
        t.pause(self.api, False, 10)
        initial = self.read("increase")
        s = initial
        for _ in range(130):
            fraction = min(1., (s["time"]-initial["time"])/2.)
            self.set_power(initial["throttle"]+(1.-initial["throttle"])*fraction)
            s = self.read("advance")
            if fraction == 1:
                break
        else:
            raise RuntimeError("Incomplete power change")
        require(s["throttle"] > .998, "Power readback before retraction")
        if self.handle > .51:
            self.set_flaps(.5)
        # This is an offshore coupled test. Capture an established GA
        # first. Only then select FLC as an independent pilot action
        # to accelerate, preserving the 85 kt clean-up guard.
        self.until("recover", lambda r: r["time"]-initial["time"] >= 10.
                   and not r["usp"] and abs(r["flaps"]-.5) < .01 and r["fpm"] > 300
                   and r["kias"] >= 76.5 and abs(r["pitch"]-7.) < 1., 35.)
        self.watch("hold_ga", 2.)
        self.picture("climbing")
        t.pause(self.api, False, 10)
        a.key(self.api, self.log, FLC, duration=.12, wait=.19)
        for _ in range(13):
            s = self.read("select_flc")
            require(s["vertical_mode"] == 5 and abs(s["altitude_dial_ft"]-7000.) < 1.
                    and 80 <= s["speed_ref"] <= 90.1, "FLC selection or reference")
            if abs(s["speed_ref"]-90.) < .1:
                break
            a.key(self.api, self.log, toga.NUDGE["down"], duration=.12, wait=.14)
        else:
            raise RuntimeError("FLC did not reach 90 kt")
        self.until("accelerate", lambda r: r["vertical_mode"] == 5 and r["fpm"] > 150
                   and r["kias"] >= 85. and not r["usp"], 24.)
        self.picture("accelerating")
        t.pause(self.api, False, 10)
        entry = self.read("before_retract")
        require(entry["kias"] >= 85 and entry["fpm"] > 150 and entry["vertical_mode"] == 5,
                "Unable to retract while climbing")
        self.set_flaps(0.)
        self.until("retract", lambda r: r["flaps"] < .01, 12)
        self.watch("clean", 5.)
        self.picture("clear")


def assess(log, folder):
    shots = log["captures"]
    rows = log["trace"]
    require(set(shots) == {"descent", "onset", "response", "climbing", "accelerating", "clear"},
            "Insufficient-power protection not observed")
    require(not any(log["after"][k] for k in (*slow.AXES, "servos", "flight_director_mode")),
            "Director or channel still held")
    active = [r for r in rows if r["usp"]]
    require(active and active[0]["usp"] == 1 and rows[-1]["usp_events"] == 1
            and any(r["warning"] and abs(active[0]["time"]-r["time"]) < .4 for r in rows)
            and all(r["vertical_mode"] == r["heading_mode"] == 10 and r["usp"] == 1
                    and r["servos"] and abs(r["flight_director_roll_deg"]) < .5 for r in active[2:]),
            "Stall response or lateral protection")
    require(all(r["servos"] and r["flight_director_mode"] == 2 and not r["ap_disc_cause"]
                and not r["usp_conflicts"] and slow.owned(r, "alt") for r in rows),
            "AP or director continuity")
    for key in ("onset", "response", "climbing", "accelerating", "clear"):
        on = key in ("onset", "response")
        frame = frame_at(folder, log, key)
        p = slow.protection_pixels(frame)
        require(air.ap_pixels(frame)["ap"], key+" AP cell")
        if on:
            require(p["lateral"][0] >= 80 and p["vertical"][0] >= 80
                    and sum(v > 325 for x, y, v in p["red"]) >= 2, key+" protection status")
        elif key == "climbing":
            require(ga.mode_glyphs(frame) == ["GA", "GA"] and not any(v > 325 for x, y, v in p["red"]),
                    key+" active GA")
        else:
            require(not any(v > 325 for x, y, v in p["red"]), key+" unexpected protection")
        for s in (shots[key]["before"], shots[key]["after"]):
            require(s["paused"] and s["usp"] == int(on), key+" ownership")
            if on or key == "climbing":
                require(s["heading_mode"] == s["vertical_mode"] == 10 and abs(s["target"]-7.) < .01
                        and abs(s["fd_pitch"]-(s["usp_pitch"] if on else 7.)) < .3, key+" GA commands")
                if not on:
                    require(s["kias"] > 76 and s["fpm"] > 300 and not s["warning"] and s["throttle"] >= .99
                            and abs(s["flaps"]-.5) < .01 and abs(s["pitch"]-7.) < 1., key+" established GA")
            else:
                require(s["vertical_mode"] == 5 and abs(s["speed_ref"]-90.) < .1 and s["kias"] >= 85
                        and s["fpm"] > 150 and not s["warning"] and s["throttle"] >= .99
                        and abs(s["flaps"]-(.5 if key == "accelerating" else 0.)) < .01, key+" FLC commands")
    require(all(r["usp_pitch"] <= 7.01 for r in active if r["time"] >= active[0]["time"]+.3),
            "GA protection commanded above the selected pitch")
    require(shots["response"]["before"]["fd_pitch"] < 6.5, "Protection did not lower the pitch command")
    after = [s for s in rows if s["time"] >= active[0]["time"]]
    return dict(trigger=active[0]["kias"], minimum=min(r["kias"] for r in after),
                pitch=shots["response"]["before"]["fd_pitch"], duration=active[-1]["time"]-active[0]["time"],
                loss_ft=after[0]["pa_ft"]-min(s["pa_ft"] for s in after),
                peak_rpm=max(s["rpm"] for s in after), climb=after[-1]["fpm"],
                ga_speed=shots["climbing"]["before"]["kias"], ga_fpm=shots["climbing"]["before"]["fpm"],
                ga_command=max(r["usp_pitch"] for r in active[3:]),
                before_retract=next(r["kias"] for r in rows if r["phase"] == "before_retract"))


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    api.require_datarefs(set(REFS.values()))
    for cmd in (slow.VS, FLC, toga.TOGA, toga.OFF, toga.POP, *toga.NUDGE.values()):
        require(cmd in api.commands, "Missing "+cmd)
    log["refs"] = REFS
    before = log["initial"] = a.sample(api, log, "start")
    a.guard(before, args.version)
    ga.guard(before, True)
    a.check_capture(api, args, before)
    power.verify_faults(before, None)
    toga.setup(before, False)
    require(abs(before["handle"]) < .01 and .55 < before["throttle"] < .95, "Unexpected entry controls")
    aircraft = Limited(api, args, log)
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
            # Some host versions suspend the aircraft loop while paused.
            if api.get_scalar(REFS["usp"]):
                require(not any(api.get_scalar(REFS[k]) for k in ("override_fd", "override_esp",
                                                                  "override_autopilot", "replay")),
                        "External control at cleanup")
                try:
                    t.pause(api, False, 10)
                    until = time.monotonic()+.35
                    while time.monotonic() < until and api.get_scalar(REFS["usp"]):
                        time.sleep(.01)
                finally:
                    t.pause(api, True, 10)
            require(not any(api.get_scalar(REFS[k]) for k in slow.AXES), "Director locks still held")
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
    log = dict(version=args.version, acf=args.acf, flaps=args.flaps, ramp_s=2, status="incomplete", trace=[], commands=[],
               captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"limited.json").open("x", encoding="utf8") as out:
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
