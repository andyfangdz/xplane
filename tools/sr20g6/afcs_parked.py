"""Observe the parked pilot AP with a lost servo feed in the SR20 trial.

Run only after idle.py via the hidden, soundless, joystick-disabled harness
with force feedback inactive. Commands operate the parked simulator only.
The three-breaker case parallels the SR20 AMM 22-10 p. 29 display check.
The single case isolates the AP SERVOS breaker and the retained selector.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path

import afcs_card as a
import afcs_ground as ground
import afcs_power as power
import afcs_trim
import air_sensors as air
import backup_card as b
from backup_card import require
import pft_card as pft
from sensor_labels import frame_at
import trial as t

CLEAR = "sim/autopilot/servos_fdir_off"
GUARDS = tuple(k for k in ground.GUARDS if k not in ("servos", "ap_lamp", "ap_disc_cause"))
EXTRA = {
    **pft.EXTRA,
    **{k: t.MOD+k for k in air.WARN},
    **{k: a.PROBE_REFS[k] for k in ("gia1", "gia2", "cb1", "cb2")},
    **{k: afcs_trim.REFS[k] for k in ("autopilot_disconnect", "roll_trim", "path_override",
                                     "pitch_servo", "roll_servo", "heading_mode", "vertical_mode")},
}
CLEAN = (*ground.CLEAN, "gia1", "gia2", "cb1", "cb2", "servos", "ap_lamp", "ap_disc_cause",
         "flight_director_mode", "rocker")


class Parked(ground.Ground):
    def __init__(self, api, args, log):
        super().__init__(api, args, log)
        self.refs.update(EXTRA)
        self.api.require_datarefs(self.refs.values())
        for cmd in (power.PANEL, CLEAR, t.MOD+"cb_gia1", t.MOD+"cb_gia2"):
            require(cmd in api.commands, "Missing "+cmd)

    def read(self, label):
        # The base Ground class disallows an AP. Here it is intentional.
        s = b.Displays.read(self, label)
        s["brightness"] = self.api.get_raw(ground.BRIGHTNESS)[4]
        require(not any(s[k] for k in GUARDS) and not s["path_override"][0]
                and s["view"] == 1026 and s["aircraft_match"] and s["brake"] >= .97
                and abs(s["throttle"]) <= .02 and (s["paused"] or s["active"])
                and s["avionics"] and s["autopilot_has_power"], label+" left parked conditions")
        return s

    def snap(self, label):
        item = self.snapshot(label)
        image = frame_at(self.args.out, self.log, label)
        item.update(ap_pixels=air.ap_pixels(image), mark=pft.classify(image, False))
        s = item["before"]
        print(label, "AP/FD/PFT", s["servos"], s["flight_director_mode"], s["state"],
              "cause", s["ap_disc_cause"], item["mark"]["result"], item["ap_pixels"], flush=True)
        return s

    @contextmanager
    def outage(self):
        both = self.args.case == "group"
        with self.power_off():
            try:
                if both:
                    for i in ("1", "2"):
                        require(not self.api.get_scalar(self.refs["cb"+i]), "Already open")
                        self.command(t.MOD+"cb_gia"+i)
                        self.wait("open_"+i, lambda s: s["cb"+i] and s["gia"+i] == 6)
                self.wait("open", lambda s: s["breakers_open"] == (3 if both else 1))
                yield
            finally:
                if both:
                    for i in ("2", "1"):
                        if self.api.get_scalar(self.refs["cb"+i]) == 1:
                            self.command(t.MOD+"cb_gia"+i)
                    self.wait("closed", lambda s: not any(s[k] for k in ("cb1", "cb2", "gia1", "gia2")))

    def test(self):
        self.normal()
        self.wait("align", lambda s: min(s["spin"][:2]) >= .97 and not any(s["gyro_flag"][:2])
                  and not s["sensor_compare"] and s["state"] == 4 and s["brightness"] > .05, 50)
        with self.window(b.PILOT):
            s = self.snap("normal")
            require(not any(s[k] for k in CLEAN), "Not ready for the parked check")
            self.command(power.PANEL)
            self.watch("engage", 1.1)
            s = self.snap("selected")
            if not s["servos"] or s["flight_director_mode"] != 2:
                self.log["limited"] = "Native parked engagement unavailable"
                return
            with self.outage():
                self.snap("early")
                self.watch("hold", 5.6)
                self.snap("late")
                self.command(a.YOKE_DISCONNECT)
                self.snap("ack")
            self.watch("restart", 2.1)
            s = self.snap("restart")
            if s["servos"] or s["flight_director_mode"] == 2:
                self.log["limited"] = "AP demand returned on power restoration"
                return
            if s["state"] == 2:
                # Verify a fresh panel press is blocked until PFT succeeds.
                self.command(power.PANEL)
                s = self.snap("inhibit")
                if s["servos"] or s["flight_director_mode"] == 2:
                    self.log["limited"] = "AP engaged during preflight"
                    return
            self.watch("finish", 15.5)
            self.snap("complete")


def restore_pitch(api, samples, prior, parked):
    # A simulated parked AP can autotrim while engaged. A pilot rocker
    # sweep has a tighter bound in afcs_trim. Do not relax that check.
    # Require an actual recorded AP drive, a neutral grip, a stationary
    # airplane and an off controller. Never restore an unknown input.
    start, value = prior["trim"], parked["trim"]
    require(not parked["servos"] and not parked["flight_director_mode"] and parked["paused"]
            and parked["brake"] > .97 and abs(parked["speed"]) < .25
            and not any(s["rocker"] for s in samples), "No isolated trim restoration")
    if abs(start-value) < .12:
        afcs_trim.restore(api, "trim", start)
        return
    driven = [s for s in samples if s["servos"] and s["flight_director_mode"] == 2]
    require(len(driven) >= 2 and all(abs(s["trim"]-start) < .35 for s in samples)
            and abs(driven[-1]["trim"]-value) < .04, "Unexplained trim movement")
    ref = afcs_trim.REFS["trim"]
    require(api.get_scalar(t.PAUSED) == 1 and abs(api.get_scalar(ref)-value) < .00001,
            "Trim changed while paused")
    api.set_dataref(ref, start)
    require(abs(api.get_scalar(ref)-start) <= .00001, "Autotrim restoration")


def verify(log, folder):
    caps = log["captures"]
    both = log["case"] == "group"
    expected = dict(normal="clear", selected="clear", early="clear" if both else "AFCS",
                    late="clear" if both else "AFCS", ack="clear" if both else "AFCS",
                    restart="checking", inhibit="checking", complete="clear")
    require(not log.get("limited") and list(caps) == list(expected),
            log.get("limited", "Incomplete parked test"))
    base = caps["normal"]["before"]
    for name, item in caps.items():
        outage = name in ("early", "late", "ack")
        released = name not in ("normal", "selected")
        warning = name in ("early", "late")
        image = frame_at(folder, log, name)
        pix = air.ap_pixels(image)
        mark = pft.classify(image, False)
        require(item["mark"] == mark and mark["result"] == expected[name], name+" equipment status")
        require(pix == item["ap_pixels"], name+" AP cell mismatch")
        if warning:
            require(min(pix["red"], pix["white"]) > 32 and max(pix["red"], pix["white"]) > 220
                    and pix["green"] < 15 and pix["amber"] < 12, name+" missing AP warning")
        elif name == "selected":
            require(pix["ap"] and max(pix["red"], pix["amber"]) < 12, "Missing green AP")
        else:
            require(not pix["ap"] and max(pix["red"], pix["amber"]) < 12, name+" stale AP cell")
        for s in (item["before"], item["after"]):
            require(s["afcs_faults"] == (8 if outage else 0) and s["breakers_open"] ==
                    (int(outage)*(3 if both else 1)) and s["gia1"] == s["gia2"] == 6*int(both and outage),
                    name+" incorrect outage")
            require(s["servos"] == s["ap_lamp"] == int(name == "selected")
                    and (s["flight_director_mode"] == 2) == (name == "selected"), name+" AP demand")
            require(s["ap_disc_events"]-base["ap_disc_events"] == int(released)
                    and s["ap_disc_cause"] == (4 if warning else 0)
                    and s["ap_disc_ack"]-base["ap_disc_ack"] == int(released and not warning),
                    name+" AP warning or acknowledgement")
            require(s["afcs_releases"]-base["afcs_releases"] == int(released)
                    and s["afcs_release_blocked"] == base["afcs_release_blocked"],
                    name+" unconfirmed release")
            if name == "late":
                require(s["ap_disc_age_s"] > 5 and not s["autopilot_disconnect"], "Warning cut short")
            require(s["state"] == (0 if outage else 2 if name in ("restart", "inhibit") else 4)
                    and s["inhibits"]-base["inhibits"] == int(name in ("inhibit", "complete"))
                    and s["passes"]-base["passes"] == int(name == "complete")
                    and s["failures"] == base["failures"], name+" PFT")
    start = caps["early"]["before"]["seconds"]
    later = [s for s in log["observations"] if s["seconds"] >= start]
    require(len(later) > 40 and all(not s["servos"] and s["flight_director_mode"] < 2 for s in later),
            "Transient AP re-engagement")
    require(any(ground.lamps_on(s) and s["state"] == 3 for s in later), "No lamp check")
    before, after = log["initial"], log["after"]
    require(after["paused"] and not any(after[k] for k in CLEAN)
            and all(abs(after[k]-before[k]) < .0001 for k in ("trim", "roll_trim")),
            "Parked configuration not restored")


def execute(api, args, log):
    c = Parked(api, args, log)
    prior = log["initial"] = c.read("initial")
    require(prior["paused"] and not any(prior[k] for k in CLEAN) and prior["backup"] == [0, 0]
            and not prior["mode"] and all(abs(prior[k]) < .4 for k in ("trim", "roll_trim")),
            "Start from a fresh paused idle run")
    try:
        t.pause(api, False, 10)
        c.test()
    finally:
        try:
            if api.get_scalar(c.refs["servos"]) or api.get_scalar(c.refs["flight_director_mode"]):
                c.command(CLEAR)
        finally:
            t.pause(api, True, 10)
        parked = c.read("isolated")
        restore_pitch(api, log["observations"], prior, parked)
        afcs_trim.restore(api, "roll_trim", prior["roll_trim"])
        last = log["after"] = c.read("restored")
        for k in (*CLEAN, "backup", "avionics", "mode", "paused"):
            require(last[k] == prior[k], "Unrestored "+k)
    if args.verify:
        verify(log, args.out)
    log["status"] = "passed" if args.verify else "observed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case", choices=("single", "group"), required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--acf", required=True)
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--verify", action="store_true")
    p.set_defaults(messages=False)
    args = p.parse_args()
    if not t.field_trial(args.acf, 139) or args.version != 139:
        p.error("Use a separate 1.39 systems trial")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, case=args.case, status="incomplete", observations=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"parked.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                execute(api, args, log)
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
