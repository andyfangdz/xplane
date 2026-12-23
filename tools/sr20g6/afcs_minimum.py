"""SR20G6 MINSPD indications in a hidden, joystick-disabled Field trial.

Start in a fresh offshore HDG/ALT cruise. Only two simulation inputs are
changed, power and flap selector. Freeze the simulator for each screen
sample, restore both input values and reload before using another card.
The script does not command a servo, pitch, trim, axis or failure.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import afcs_card as a
import afcs_power as power
import afcs_stall as stall
import air_sensors as air
import backup_card as b
from backup_card import require
import capture
from lifecycle import verify_aircraft
from sensor_labels import frame_at
import trial as t

# SR20 supplement 11934-S57 p. 28. Simulated fit without ice protection.
SCHEDULE = {0: (80, 85), 50: (76, 80), 100: (70, 80)}
HANDLE = "sim/cockpit2/controls/flap_handle_request_ratio"
EXTRA = {
    k: t.MOD+"afcs_"+k for k in
    ("minspd", "minspd_kias", "airspeed_kias", "airspeed_calls", "airspeed_submitted")
}
REFS = {**stall.REFS, **EXTRA, "handle": HANDLE}


def pixels(frame):
    # The English pilot popup at 1296 x 759. Exclude the underlying speed tape.
    patch = frame.crop((304, 136, 383, 158))
    def count(image, match):
        return sum(n for n, color in image.getcolors(2000) if match(*color))
    color = count(patch, lambda r, g, b: r > 164 and g > 142 and b < 85)
    letters = [count(patch.crop((x, 1, x+12, 21)), lambda r, g, b: max(r, g, b) < 137)
               for x in (3, 15, 27, 39, 51, 63)]
    return dict(amber=color, ink=letters)


def validate(log, folder):
    base = log["initial"]
    flap = log["flaps"]
    minimum, call = SCHEDULE[flap]
    shots = log["captures"]
    rows = log["trace"]
    require(set(shots) == {"normal", "call", "minimum", "clear"}, "Missing a bracketed frame")
    require(log["restored"]["paused"] and abs(log["restored"]["handle"]) < .01
            and abs(log["restored"]["throttle"]-base["throttle"]) < .002, "Cleanup")
    for name, item in shots.items():
        visible = name == "minimum"
        image = frame_at(folder, log, name)
        mark = pixels(image)
        ap = air.ap_pixels(image)
        require(ap["ap"] and not ap["fd"], name+" AP no longer green")
        require(mark == item["pixels"], name+" inconsistent speed box")
        if visible:
            require(mark["amber"] > 850 and min(mark["ink"]) >= 9, "Missing MINSPD "+str(mark))
        else:
            require(mark["amber"] < 40, name+" lingering or premature MINSPD")
        for s in (item["before"], item["after"]):
            require(s["paused"] and s["minspd"] == visible
                    and s["airspeed_calls"]-rows[0]["airspeed_calls"] == int(name != "normal")
                    and s["minspd_kias"] == minimum and s["airspeed_kias"] == call
                    and abs(s["flaps"]-flap/100) < .01, name+" threshold or flap setting")
            require((s["kias"] <= minimum) == visible, name+" label outside its band")
    for s in rows:
        require(not s["warning"] and s["servos"] and s["flight_director_mode"] == 2
                and s["heading_mode"] == 1 and s["vertical_mode"] == 6 and not s["ap_disc_cause"]
                and not s["airspeed_submitted"] and s["ap_disc_events"] == base["ap_disc_events"],
                "Unexpected AP, stall or speech event")
    result = {}
    for k, limit in (("minspd", minimum), ("airspeed_calls", call)):
        i = next(n for n, s in enumerate(rows) if s[k] > rows[0][k])
        require(i > 0 and rows[i]["time"]-rows[i-1]["time"] < .6
                and limit-1.4 <= rows[i]["kias"] <= limit+.4
                and rows[i-1]["kias"] >= limit-.4, k+" did not cross near "+str(limit))
        result[k] = [rows[j]["kias"] for j in (i-1, i)]
    require(result["airspeed_calls"][1] > result["minspd"][0], "Call did not precede the label")
    return result


class SpeedRun:
    def __init__(self, api, args, log):
        self.api, self.args, self.log = api, args, log
        self.initial = log["initial"]
        self.throttle, self.handle = self.initial["throttle"], 0.0

    def set_power(self, value):
        require(abs(self.api.get_scalar(t.THROTTLE)-self.throttle) < .01, "Power changed externally")
        self.throttle = value
        self.api.set_dataref(t.THROTTLE, value)

    def set_flaps(self, ratio):
        require(abs(self.api.get_scalar(HANDLE)-self.handle) < .01, "Flaps changed externally")
        self.handle = ratio
        self.api.set_dataref(HANDLE, ratio)

    def read(self, name, paused=False):
        s = a.sample(self.api, self.log, name)
        require(all(s[k] == 1 for k in ("enabled", "aircraft_match", "avionics", "running",
                                       "autopilot_has_power", "servos"))
                and not any(s[k] for k in stall.CLEAN) and s["paused"] == paused
                and (paused or s["active"]) and s["version"] == 139 and s["feed"] > .01
                and s["view"] == self.initial["view"] and not any(s["backup"])
                and s["flight_director_mode"] == 2 and s["vertical_mode"] == 6
                and s["heading_mode"] == 1 and not s["warning"], name+" lost AP, sensor or aircraft")
        require(abs(s["bank"]) < 14 and -10 < s["pitch"] < 17 and abs(s["Q"]) < 16
                and 63 < s["kias"] < (108 if self.handle > .51 else 145)
                and -7 < s["alpha"] < 16 and .6 < s["g"] < 1.4 and 5650 < s["pa_ft"] < 6350
                and abs(s["fpm"]) < 1450 and abs(s["mixture"]-self.initial["mixture"]) < .02,
                name+" outside observation limits")
        return s

    def until(self, label, predicate, limit):
        start = self.read(label)
        deadline = time.monotonic()+2.4*limit+5
        s = start
        while not predicate(s):
            require(time.monotonic() < deadline and s["time"]-start["time"] < limit, label+" not reached")
            time.sleep(.025)
            s = self.read(label)
        return s

    def snap(self, name):
        t.pause(self.api, True, 10)
        before = self.read(name+"_before", True)
        capture.screenshot(self.api, self.args.xplane/"Output"/"screenshots", self.args.out, name,
                           self.log, paused=True)
        after = self.read(name+"_after", True)
        item = self.log["captures"][name]
        item.update(before=before, after=after, pixels=pixels(frame_at(self.args.out, self.log, name)))
        print(name, before["time"], before["kias"], before["minspd"], before["airspeed_calls"],
              item["pixels"], flush=True)

    def fly(self):
        flap = self.args.flaps
        minimum, call = SCHEDULE[flap]
        self.read("frozen", True)
        t.pause(self.api, False, 10)
        self.read("entry")
        self.set_power(.14)
        if flap:
            self.until("first", lambda s: s["kias"] <= 119, 35)
            self.set_flaps(.5)
        if flap == 100:
            self.until("second", lambda s: s["kias"] <= 99 and s["flaps"] >= .49, 40)
            self.set_flaps(1.)
        self.until("establish", lambda s: s["kias"] <= 95 and abs(s["flaps"]-flap/100) < .01, 50)
        self.set_power({0: .14, 50: .25, 100: .38}[flap])
        self.snap("normal")
        t.pause(self.api, False, 10)
        self.until("voice", lambda s: s["kias"] < call-.65, 45)
        self.snap("call")
        t.pause(self.api, False, 10)
        self.until("visual", lambda s: s["kias"] < minimum-.60, 36)
        self.snap("minimum")
        self.set_power(.96)
        t.pause(self.api, False, 10)
        self.until("accelerate", lambda s: s["kias"] >= call+3, 55)
        self.snap("clear")


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    api.require_datarefs(set(power.REFS.values()) | set(REFS.values()))
    log["refs"] = power.REFS
    s = log["initial"] = a.sample(api, log, "start")
    a.guard(s, args.version)
    a.check_capture(api, args, s)
    power.verify_faults(s, None)
    require(s["paused"] and a.heading_alt(s) and s["source"] == 2 and s["gps_id"] in ("", "KLAX")
            and abs(s["latitude"]-32) < 1 and abs(s["longitude"]+121) < 1
            and abs(s["pa_ft"]-6000) < 80 and abs(s["bank"]) < 3 and abs(s["fpm"]) < 160
            and .55 < s["throttle"] < .95 and not any(s[k] for k in power.PRISTINE)
            and abs(api.get_scalar(HANDLE)) < .01, "Requires fresh offshore HDG/ALT")
    log["trace"].clear()
    log["refs"] = REFS
    c = SpeedRun(api, args, log)
    capture.command(api, b.d.PFD)
    try:
        c.fly()
    finally:
        t.pause(api, True, 10)
        try:
            verify_aircraft(api, args.acf)
            require(api.get_scalar(t.PAUSED), "Restoration requires pause")
            try:
                c.set_power(s["throttle"])
            finally:
                if c.handle:
                    c.set_flaps(0.)
        finally:
            capture.command(api, b.d.PFD)
    log["restored"] = c.read("restored", True)
    if args.verify:
        log["result"] = validate(log, args.out)
    log["status"] = "passed" if args.verify else "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--flaps", type=int, choices=tuple(SCHEDULE), required=True)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, flaps=args.flaps, status="incomplete", trace=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"minimum.json").open("x", encoding="utf8") as out:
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
