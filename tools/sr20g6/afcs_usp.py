"""Record an offshore coupled ALT or VS deceleration and power recovery.

Hidden 1.39 systems trial after systems_entry.py, with sound and joysticks
disabled. No axis, servo, trim, failure, stall threshold, override, mode
or director dataref writes. Compare power restoration with pilot AP DISC,
a native mode button and an AP SERVOS breaker cycle. Reload after each test.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_goaround as ga
import afcs_minimum as minimum
import afcs_power as power
import afcs_stall as stall
import backup_card as b
from backup_card import require
import capture
from lifecycle import verify_aircraft
from sensor_labels import frame_at
import trial as t

HDG = "heading_dial_deg_mag_pilot"
VS = b.key(1, "vs")
ALT = b.key(1, "alt")
REFS = {
    **minimum.REFS,
    **{k: power.REFS[k] for k in ("cb_ap_servos_open", "failure_ap_servos",
                                 "cb_pitch_trim_open", "cb_pitch_trim_amps", "failure_pitch_trim")},
    **{k: ga.REFS[k] for k in ("vvi_dial_fpm", "vvi_status", "altitude_hold_ft", "altitude_dial_ft",
                                "override_fd_pitch", "override_fd_roll", "flight_director_roll_deg",
                                "heading_dial_deg_mag_pilot", "roll_servo")},
    "override_esp": "sim/operation/override/override_esp",
    "pilot": "sim/joystick/yoke_pitch_ratio",
    "speed_ref": t.AP+"airspeed_dial_kts",
    "pitch_ref": t.AP+"sync_hold_pitch_deg",
    # Compare the requested pitch with the simulator's separate control
    # channels. All of these are observations, including the trim switch.
    "ess_volts": t.MOD+"ess_volts",
    "electric_trim": t.AP+"electric_trim_on",
    "elevator_fault": "sim/operation/failures/rel_servo_elev",
    "trim_override": "sim/operation/override/override_pitch_trim",
    "trim_required": t.AP+"pitch_mistrim",
    "trim_fault": t.AP+"autopilot_trim_fail",
    "stability_pitch": "sim/joystick/artstab_pitch_ratio",
    "combined_pitch": "sim/cockpit2/controls/total_pitch_ratio",
    "elevator": "sim/flightmodel/controls/hstab1_elv1def",
    "trim_actual": "sim/flightmodel/controls/elv_trim",
}
# Only the standalone deceleration observer needs the full native bus
# arrays. Keep these out of the shared Level and approach contracts.
MONITOR = {
    "native_bus_volts": "sim/cockpit2/electrical/bus_volts",
    "native_bus_load": "sim/cockpit2/electrical/bus_load_amps",
    "frame_s": "sim/operation/misc/frame_rate_period",
    "trim_speed": "sim/aircraft/controls/acf_elev_trim_speedrat",
    "trim_time_s": "sim/aircraft/controls/acf_elev_trim_time",
    "trim_runaway": "sim/operation/failures/rel_elv_trim_run",
    "running_s": "sim/time/total_running_time_sec",
    "sim_rate": "sim/time/sim_speed_actual",
    "trim_ann_up": "sim/cockpit2/annunciators/autopilot_trim_up",
    "trim_ann_down": "sim/cockpit2/annunciators/autopilot_trim_down",
    "trim_ann_fail": "sim/cockpit2/annunciators/autopilot_trim_fail",
    "trim_ann_off": "sim/cockpit2/annunciators/electric_trim_off",
    "trim_external": "sim/joystick/eq_pfc_elec_trim",
    "trim_surface": "sim/flightmodel2/controls/elevator_trim",
}
DIALS = ("vvi_dial_fpm", "altitude_dial_ft", "speed_ref", "pitch_ref", HDG)
GUARDS = (*stall.CLEAN, "override_esp", "override_fd_pitch", "override_fd_roll")
PROTECTION = {k: t.MOD+"afcs_"+k for k in (
    "usp", "usp_kias", "usp_pitch", "usp_events", "usp_conflicts", "usp_repeats")}
AXES = ("usp", "override_fd_pitch", "override_fd_roll")


def owned(state, mode):
    return tuple(state[k] for k in AXES) in (
        (0, 0, 0), (1, 1, 1) if mode == "alt" else (2, 1, 0),
        (3 if mode == "alt" else 4, 1, 0))



def recovery_power(seconds, duration):
    # The existing step remains a separate stress case. Use simulated
    # seconds so that a paused instrument capture never advances the lever.
    return .96 * (min(1., max(0., seconds/duration)) if duration else 1.)


def confirm_wait(mode, rate, follow, delay, observed):
    """The early VS pilot is its own diagnostic. Keep seven seconds by default."""
    require(delay == 7 or (delay == 4 and mode == "vs" and rate in (-100, -200, -300)
                           and follow), "Unexpected low-speed test variant")
    require(abs(observed-delay) < .35, "Unexpected power timing")


def altitude_floor(log, sample):
    """Only the added observation after a steady recovery follows a selected descent."""
    floor = 5370.
    rate = log.get("rate", 0)
    if not (log.get("follow") and log.get("mode") == "vs" and rate in (-100, -200, -300)
            and "first_settled" in log and log["first_settled"] >= log["power_time"]+2.
            and sample["vertical_mode"] == 4 and not sample["usp"]
            and abs(sample["vvi_dial_fpm"]-rate) < .1):
        return floor
    extra = max(0., sample["time"]-log["first_settled"])
    return floor-max(0., min(120., extra*(-rate)/60.))


class Deceleration(minimum.SpeedRun):
    def read(self, name, paused=False):
        s = a.sample(self.api, self.log, name)
        # Individual API reads can straddle the single frame at entry
        # or handback. Preserve that row and demand consistent new reads.
        if not owned(s, self.args.mode) and not paused:
            self.log.setdefault("split", []).append(self.log["trace"].pop())
            s = a.sample(self.api, self.log, name)
        clock = time.monotonic()
        if not hasattr(self, "clock_start"):
            self.clock_start = clock
        s["wall_elapsed_s"] = clock-self.clock_start
        require(owned(s, self.args.mode) and not s["usp_conflicts"], name+" unowned director")
        tripped = self.args.exit == "servos" and name.startswith("released_")
        clean = set(stall.CLEAN) - {"breakers_open", "afcs_faults"}
        require(s["cb_ap_servos_open"] == s["breakers_open"] == int(tripped)
                and s["afcs_faults"] == 8*int(tripped) and s["failure_ap_servos"] == 6*int(tripped),
                "Unexpected breaker, servo power or equipment fault")
        require(all(s[k] == 1 for k in ("enabled", "aircraft_match", "avionics", "running",
                                        "autopilot_has_power"))
                and not any(s[k] for k in (*clean, "override_esp")) and s["paused"] == paused
                and (paused or s["active"]) and s["version"] == 139 and s["feed"] > .01
                and s["view"] == self.initial["view"] and not any(s["backup"])
                and abs(s["mixture"]-self.initial["mixture"]) < .02 and abs(s["flaps"]) < .015
                and abs(s["pilot"]) < .01, name+" aircraft or flight controls changed")
        bank_limit = 28 if getattr(self.args, "turn", None) else 15
        require(abs(s["bank"]) < bank_limit and -14 < s["pitch"] < 17 and abs(s["Q"]) < 18
                and 64 < s["kias"] < 145 and -7 < s["alpha"] < 14.5 and .58 < s["g"] < 1.47
                and altitude_floor(self.log, s) < s["pa_ft"] < 6330 and abs(s["fpm"]) < 2290, name+" deceleration guard")
        return s

    def interrupt(self):
        s = self.read("before_action")
        require(s["servos"] and s["usp"] and not s["ap_disc_cause"], "No intervention to interrupt")
        if self.args.exit == "servos":
            with power.interrupt(self.api, self.log, "ap_servos"):
                self.snap("released")
                t.pause(self.api, False, 10)
            if self.api.get_scalar(REFS["ap_disc_cause"]):
                a.key(self.api, self.log, a.YOKE_DISCONNECT, duration=.28, wait=.32)
                until = time.monotonic()+.40
                while self.api.get_scalar(REFS["disc_held"]) and time.monotonic() < until:
                    time.sleep(.01)
                require(not self.api.get_scalar(REFS["disc_held"]), "Stuck AP DISC")
        else:
            command = (a.YOKE_DISCONNECT if self.args.exit == "disconnect"
                       else VS if self.args.mode == "alt" else ALT)
            a.key(self.api, self.log, command, duration=.16, wait=.26)
            self.snap("released")
            t.pause(self.api, False, 10)
        settled = self.read("settling")
        self.until("resume", lambda r: r["time"]-settled["time"] >= .6, 2.)
        self.snap("returned")

    def fly(self):
        t.pause(self.api, False, 10)
        s = self.read("entry")
        if self.args.mode == "vs":
            delay = getattr(self.args, "settle", 0)
            if delay:
                first = s["time"]
                s = self.until("entry", lambda row: row["time"]-first >= delay, delay+3)
                require(s["servos"] and s["vertical_mode"] == 6 and s["heading_mode"] == 1
                        and not (s["warning"] or s["usp"]) and abs(s["fpm"]) < 55
                        and abs(s["pa_ft"]-self.log["entry_ft"]) < 30, "Unstable HDG/ALT before VS selection")
            a.key(self.api, self.log, VS, wait=.4)
            s = self.read("vs")
            require(s["vvi_status"] == 2 and s["vertical_mode"] == 4 and abs(s["vvi_dial_fpm"]) <= 100,
                    "VS entry failed")
            rate = getattr(self.args, "rate", 0)
            if rate:
                self.api.set_dataref(REFS["altitude_dial_ft"], 7000. if rate > 0 else 5000.)
                for _ in range(8):
                    s = self.read("rate")
                    delta = rate-s["vvi_dial_fpm"]
                    require(s["vertical_mode"] == 4 and s["servos"] and not s["usp"],
                            "Lost VS selection")
                    if abs(delta) < .1:
                        break
                    a.key(self.api, self.log, ga.toga.NUDGE["up" if delta > 0 else "down"],
                          duration=.12, wait=.15)
                else:
                    raise RuntimeError("Unable to set VS reference")
            delay = getattr(self.args, "establish", 0)
            if delay:
                first = s["time"]
                s = self.until("established", lambda row: row["time"]-first >= delay, delay+3)
                require(s["vertical_mode"] == 4 and s["vvi_status"] == 2
                        and abs(s["vvi_dial_fpm"]-rate) < .1 and not s["usp"]
                        and abs(s["fpm"]-rate) < 110, "Unstable VS before power reduction")
        require(not s["warning"] and s["servos"] and not s["ap_disc_cause"], "Unexpected entry")
        self.set_power(0.)
        deadline = time.monotonic()+128
        start = s["time"]
        ramp = getattr(self.args, "ramp", 0)
        follow = getattr(self.args, "follow", False)
        handback = None
        event = restored = last = settled = None
        while time.monotonic() < deadline:
            time.sleep(.022)
            s = self.read("idle" if event is None else "low" if restored is None else "recovery")
            now = s["time"]
            if not last or now-last > (2 if event is None else .65):
                print(*(f"{k}={s[k]:.2f}" for k in ("time", "kias", "warning", "pitch", "fd_pitch",
                                                       "fpm", "alpha", "servos", "vertical_mode", "usp", "usp_kias")), flush=True)
                last = now
            turn = getattr(self.args, "turn", None)
            if turn and "bug" not in self.log and s["kias"] <= 85:
                hdg = self.initial[HDG]
                require(s["heading_mode"] == 1 and abs(s[HDG]-hdg) < .1 and abs(s["bank"]) < 3
                        and event is None and not s["usp"], "Initial turn")
                sign = 1 if turn == "right" else -1
                step = b.key(1, "hdg_up" if sign == 1 else "hdg_down")
                require(step in self.api.commands, "Missing heading knob")
                a.key(self.api, self.log, step, duration=.12, wait=.28)
                dial = self.log["bug"] = self.api.get_scalar(REFS[HDG])
                require(.75 <= sign*((dial-hdg+180.) % 360.-180.) <= 2.1, "Heading direction")
                target = (hdg+135*sign) % 360
                self.api.set_dataref(REFS[HDG], target)
                self.log["bug"] = target
            require(now-start <= 93, "Time guard")
            if not s["servos"] or s["flight_director_mode"] != 2:
                self.log["limited"] = "native release"
                self.snap("release")
                return
            if event is None and (s["usp"] or s["warning"] or (self.args.mode == "vs" and s["minspd"])):
                event = now
                self.log["event"] = s
                self.snap("onset")
                t.pause(self.api, False, 10)
            elif event is not None and self.args.exit != "power" and now-event >= 1.5:
                self.interrupt()
                return
            elif event is not None and restored is None and (
                    now-event >= getattr(self.args, "wait_s", 7) or s["kias"] < 67 or s["alpha"] > 12 or s["fpm"] < -1750):
                self.snap("response")
                if not ramp:
                    self.set_power(.96)
                self.log["power_time"] = restored = now
                t.pause(self.api, False, 10)
            elif restored is not None:
                if ramp and self.throttle < .96:
                    self.set_power(recovery_power(now-restored, ramp))
                if s["usp"] in (3, 4) and "capture" not in self.log["captures"]:
                    self.snap("capture")
                    t.pause(self.api, False, 10)
                steady = (not s["usp"] and s["kias"] > 85 and not s["warning"]
                          and (abs(s["pa_ft"]-s["altitude_hold_ft"]) < 45 and abs(s["fpm"]) < 195
                               if self.args.mode == "alt" else abs(s["fpm"]-s["vvi_dial_fpm"]) < 210))
                settled = (settled or now) if steady else None
                if not s["usp"] and handback is None:
                    handback = now
                if settled and now-settled >= 2.:
                    self.log.setdefault("first_settled", now)
                enough = not follow or (handback is not None and now-handback >= 8. and now-restored >= 20.)
                if now-restored > 38 or (enough and settled and now-settled >= 2.) or s["kias"] > 136.:
                    if follow:
                        self.log["steady_s"] = now-settled if settled else 0.
                    self.snap("recovered")
                    return
        raise TimeoutError("No deceleration or recovery")


def elevator_pixels(frame):
    """Read the 67 by 20 texel status cell above MINSPD on the pilot popup."""
    require(frame.size == (1296, 759), "Unexpected pilot popup")
    crop = frame.convert("RGB").crop((318, 118, 378, 133))

    def ink(x, y, w, h):
        return sum(n for n, pixel in crop.crop((x, y, x+w, y+h)).getcolors(4096) if max(pixel) < 140)

    # Exclude the shaft when comparing the two ends of the arrowhead.
    wings = [sum(ink(x, y, 4, 6) for x in (6, 13)) for y in (1, 8)]
    return dict(yellow=sum(n for n, (r, g, b) in crop.getcolors(1024)
                           if r > 155 and g > 132 and b < 93),
                letters=[ink(x, 0, 9, 15) for x in (22, 32, 42)],
                shaft=ink(10, 3, 3, 9), above=wings[0], below=wings[1])


def check_mistrim(log, folder, required=False):
    """Compare both sides of each paused capture, never a transient live row."""
    result = {}
    observed = 0
    for name, capture in log["captures"].items():
        before, after = capture["before"], capture["after"]
        direction = before["mistrim"]
        require(direction in (-1, 0, 1) and all(
            s["paused"] and s["mistrim"] == s["trim_required"] == direction and s["servos"]
            and s["flight_director_mode"] == 2 and not s["afcs_faults"] for s in (before, after)),
            name+" inconsistent mistrim readback")
        marks = elevator_pixels(frame_at(folder, log, name))
        result[name] = dict(direction=direction, **marks)
        if direction:
            observed += 1
            require(marks["yellow"] > 400 and min(marks["letters"]) > 6 and marks["shaft"] > 6
                    and (marks["above"]-marks["below"])*direction >= 3,
                    f"{name} ELE direction {direction} {marks}")
        else:
            require(marks["yellow"] < 30, f"{name} unexpected ELE {marks}")
    require(not required or observed, "No sustained native elevator request at capture")
    return result


def protection_pixels(frame):
    def patch(xy):
        white = green = 0
        for n, (r, g, blue) in frame.crop(xy).convert("RGB").getcolors(2048):
            white += n * (min(r, g, blue) >= 170)
            green += n * (g > 130 and g > 1.6*max(r, blue))
        return white, green
    # Two consecutive red rows occupy the column directly above CAS.
    rows = []
    for y in range(350, 457):
        field = frame.crop((960, y, 1100, y+1)).convert("RGB")
        n = sum(k for k, (r, g, b) in field.getcolors(256) if r >= 140 and max(g, b) < 94)
        if 6 <= n <= 99:
            if not rows or y-rows[-1][-1][0] > 2:
                rows.append([])
            rows[-1].append((y, n))
    return dict(lateral=patch((469, 93, 515, 111)), vertical=patch((616, 93, 661, 111)),
                setting=patch((665, 93, 748, 111)),
                red=[(line[0][0], line[-1][0], sum(n for _, n in line)) for line in rows])


def check_frame(folder, log, name, active, critical):
    p = protection_pixels(frame_at(folder, log, name))
    rows = [(a, b) for a, b, n in p["red"] if b-a >= 7 and n > 325]
    badge = any(11 <= b-a <= 17 for (a, _), (b, _) in zip(rows, rows[1:]))
    require(badge == active, name+" red annunciation "+str(p))
    for key in ("lateral", "vertical", "setting"):
        white, green = p[key]
        if active and (key != "lateral" or critical):
            require(white >= 84 and green < 16, name+" armed "+key)
        elif name != "released" and name != "returned":
            require(green >= 120 and white < 16, name+" active "+key)


def emergency(log, folder):
    mode, action = log["mode"], log["exit"]
    critical = mode == "alt"
    require(set(log["captures"]) == {"onset", "released", "returned"}, "Incomplete escape")
    for key, item in log["captures"].items():
        start = key == "onset"
        check_frame(folder, log, key, start, critical)
        for s in (item["before"], item["after"]):
            require(s["paused"] and s["usp_events"] == 1 and s["usp"] == (int(not critical)+1 if start else 0)
                    and owned(s, mode) and not s["usp_conflicts"], key+" lingering or unexpected intervention")
            tripped = key == "released" and action == "servos"
            connected = start or action == "mode"
            vertical = 6 if critical == (start or action != "mode") else 4
            require(s["servos"] == connected and s["flight_director_mode"] == (2 if connected else 1)
                    and s["heading_mode"] == 1 and s["vertical_mode"] == vertical, key+" handback")
            require(s["cb_ap_servos_open"] == s["breakers_open"] == int(tripped)
                    and s["afcs_faults"] == (8 if tripped else 0)
                    and s["ap_disc_cause"] == (4 if tripped else 0), key+" unexpected warning")
            require(s["afcs_releases"]-log["initial"]["afcs_releases"] == int(action == "servos" and not start),
                    key+" unnecessary automatic release")
    require(not any(log["after"][k] for k in (*AXES, "flight_director_mode", "servos", "breakers_open",
                                              "ap_disc_cause", "failure_ap_servos")), "Cleanup")
    return dict(interrupt=action, initial_mode=mode)


def check_follow(log, upward, end):
    back = next((i for i, s in enumerate(upward) if not s["usp"]), None)
    require(back is not None and end - upward[back]["time"] >= 8. and end-log["power_time"] >= 20.
            and all(not s["usp"] for s in upward[back:]), "Insufficient follow-up after power and handback")
    require(log["power_time"] <= log.get("first_settled", -1.) <= end
            and log.get("steady_s", 0.) >= 2., "No steady recovery")


def assess(log, folder):
    import air_sensors as air
    if log.get("exit", "power") != "power":
        return emergency(log, folder)
    mode = log["mode"]
    if log.get("entry_ft", 6000) != 6000:
        require(log["entry_ft"] == 6200 and log["follow"] and mode == "vs" and log["rate"] == -300
                and abs(log["initial"]["pa_ft"]-6200.) < 80, "Unexpected higher start")
    want, vertical = (1, 6) if mode == "alt" else (2, 4)
    rows = [s for s in log["trace"] if s["phase"] != "restored"]
    require(set(log["captures"]) == {"onset", "response", "capture", "recovered"}, "Incomplete flight")
    require(all(s["servos"] and s["flight_director_mode"] == 2 and not s["ap_disc_cause"]
                and s["vertical_mode"] == (6 if s["phase"] in ("entry", "frozen") else vertical)
                and s["heading_mode"] == 1 and not s["usp_conflicts"]
                and not s["airspeed_submitted"] and owned(s, mode)
                and not any(s[k] for k in (*stall.CLEAN, "override_esp")) for s in rows),
            "Lost pilot channel, AP, selected mode or detector")
    require(not any(log["after"][k] for k in (*AXES, "flight_director_mode", "servos"))
            and len(log.get("split", [])) <= 3, "Cleanup or unstable channel ownership")
    active = [s for s in rows if s["usp"] == want]
    require(len(active) >= 15 and rows[-1]["usp_events"] == 1 and not rows[-1]["usp"],
            "Missing intervention or handback")
    first, last = active[0], active[-1]
    capture = [s for s in rows if s["usp"] == want+2]
    require(capture and last["time"] <= capture[0]["time"] <= last["time"]+.4, "Missing mode capture")
    require(abs(first["time"]-log["event"]["time"]) < .45, "Unexpected trigger")
    confirm_wait(mode, log.get("rate", 0), log.get("follow"), log.get("wait_s", 7),
                 log["power_time"]-log["event"]["time"])
    if want == 1:
        require(any(s["warning"] and abs(s["time"]-first["time"]) < .4 for s in rows)
                and all(abs(s["flight_director_roll_deg"]) < .5 for s in active[2:])
                and not any(s["warning"] for s in rows if s["time"] > first["time"]+.8)
                and rows[-1]["usp_repeats"] == 1, "Stall trigger, roll or repeated warning")
        require(capture[0]["kias"] > last["usp_kias"] and not capture[0]["warning"],
                "Critical return before target speed")
    else:
        require(79.25 <= first["kias"] <= 80.25 and not rows[-1]["usp_repeats"]
                and all(abs(s["usp_kias"]-80.) < .01 for s in active[1:-1]), "VS reference")
    for name, item in log["captures"].items():
        frame = frame_at(folder, log, name)
        check_frame(folder, log, name, name in ("onset", "response"), want == 1)
        ap = air.ap_pixels(frame)
        require(ap["ap"] and not ap["fd"], name+" AP cell")
        for s in (item["before"], item["after"]):
            expected = {"recovered": 0, "capture": want+2}.get(name, want)
            require(s["paused"] and s["usp"] == expected and
                    (not expected or abs(s["fd_pitch"]-s["usp_pitch"]) < .25), name+" wrong director")
    slow, end = (log["captures"][k]["before"] for k in ("response", "recovered"))
    require(not slow["warning"] and abs(slow["kias"]-slow["usp_kias"]) < 2.
            and slow["fpm"] < -250 and slow["pitch"] < first["pitch"]-.5, "No speed capture at idle")
    require(not end["warning"] and end["kias"] > 85
            and (abs(end["fpm"]) < 200 and abs(end["pa_ft"]-end["altitude_hold_ft"]) <= 45
                 if want == 1 else abs(end["fpm"]-end["vvi_dial_fpm"]) <= 220),
            "Reference not regained")
    upward = [s for s in rows if s["time"] >= log["power_time"]]
    if log.get("follow"):
        check_follow(log, upward, end["time"])
    ramp = log.get("ramp", 0)
    if ramp:
        actual = [s for s in upward if s["phase"] == "recovery"]
        moving = [s["throttle"] for s in actual if .01 <= s["throttle"] <= .95]
        require(len(moving) >= 8 and abs(actual[-1]["throttle"]-.96) < .01
                and all(a["throttle"] <= b["throttle"]+.001 for a, b in zip(actual, actual[1:]))
                and all(abs(b["throttle"]-recovery_power(a["time"]-log["power_time"], ramp)) < .01
                        for a, b in zip(actual, actual[1:])), "Power advance did not follow the test lever")
    # These transient bounds are simulator comparison criteria.
    if want == 1:
        overshoot = max(s["pa_ft"]-s["altitude_hold_ft"] for s in upward)
        require(overshoot <= 55 and max(s["pitch"] for s in upward) < 13., "ALT recovery overshoot")
    else:
        overshoot = max(s["fpm"]-s["vvi_dial_fpm"] for s in upward)
        require(overshoot < 350., f"VS recovery overshoot {overshoot:.0f} ft/min")
    rate = log.get("rate", 0)
    if rate:
        require(all(abs(s["vvi_dial_fpm"]-rate) < .1 for s in rows[rows.index(first):]),
                "Selected VS changed")
    if log.get("turn"):
        sign = 1 if log["turn"] == "right" else -1
        require(sign*first["bank"] >= 9 and "bug" in log
                and all(abs(s[HDG]-log["bug"]) < .1 for s in rows[rows.index(first):]),
                "No established turn or heading reference changed")
        if want == 1:
            require(abs(slow["bank"]) < 4 and any(sign*s["flight_director_roll_deg"] > 5
                    for s in upward if s["usp"] == 3), "Missing wings-level or heading recovery")
        else:
            require(sign*slow["bank"] > 6 and sign*slow["flight_director_roll_deg"] > 6,
                    "Lateral mode did not continue the turn")
    return dict(overshoot=overshoot, trigger=first["kias"], minimum=min(s["kias"] for s in rows), at_idle=slow["kias"],
                target=slow["usp_kias"], duration=last["time"]-first["time"], end=end["kias"],
                loss_ft=first["pa_ft"]-min(s["pa_ft"] for s in rows if s["time"] >= first["time"]),
                max_below_alt_ft=(max(s["altitude_hold_ft"]-s["pa_ft"] for s in rows)
                                  if mode == "alt" else None))


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    require(all(cmd in api.commands for cmd in (VS, ALT, a.YOKE_DISCONNECT, t.MOD+"cb_ap_servos", *ga.toga.NUDGE.values())),
            "Missing pilot or interruption commands")
    api.require_datarefs(set(ga.REFS.values()) | set(REFS.values()) | set(PROTECTION.values()))
    log["refs"] = ga.REFS
    s = log["initial"] = a.sample(api, log, "start")
    ga.guard(s, True)
    a.guard(s, args.version)
    a.check_capture(api, args, s)
    power.verify_faults(s, None)
    require(a.heading_alt(s) and abs(s["pa_ft"]-log["entry_ft"]) < 80 and abs(s["bank"]) < 3
            and abs(s["fpm"]) < 160 and .55 < s["throttle"] < .95
            and not any(s[k] for k in power.PRISTINE) and VS in api.commands, "Requires fresh HDG/ALT")
    log["trace"].clear()
    api.require_datarefs(MONITOR.values())
    log["refs"] = {**REFS, **PROTECTION, **MONITOR}
    if args.mistrim or t.MOD+"afcs_mistrim" in api.datarefs:
        api.require_datarefs([t.MOD+"afcs_mistrim"])
        log["refs"]["mistrim"] = t.MOD+"afcs_mistrim"
    c = Deceleration(api, args, log)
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
            c.set_power(s["throttle"])
            if api.get_scalar(REFS["flight_director_mode"]) or api.get_scalar(REFS["servos"]):
                a.key(api, log, ga.toga.OFF, wait=.3)
            require(not api.get_scalar(REFS["flight_director_mode"]) and not api.get_scalar(REFS["servos"]),
                    "Director not isolated")
            def released():
                return all(api.get_scalar(log["refs"][k]) == 0 for k in AXES)

            if not released() and api.get_scalar(PROTECTION["usp"]):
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
            for k in DIALS:
                value = api.get_scalar(REFS[k])
                if abs(value-before[k]) > .01:
                    if k == HDG:
                        require("bug" in log and abs(value-log["bug"]) < .1, "Heading changed externally")
                    api.set_dataref(REFS[k], before[k])
        finally:
            capture.command(api, b.d.PFD)
        after = log["after"] = a.sample(api, log, "restored")
        require(after["paused"] and abs(after["throttle"]-before["throttle"]) < .01
                and all(abs(after[k]-before[k]) <= .01 for k in DIALS), "Power and dial readback")
    for name in log["captures"]:
        frame_at(args.out, log, name)
    if args.mistrim:
        log["mistrim"] = check_mistrim(log, args.out, required=args.mistrim == "require")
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
    p.add_argument("--exit", choices=("power", "disconnect", "servos", "mode"), default="power")
    p.add_argument("--mistrim", choices=("read", "require"),
                   help="Check the PFD against the native elevator request at each capture")
    p.add_argument("--turn", choices=("left", "right"))
    p.add_argument("--follow", action="store_true",
                   help="Observe at least 20 s from recovery power and 8 s from director handback")
    p.add_argument("--headroom", action="store_true", help="Require a fresh 6,200 ft descent setup")
    p.add_argument("--wait-s", type=int, choices=(4, 7), default=7,
                   help="Seconds at idle after the trigger. Four is a separate VS descent diagnostic")
    p.add_argument("--ramp", type=int, choices=(0, 2, 4), default=0,
                   help="Move the test lever over this many simulator seconds on recovery")
    p.add_argument("--settle", type=int, choices=(0, 15, 30), default=0,
                   help="Additional time in HDG/ALT before selecting VS")
    p.add_argument("--establish", type=int, choices=(0, 10), default=0,
                   help="Time in the selected VS before the power reduction")
    p.add_argument("--rate", type=int, choices=(-300, -200, -100, 0, 200, 400), default=0)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--mode", choices=("alt", "vs"), required=True)
    args = p.parse_args()
    if not t.field_trial(args.acf, 139, probe=True) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    if args.headroom and not (args.follow and args.mode == "vs" and args.rate == -300):
        p.error("Use the higher start only for the extended -300 ft/min descent")
    if args.wait_s != 7 and (args.mode != "vs" or args.rate >= 0 or not args.follow):
        p.error("Earlier power requires VS descent and extended observation")
    if (args.ramp or args.follow) and args.exit != "power":
        p.error("A power advance requires a power recovery")
    if (args.settle or args.establish) and (args.mode != "vs" or args.exit != "power"):
        p.error("Additional settling time is for a VS power recovery")
    if args.mistrim and (args.exit != "power" or args.acf.split("/")[-2] < "r139y"):
        p.error("ELE observation needs a coupled power recovery on 1.39Y or later")
    if args.rate and args.mode != "vs" or (args.rate or args.turn) and args.exit != "power":
        p.error("Rate requires VS. Turn and rate checks require power recovery.")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, mode=args.mode, exit=args.exit, status="incomplete", trace=[], commands=[],
               captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    log.update(rate=args.rate, turn=args.turn, settle=args.settle, establish=args.establish, ramp=args.ramp,
               follow=args.follow, wait_s=args.wait_s, entry_ft=6200 if args.headroom else 6000)
    with (args.out/"usp.json").open("x", encoding="utf8") as out:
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
