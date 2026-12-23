"""Ground tests for the SR20 AFCS on a separate Field trial after idle.py.

Use the hidden harness, with feedback inactive and no axes assigned. No
servo engagement, synthetic control inputs or real aircraft connection.
The switch check sends native simulator commands. Only a disturbed pitch
trim channel can be restored, and only after the simulation is paused.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_pixels as flags
import afcs_power as power
import afcs_trim
import air_sensors
import backup_card as b
from backup_card import require
from sensor_labels import frame_at
import trial as t

LIGHTS = ("ap", "fd", "lvl", "apr", "nav", "hdg", "flc", "vnv", "vs", "alt")
LAMP = {k: "laminar/sr22/annunciators/ap/"+k for k in LIGHTS}
BRIGHTNESS = "sim/cockpit2/electrical/instrument_brightness_ratio_auto"
FIELDS = (
    "side", "disc_held", "sensor_compare", "replay", "external", "view",
    "override_fd", "override_nav", "servos", "flight_director_mode", "active",
    "trim", "throttle", "aircraft_match", "autopilot_has_power", "ap_lamp",
    "breakers_open", "keypads_powered", "ap_disc_cause", "ap_disc_events",
    "cb_ap_servos_amps", "cb_keypads_amps", "cb_pitch_trim_amps",
    *("override_"+k for k in a.OVERRIDES), *power.OPEN, *("failure_"+k for k in power.FAILURE))
GUARDS = ("external", "side", "replay", "override_fd", "override_nav",
          *("override_"+k for k in a.OVERRIDES), "servos", "ap_lamp", "ap_disc_cause")
CLEAN = (*b.FAULTS, "breakers_open", *power.OPEN, *("failure_"+k for k in power.FAILURE),
         "disc_held", "sensor_compare", "eis_fuel_stage", "afcs_faults")
REFS = {k: afcs_trim.REFS[k] for k in FIELDS}
REFS.update({k: t.MOD+k for k in flags.CONTROL})
REFS.update({k: air_sensors.REFS[k] for k in ("spin", "gyro_flag")})
REFS.update(brake="sim/cockpit2/controls/parking_brake_ratio", rocker=t.MOD+"pitch_rocker",
            cylinder="sim/cockpit2/controls/wheel_brake_ratio",
            applied="sim/cockpit2/controls/wheel_brake_ratio_applied",
            valve="sim/cockpit2/controls/park_brake_valve")
REFS.update({"lamp_"+k: r for k, r in LAMP.items()})


def brakes_held(s, label):
    # idle.py restores the original valve while paused. X-Plane can
    # report zero applied pressure until the hydraulics advance again.
    # Require both requests throughout and wait for pressure before
    # allowing any controls. No loading grace once the exercise begins.
    if not (s["brake"] >= .97 and s["cylinder"] >= .97):
        return False
    if s["applied"] >= .97:
        if label == "brake_settle":
            return s["speed"] < .10
        if label in ("start", "initial") and s["paused"]:
            return s["speed"] < .02
        return True
    # Opening the valve briefly unloads the brakes. Allow the same
    # sub-0.10 m/s transient used at engine start, only while waiting.
    # A parked entry and the end of the wait must both be below .02.
    entry = label in ("start", "initial") and s["paused"] and s["speed"] < .02
    filling = label == "brake_settle" and not s["paused"] and s["speed"] < .10
    return ((entry or filling) and s["valve"] == 0 and 0 <= s["applied"] < .97
            and abs(s["throttle"]) <= .001)


class Ground(b.Displays):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        self.refs.update(REFS)
        self.api.require_datarefs([*REFS.values(), BRIGHTNESS])
        for cmd in (t.MOD+"cb_ap_servos", a.YOKE_DISCONNECT, *(
                "sim/flight_controls/pitch_trim_"+k+"_elec" for k in ("up", "down"))):
            require(cmd in api.commands, "Missing command "+cmd)

    def read(self, label):
        s = super().read(label)
        s["brightness"] = self.api.get_raw(BRIGHTNESS)[4]
        require(not any(s[k] for k in GUARDS) and s["view"] == 1026 and s["aircraft_match"]
                and brakes_held(s, label) and abs(s["throttle"]) <= .02
                and (s["paused"] or s["active"]), label+" trial left parked conditions")
        return s

    def normal(self):
        self.wait("brake_settle", lambda s: not s["paused"] and s["applied"] >= .97
                  and s["speed"] < .02, 1.0)
        super().normal()

    def snapshot(self, label, multi=False):
        before = self.shot(label)
        after = self.read(label+"_after")
        item = self.log["captures"][label]
        image = frame_at(self.args.out, self.log, label)
        item.update(before=before, after=after, multi=multi,
                    status_pixels=flags.status_pixels(image, multi))
        return item

    def watch(self, label, duration):
        row = start = self.read(label)
        end = time.monotonic() + 5 + duration*3
        while row["seconds"]-start["seconds"] < duration:
            require(time.monotonic() < end and not row["paused"], label+" time stopped")
            time.sleep(.08)
            row = self.read(label)
        return row

    @contextmanager
    def power_off(self):
        switch = REFS["cb_ap_servos_open"]
        require(not self.api.get_scalar(switch), "AP SERVOS already open")
        try:
            self.command(t.MOD+"cb_ap_servos", .55)
            row = self.read("power_off")
            require(row["cb_ap_servos_open"] == 1 and row["failure_ap_servos"] == 6
                    and row["cb_ap_servos_amps"] < .01, "Unconfirmed power interruption")
            yield
        finally:
            if self.api.get_scalar(switch) == 1:
                self.command(t.MOD+"cb_ap_servos", .25)
            require(not self.api.get_scalar(switch), "Failed to restore AP SERVOS")

    def baseline(self):
        with self.window(b.PILOT):
            self.snapshot("ready")
            with self.power_off():
                self.snapshot("open")
            self.snapshot("reapply")
            self.watch("early", 2.5)
            self.snapshot("midway")
            self.watch("late", 14)
            self.snapshot("complete")
        rows = self.log["observations"]
        print("all 10 lamps lit", sum(lamps_on(s) for s in rows), "of", len(rows), flush=True)
        for name, item in self.log["captures"].items():
            print(name, item["before"]["afcs_faults"], item["status_pixels"], flush=True)

    def priority(self):
        # Isolate component priority from the power-up test. Apply the
        # native servo group fault without interrupting circuit power.
        # Remove in reverse order. The MFD must reveal the next fault.
        def show(name, mask):
            self.wait(name+"_mask", lambda s: s["afcs_faults"] == mask)
            item = self.snapshot(name, multi=True)
            require(item["before"]["afcs_faults"] == item["after"]["afcs_faults"] == mask,
                    name+" fault mask")
            flags.require_status(item["status_pixels"], flags.WORDS.get(1 << (mask.bit_length()-1))
                                 if mask else None, name)
        with self.backup(), self.window(b.MULTI):
            show("normal", 0)
            with self.failure("failure_pitch"):
                show("pitch", 1)
                with self.failure("failure_roll"):
                    show("roll", 3)
                    with self.failure("failure_pitch_trim"):
                        show("trim", 7)
                        with self.failure("failure_ap_servos"):
                            show("system", 15)
                        show("trim_again", 7)
                    show("roll_again", 3)
                show("pitch_again", 1)
            show("clear", 0)

    def interrupt(self):
        # The API activates a timed command. Observe both grip animators
        # during the overlap and the trim value until *both* have ended.
        for direction in ("up", "down"):
            prior = self.read("prior_"+direction)
            require(not prior["disc_held"] and not prior["rocker"] and abs(prior["trim"]) < .5,
                    "Trim or disconnect switch not free")
            a.key(self.api, self.log, a.YOKE_DISCONNECT, duration=2.1, wait=.15)
            check = self.read("disc_"+direction)
            require(check["disc_held"] and check["seconds"]-prior["seconds"] < 1, "AP DISC not held")
            cmd = "sim/flight_controls/pitch_trim_"+direction+"_elec"
            a.key(self.api, self.log, cmd, duration=.54, wait=.06)
            first = len(self.log["observations"])
            self.watch(direction, 2.4)
            rows = self.log["observations"][first:]
            pressed = [s for s in rows if s["rocker"]]
            delta = max(abs(s["trim"]-prior["trim"]) for s in rows)
            print(direction, len(pressed), "rocker samples, pitch trim change", delta, flush=True)
            require(len(pressed) >= 2 and all(s["disc_held"] for s in pressed)
                    and not rows[-1]["disc_held"] and not rows[-1]["rocker"], "No valid overlap")
            require(delta < .00002, "Trim ran with AP DISC held")


def lamps_on(s):
    return s["brightness"] > .05 and all(abs(s["lamp_"+k]-s["brightness"]) < .01 for k in LIGHTS)


def run(api, args, log):
    c = Ground(api, args, log)
    prior = c.read("start")
    require(prior["paused"] and prior["avionics"] and not any(prior[k] for k in CLEAN)
            and prior["backup"] == [0, 0] and not prior["mode"]
            and prior["flight_director_mode"] != 2 and prior["autopilot_has_power"],
            "Start at idle with no fault or engagement")
    try:
        t.pause(api, False, 10)
        c.normal()
        c.wait("aligned", lambda s: min(s["spin"][:2]) >= .97 and not any(s["gyro_flag"][:2])
               and not s["sensor_compare"] and s["brightness"] > .05, 45)
        getattr(c, args.case)()
    finally:
        if args.case == "interrupt":
            # A failed sample must never pause a held switch indefinitely.
            end = time.monotonic()+6
            while (api.get_scalar(REFS["disc_held"]) or api.get_scalar(REFS["rocker"])) and time.monotonic() < end:
                time.sleep(.10)
        t.pause(api, True, 10)
        if args.case == "interrupt":
            afcs_trim.restore(api, "trim", prior["trim"])
        last = c.read("restored")
        for k in (*CLEAN, "avionics", "backup", "mode", "paused", "servos", "ap_disc_events",
                  "afcs_releases", "afcs_release_blocked"):
            require(last[k] == prior[k], "Unrestored "+k)
    log["status"] = "observed" if args.case == "baseline" else "passed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case", choices=("baseline", "priority", "interrupt"), required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.set_defaults(messages=False)
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, case=args.case, status="incomplete", observations=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"ground.json").open("x", encoding="utf8") as out:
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
