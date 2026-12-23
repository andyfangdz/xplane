"""Measure servo and physical elevator response immediately after a disconnect.

One simulated interruption in a clean offshore VS deceleration. Use only
in a hidden flight test with joysticks disabled. The optional --isolate
comparison freezes the simulator's own ESP update for the remainder of the
observation after confirmed panel disengagement. It restores that setting
before director cleanup. Never write flight controls or engage a servo.
Reload before the next case.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_goaround as ga
import afcs_power as power
import afcs_usp as slow
import backup_card as b
from backup_card import require
import capture
from lifecycle import verify_aircraft
import trial as t

TRIP = t.MOD+"cb_ap_servos"
REFS = {
    **slow.REFS, **slow.PROTECTION,
    "physical": "sim/flightmodel2/controls/pitch_ratio",
    "stabilizer": "sim/joystick/artstab_pitch_ratio",
    "elevator": "sim/flightmodel/controls/hstab1_elv1def",
    "trim_deflection": "sim/flightmodel2/controls/elevator_trim",
    "real_ap": t.AP+"autopilot_on",
    "current": power.REFS["cb_ap_servos_amps"],
    "roll_switch": "sim/joystick/yoke_roll_ratio",
    "yaw_switch": "sim/joystick/yoke_heading_ratio",
}
KEYS = {"servos": TRIP, "grip": a.YOKE_DISCONNECT, "panel": power.PANEL}


class Probe(slow.Deceleration):
    isolated = False

    def isolate(self, active):
        # Simulator diagnostic only. Never select the ESP override with
        # the AP engaged, a grip input, a borrowed director channel or a replay.
        verify_aircraft(self.api, self.args.acf)
        ref = REFS["override_esp"]
        if active:
            s = self.sample("before_isolation")
            require(not any(s[k] for k in (*slow.AXES, "servos", "disc_held", "warning"))
                    and s["flight_director_mode"] == 1, "ESP comparison requires FD alone")
        current = self.api.get_scalar(ref)
        if not active and not current:
            self.isolated = False
            return
        require(current == self.isolated, "ESP selection changed")
        self.isolated = True
        self.api.set_dataref(ref, int(active))
        require(self.api.get_scalar(ref) == int(active), "No ESP readback")
        self.isolated = active

    def sample(self, name):
        s = a.sample(self.api, self.log, name)
        guard = set(slow.stall.CLEAN)-{"disc_held", "afcs_faults", "breakers_open"}
        require(all(s[k] == 1 for k in ("enabled", "aircraft_match", "avionics", "running",
                                       "autopilot_has_power", "active"))
                and not any(s[k] for k in (*guard, "paused", "usp_conflicts"))
                and s["override_esp"] == self.isolated
                and s["version"] == 139 and s["feed"] > .01 and s["view"] == self.initial["view"]
                and not any(s["backup"]) and abs(s["mixture"]-self.initial["mixture"]) < .02
                and abs(s["flaps"]) < .015 and s["breakers_open"] <= int(self.args.action == "servos")
                and max(abs(s[k]) for k in ("pilot", "roll_switch", "yaw_switch")) < .01,
                "External change or loss of coverage")
        require(abs(s["bank"]) < 15 and -14 < s["pitch"] < 17 and abs(s["Q"]) < 18
                and 64 < s["kias"] < 145 and -7 < s["alpha"] < 14.5 and .58 < s["g"] < 1.47
                and 5370 < s["pa_ft"] < 6330 and abs(s["fpm"]) < 2290, "Coast flight guard")
        return s

    def fly(self):
        if not self.args.normal:
            super().fly()
            return
        # Same airplane and pilot command, well above MINSPD.
        t.pause(self.api, False, 10)
        self.read("entry")
        self.api.set_dataref(REFS["altitude_dial_ft"], 5000.)
        a.key(self.api, self.log, slow.VS, duration=.14, wait=.20)
        s = self.read("select")
        require(s["servos"] and s["vertical_mode"] == 4 and abs(s["vvi_dial_fpm"]) <= 100,
                "Normal-speed VS entry")
        for _ in range(8):
            a.key(self.api, self.log, ga.toga.NUDGE["down"], duration=.105, wait=.22)
            s = self.read("select")
            require(s["servos"] and s["vertical_mode"] == 4 and not s["usp"]
                    and abs(s["altitude_dial_ft"]-5000.) < 1., "Normal-speed VS reference")
        require(-950 < s["vvi_dial_fpm"] < -650 and s["kias"] > 110., "No descent selection")
        self.interrupt()

    def interrupt(self):
        before = self.log["selected"] = self.read("selected")
        require(before["servos"] and before["real_ap"] and before["usp"] == (0 if self.args.normal else 2)
                and not before["ap_disc_cause"], "Missing VS intervention")
        action = self.args.action
        last = -10.
        try:
            a.key(self.api, self.log, KEYS[action], duration=.16, wait=.005)
            until = time.monotonic()+7
            while time.monotonic() < until:
                s = self.sample("measure")
                age = s["time"]-before["time"]
                if self.args.isolate and not self.isolated and age >= .58:
                    self.isolate(True)
                    self.log["isolated_at"] = s["time"]
                if age-last > .20:
                    last = age
                    print(f"{age:.2f}", *(f"{k}={s[k]:.3f}" for k in ("real_ap", "usp", "servo_pitch",
                                 "physical", "elevator", "Q", "kias", "current", "warning")), flush=True)
                if (age >= 2.1 or s["g"] < .66 or s["fpm"] < -1910 or s["pitch"] < -10.
                        or s["alpha"] > 12. or s["kias"] < 68 or abs(s["bank"]) > 10):
                    break
            else:
                raise TimeoutError("Coast duration")
        finally:
            if self.isolated:
                self.isolate(False)
            if action == "servos" and self.api.get_scalar(REFS["cb_ap_servos_open"]):
                a.key(self.api, self.log, TRIP, duration=.09, wait=.18)
        if self.api.get_scalar(REFS["ap_disc_cause"]) and not self.api.get_scalar(REFS["servos"]):
            a.key(self.api, self.log, a.YOKE_DISCONNECT, duration=.12, wait=.22)
        if action == "panel":
            # Obtain a same-trim baseline after the pilot explicitly
            # interrupts residual stability pressure on the grip.
            require(not self.api.get_scalar(REFS["servos"]), "AP remained engaged")
            a.key(self.api, self.log, a.YOKE_DISCONNECT, duration=.17, wait=.26)
        after = self.sample("reset")
        require(not any(after[k] for k in (*slow.AXES, "servos", "cb_ap_servos_open",
                                            "breakers_open", "failure_ap_servos", "ap_disc_cause")),
                "Incomplete reset")


def assess(log):
    start = log["selected"]["time"]
    tripped = log["action"] == "servos"
    rows = [s for s in log["trace"] if s["phase"] == "measure" and s["time"]-start > .24]
    require(len(rows) >= 8 and rows[-1]["time"]-start > 1., "Missing samples")
    # X-Plane can report autopilot_on with the director alone. Check
    # the clutch, retained FD mode and actual elevator independently.
    require(all(not any(s[k] for k in (*slow.AXES, "servos"))
                and s["flight_director_mode"] == 1
                and s["cb_ap_servos_open"] == tripped and s["failure_ap_servos"] == int(tripped)*6
                and (not tripped or s["current"] < .01) for s in rows), "Inconsistent release")
    after = log["after"]
    require(not any(after[k] for k in (*slow.AXES, "servos", "real_ap", "flight_director_mode"))
            and not after["override_esp"] and after["paused"], "Director or ESP still selected")
    if log.get("isolate"):
        require(len([r for r in rows if r["override_esp"] == 1]) >= 8
                and len([r for r in rows if not r["override_esp"]]) >= 3,
                "Both sides of the ESP change required")
    # Compare against the same aircraft, with its trim unchanged,
    # after releasing the controller, in the paused restoration frame.
    return dict(native_on=all(s["real_ap"] for s in rows),
                trim_change=max(abs(s["trim_deflection"]-after["trim_deflection"]) for s in rows),
                surface_change=max(abs(s["elevator"]-after["elevator"]) for s in rows),
                input_change=max(abs(s["physical"]-after["physical"]) for s in rows),
                duration=rows[-1]["time"]-start, n=len(rows), peak_servo=max(abs(s["servo_pitch"]) for s in rows),
                peak_pitch_input=max(abs(s["physical"]) for s in rows),
                peak_stability=max(abs(s["stabilizer"]) for s in rows), min_g=min(s["g"] for s in rows),
                switch_active=any(s["warning"] for s in rows),
                last_command=max([s["time"]-start for s in rows if abs(s["servo_pitch"]) > .005] or [0]))


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    require(all(cmd in api.commands for cmd in (slow.VS, *KEYS.values())),
            "Missing pilot or interruption commands")
    api.require_datarefs(set(ga.REFS.values()) | set(REFS.values()))
    log["refs"] = ga.REFS
    s = log["initial"] = a.sample(api, log, "start")
    ga.guard(s, True)
    a.guard(s, args.version)
    a.check_capture(api, args, s)
    power.verify_faults(s, None)
    require(a.heading_alt(s) and abs(s["pa_ft"]-6000) < 80 and abs(s["bank"]) < 3
            and abs(s["fpm"]) < 160 and .55 < s["throttle"] < .95
            and not any(s[k] for k in power.PRISTINE) and slow.VS in api.commands, "Requires fresh HDG/ALT")
    log["trace"].clear()
    log["refs"] = REFS
    c = Probe(api, args, log)
    before = c.read("frozen", True)
    require(not before["usp"] and not before["usp_events"], "Prior protection event")
    capture.command(api, b.d.PFD)
    try:
        c.fly()
    finally:
        try:
            verify_aircraft(api, args.acf)
            t.pause(api, True, 10)
            require(api.get_scalar(t.PAUSED) == 1, "Power restoration requires pause")
            if c.isolated:
                c.isolate(False)
            c.set_power(s["throttle"])
            if api.get_scalar(REFS["flight_director_mode"]) or api.get_scalar(REFS["servos"]):
                a.key(api, log, ga.toga.OFF, wait=.3)
            require(not api.get_scalar(REFS["flight_director_mode"]) and not api.get_scalar(REFS["servos"]),
                    "Director not isolated")
            def released():
                return all(api.get_scalar(log["refs"][k]) == 0 for k in slow.AXES)

            if not released() and api.get_scalar(REFS["usp"]):
                # Some pause paths stop calling the aircraft loop. Both
                # channels are already off. Give the plugin one live tick.
                require(not any(api.get_scalar(REFS[k]) for k in ("override_fd", "override_esp",
                                                                   "override_autopilot", "replay")),
                        "External control at cleanup")
                try:
                    t.pause(api, False, 10)
                    end = time.monotonic()+.35
                    while time.monotonic() < end and not released():
                        time.sleep(.01)
                finally:
                    t.pause(api, True, 10)
            require(released(), "Director locks not released after disconnect")
            for k in slow.DIALS:
                if abs(api.get_scalar(REFS[k])-before[k]) > .01:
                    api.set_dataref(REFS[k], before[k])
        finally:
            capture.command(api, b.d.PFD)
        after = log["after"] = a.sample(api, log, "restored")
        require(after["paused"] and abs(after["throttle"]-before["throttle"]) < .01
                and all(abs(after[k]-before[k]) <= .01 for k in slow.DIALS), "Power and dial readback")
    r = log["result"] = assess(log)
    if args.verify:
        require(r["trim_change"] < .001 and r["surface_change"] < .05 and r["input_change"] < .002
                and r["peak_stability"] < .002 and not r["switch_active"], "Unexpected control input")
    log["status"] = "passed" if args.verify else "observed"
    print(log["result"], flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--action", choices=tuple(KEYS), required=True)
    p.add_argument("--normal", action="store_true", help="Use a descent at cruise speed before MINSPD")
    p.add_argument("--isolate", action="store_true",
                   help="Compare the FD-only elevator before and after freezing native ESP")
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if args.isolate and (args.normal or args.action != "panel" or args.verify):
        p.error("Use --isolate only for an observational low-speed panel release")
    args.mode, args.exit = "vs", "interrupt"
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, action=args.action, status="incomplete", trace=[], commands=[],
               captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    log["normal"] = args.normal
    log["isolate"] = args.isolate
    with (args.out/"coast.json").open("x", encoding="utf8") as out:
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
