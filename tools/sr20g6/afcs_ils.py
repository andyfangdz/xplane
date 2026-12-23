"""Observe a real X-Plane NAV1 LOC and GS capture, then a coupled go-around.

For a hidden SR20 systems trial, immediately after systems_entry.py --ils.
Uses the simulator's local 1200 navigation database and a synthetic offset
over the ocean. No loaded procedure, chart, navigator sequencing, landing
or manual input. Do not use this exercise to navigate an aircraft.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import time

import afcs_card as a
import afcs_approach as configured
from afcs_course import delta
from afcs_esp import hidden
import afcs_level as level
import afcs_power as power
import afcs_vor as nav
import annunciators
from backup_card import require
import capture
from lifecycle import verify_aircraft
import systems_entry as entry
import trial as t

toga = level.toga
APR = "sim/GPS/g1000n1_apr"
GO_ALT = 3000.
# One interruption per fresh capture. The named entries are simulator
# failures, not writes to signal validity, steering, needles or servos.
FAULTS = {key: "sim/operation/failures/rel_"+ref
          for key, ref in (("locator", "loc"), ("slope", "gls"), ("receiver", "nav1"))}


def check_radios(s, active=None):
    require(all(s[key] == (6 if active == key else 0) for key in FAULTS),
            "Unexpected radio failure selection")


def interrupt_radio(api, log, choice):
    """Disallow pre-existing and simultaneous failures, even on other paths."""
    require(choice in FAULTS and "pending" not in log, "Unplanned failure")
    check_radios({k: api.get_scalar(ref) for k, ref in FAULTS.items()})
    log["pending"] = choice
    api.set_dataref(FAULTS[choice], 6)
    check_radios({k: api.get_scalar(ref) for k, ref in FAULTS.items()}, choice)


def repair_radio(api, log):
    """Clear only the test selector, and never replace an external change."""
    choice = log.get("pending")
    if not choice:
        return
    ref = FAULTS[choice]
    if api.get_scalar(ref) == 6:
        api.set_dataref(ref, 0)
    require(api.get_scalar(ref) == 0, "Could not restore "+choice)
    del log["pending"]


REFS = {
    **level.REFS, **nav.REFS, **FAULTS,
    "rpm": configured.REFS["rpm"],
    **{k: t.REFS[k] for k in ("kg", "map_inhg")},
    **{k: t.MOD+k for k in ("gph", "shaft_pct", "eis_power_pct", "eis_map_inhg")},
    "vy": t.POS+"local_vy", "elev": t.REFS["elevation_m"],
    "pilot_fpm": "sim/cockpit2/gauges/indicators/vvi_fpm_pilot",
    "key_apr": annunciators.REFS["lamp_apr"],
    "key_nav": annunciators.REFS["lamp_nav"],
    "override_cdi": "sim/operation/override/override_navneedles",
    **{k: nav.RADIO+"indicators/"+s for k, s in (
        ("gs_flag", "nav1_flag_glideslope_mech"), ("gs", "nav1_vdef_dots_pilot"),
        ("hsi_gs", "hsi_vdef_dots_pilot"), ("hsi_gs_flag", "hsi_flag_glideslope_pilot_mech"))},
}
def measurements(acf):
    refs = REFS.copy()
    trial = acf.split("/")[-2]
    if trial >= "u139b":
        refs["eis_power_estimated"] = t.MOD+"eis_power_estimated"
    if trial >= "u139c":
        refs.update({k: t.MOD+k for k in ("ils_tracking", "ils_loc_retained", "ils_arms",
                                          "ils_blocked", "ils_loc_flash_s", "ils_gs_flash_s")})
    return refs


GUARDS = tuple(k for k in level.Level.panel_guards if k not in ("approach_status", "glideslope_status"))
CLEAN = (*GUARDS, *level.slow.GUARDS, *level.slow.AXES, "warning", "override_cdi", "cas_warnings")
REPORT = ("time", "pa_ft", "kias", "bank", "heading_mode", "nav_status", "vertical_mode",
          "approach_status", "glideslope_status", "hsi_dots", "hsi_gs", "fpm", "fd_pitch", "source")


def radio(rows):
    """Read the matched pair only. XP-NAV1200 p. 6 encodes magnetic*360 + true."""
    stations = [r for r in rows if len(r) > 11 and r[0] in ("4", "6")
                and r[8] == "KLAX" and r[10] == "06R"]
    require(len(stations) == 2 and {r[0] for r in stations} == {"4", "6"}, "Expected one LOC and one GS")
    loc, gs = sorted(stations)
    mag, bearing = divmod(float(loc[6]), 360.)
    channel = int(loc[4])
    require(loc[4] == gs[4] and loc[7] == gs[7] and re.fullmatch(r"I[A-Z]{3}", loc[7])
            and 10810 <= channel <= 11195 and 65 <= mag <= 76 and 80. < bearing < 86.
            and abs(float(gs[6]) % 1000 - bearing) < .2
            and all(33.90 < float(r[1]) < 34. and -118.46 < float(r[2]) < -118.34 for r in stations),
            "Incompatible simulated localizer or glide transmitter")
    return dict(ident=loc[7], channel=channel, mag=mag, bearing=bearing)


def station(xplane):
    files = (xplane/"Custom Data/earth_nav.dat", xplane/"Resources/default data/earth_nav.dat")
    path = next((p for p in files if p.is_file()), None)
    require(path, "No simulator navigation data")
    with path.open(encoding="utf8", errors="replace") as f:
        next(f)
        header = next(f).split()
        require(header[0] == "1200", "Expected XP-NAV1200 data")
        return radio(line.split() for line in f if " KLAX " in line)


def pace_power(previous, speed, trend):
    """Simulated pilot setting before GS capture. No control after intercept."""
    # Evaluate a nine-second speed projection on three-second intervals.
    error = 100.5-(speed+9.*trend)
    if abs(error) < .8:
        return previous
    return min(.74, max(.22, previous+min(.065, max(-.065, error*.009))))


def profile_power(start, seconds):
    # A single two-second advance to the existing exercise power.
    return start+(.96-start)*min(1., max(0., seconds/2.))


def intercept_ready(rows):
    """Use the offset entry only once both native needles have settled."""
    if not rows:
        return False
    end = rows[-1]["time"]
    recent = [r for r in rows if end-r["time"] <= 1.3]
    if len(recent) < 5 or end-recent[0]["time"] < .9:
        return False
    if not all(0 <= b["time"]-a["time"] < .40 for a, b in zip(recent, recent[1:])):
        return False
    if not all(s["source"] == 0 and s["flag"] and not s["gs_flag"] and not s["hsi_gs_flag"]
               and s["heading_mode"] == 1 and s["alt_status"] == 2 and not s["nav_status"]
               and -2.51 <= s["hsi_dots"] <= -2.10 and abs(s["hsi_dots"]-s["dots"]) < .05
               and s["hsi_gs"] < -1.6 for s in recent):
        return False
    dots = [r["hsi_dots"] for r in recent]
    return max(dots)-min(dots) < .12


class Approach(level.Level):
    def read(self, name, paused=False):
        s = a.sample(self.api, self.log, name)
        a.guard_equipment(s, self.args.version)
        check_radios(s, self.log.get("pending"))
        half = self.log.get("profile") == "half"
        require(abs(s["handle"]-self.handle) < .01 and
                (-.005 < s["flaps"] < .51 and s["kias"] <= 119.
                 if half and self.handle else abs(s["flaps"]) < .005), name+" ILS configuration")
        require(s["paused"] == paused and (paused or s["active"]) and s["view"] == self.initial["view"]
                and not any(s["backup"]) and not any(s[k] for k in CLEAN) and s["feed"] > .01
                and abs(s["pilot"]) < .01 and abs(s["roll_input"]) < .01
                and abs(s["throttle"]-self.throttle) < .015
                and abs(s["mixture"]-self.initial["mixture"]) < .015, name+" controls or alert")
        require(33.85 < s["latitude"] < 34. and -118.70 < s["longitude"] < -118.455
                and 1300. < s["pa_ft"] < 3350. and abs(s["bank"]) < 29. and abs(s["pitch"]) < 14.
                and 93. < s["kias"] < 155. and abs(s["fpm"]) < 2250. and .55 < s["g"] < 1.6
                and abs(s["Q"]) < 18. and 1550 < s["rpm"] < 2770, name+" outside ILS exercise")
        require(s["servos"] and s["flight_director_mode"] == 2
                and s["ap_disc_events"] == self.initial["ap_disc_events"], name+" AP released")
        if self.log.get("tuned"):
            switched = self.args.interrupt == "switch" and "loss_time" in self.log
            require(s["freq"] == self.log["station"]["channel"]
                    and (s["source"] in (0, 2) if "go_time" in self.log
                         else s["source"] == (2 if switched else 0)), name+" radio or CDI changed")
        return s

    def show(self, name):
        self.snap(name)
        s = self.log["captures"][name]["before"]
        ident = self.log["captures"][name]["ident"] = nav.Vor.ident(self)
        print(name, ident, *(f"{k}={s[k]:.2f}" for k in REPORT), flush=True)
        t.pause(self.api, False, 10)

    def monitor(self, name, predicate, seconds):
        """Poll an actual signal. Exit on expiry without attempting another mode."""
        deadline = time.monotonic()+seconds*2.5+7
        first = self.read(name)
        row, last = first, first["time"]-10.
        while True:
            if row["time"]-last >= 5.:
                print(name, *(f"{k}={row[k]:.2f}" for k in REPORT), flush=True)
                last = row["time"]
            if predicate(row):
                return True
            if row["time"]-first["time"] >= seconds or time.monotonic() >= deadline:
                self.log["limited"] = name
                self.show("limit")
                return False
            time.sleep(.09)
            row = self.read(name)

    def tune(self):
        station = self.log["station"]
        require(self.api.get_scalar(nav.FREQ) == self.initial["freq"], "Frequency changed externally")
        self.api.set_dataref(nav.FREQ, station["channel"])
        if not self.monitor("station", lambda s: s["freq"] == station["channel"]
                            and nav.Vor.ident(self) == station["ident"], 15.):
            return False
        a.key(self.api, self.log, nav.VLOC, wait=.45)
        selected = self.read("select")
        require(selected["source"] == 0 and a.heading_alt(selected)
                and (abs(delta(self.initial["crs"], selected["crs"])) < .1
                     or abs(delta(selected["crs"], station["mag"])) < 3.), "Unexpected course selection")
        self.log["crs_before"] = selected["crs"]
        self.api.set_dataref(nav.CRS, station["mag"])
        self.watch("tune", 1.25)
        selected = self.read("tune")
        require(selected["source"] == 0 and abs(delta(selected["obs"], station["mag"])) < 3.
                and abs(delta(selected["track"], station["mag"])) < 33.
                and nav.Vor.ident(self) == station["ident"], "Incorrect ILS course or identity")
        self.log["tuned"] = True
        # A source switch can sweep through the center before settling
        # well off course. Do not couple APR or NAV during this sweep.
        settling = []

        def offset(s):
            settling.append(s)
            return intercept_ready(settling)

        self.until("offset", offset, 14.)
        self.show("tuned")
        return True

    def interrupt(self, go):
        require(go["pa_ft"] > 1710 and go["kias"] < 144
                and abs(go["bank"]) < 6 and abs(go["hsi_gs"]) < 1,
                "Unsettled before approach interruption")
        self.log["before_loss"] = go
        self.log["loss_time"] = go["time"]
        if self.args.interrupt == "switch":
            a.key(self.api, self.log, nav.GPS, duration=.09, wait=.08)
        else:
            interrupt_radio(self.api, self.log, self.args.interrupt)
        # Two early captures sample the two phases of a flashing annunciation.
        for name, elapsed in (("lost", .26), ("alternate", .82), ("tracking", 4.22), ("expired", 10.75)):
            self.until("loss", lambda s: s["time"]-go["time"] >= elapsed, elapsed+1.)
            self.show(name)
            if name == "alternate" and self.args.resume_vs:
                prior = self.read("before_vs")
                require(prior["vertical_mode"] == 3 and prior["pitch_status"] == 2
                        and not prior["glideslope_status"] and abs(prior["bank"]) < 6
                        and -990 < prior["fpm"] < -260 and prior["ils_gs_flash_s"] > 0.,
                        "No PIT handoff for pilot VS")
                self.log["transfer"] = prior["time"]
                a.key(self.api, self.log, level.slow.VS, duration=.14, wait=.18)
                selected = self.read("after_vs")
                if selected["vvi_status"] == 2:
                    self.log["selected_vs"] = selected["vvi_dial_fpm"]
        if "pending" in self.log:
            repair_radio(self.api, self.log)
            self.watch("restoring", 3.)
            self.show("signal")

    def establish(self):
        """Set up the slower comparison on a live LOC. Freeze power at GS."""
        first = self.read("slow_entry")
        require(first["alt_status"] == first["nav_status"] == 2
                and first["glideslope_status"] == 1 and first["hsi_gs"] < -1.6
                and abs(first["handle"]) < .01 and first["kias"] > 112., "No room to slow")
        half = self.log["profile"] == "half"
        self.set_power(.34)
        previous = first
        deadline = time.monotonic()+370.
        while True:
            s = self.read("configure")
            require(s["nav_status"] == 2 and s["glideslope_status"] in (1, 2),
                    "Lost approach while slowing")
            if s["glideslope_status"] == 2:
                require(abs(s["flaps"]-(.5 if half else 0.)) < .01, "Unexpected flaps at capture")
                return
            require(time.monotonic() < deadline and s["time"]-first["time"] < 160.
                    and s["alt_status"] == 2 and abs(s["pa_ft"]-2000.) < 85., "Unstable before GS")
            if half and not self.handle and s["kias"] < 115.:
                self.set_flaps(.5)
            dt = s["time"]-previous["time"]
            if dt >= 3.:
                trend = (s["kias"]-previous["kias"])/dt
                if s["kias"] < 112. or previous["kias"] < 112.:
                    setting = pace_power(self.throttle, s["kias"], trend)
                    if setting != self.throttle:
                        self.set_power(setting)
                previous = s
            if int((s["time"]-first["time"])/10.) > self.log.get("interval", -1):
                self.log["interval"] = int((s["time"]-first["time"])/10.)
                print("configure", *(f"{k}={s[k]:.2f}" for k in (
                    "time", "kias", "flaps", "throttle", "rpm", "map_inhg", "fpm", "hsi_gs")), flush=True)
            time.sleep(.10)

    def advance(self, go):
        start = go["throttle"]
        first = go["time"]
        # No speed, attitude or altitude feedback during the advance.
        for _ in range(100):
            s = self.read("advance")
            power = profile_power(start, s["time"]-first)
            self.set_power(power)
            if power >= .95999:
                return
            time.sleep(.025)
        raise RuntimeError("Power travel timed out")

    def fly(self):
        t.pause(self.api, False, 10)
        self.watch("begin", .45)
        if not self.tune():
            return
        nav_entry = self.args.nav_only or self.args.nav_apr
        a.key(self.api, self.log, nav.NAV if nav_entry else APR, duration=.14, wait=.45)
        self.watch("arm", .85)
        self.show("lateral" if nav_entry else "armed")
        if not self.monitor("intercept", lambda s: s["nav_status"] == 2, 85.):
            return
        self.watch("localizer", 2.)
        self.show("beam" if nav_entry else "localizer")
        if self.args.nav_only:
            # Above and below the center of a valid GS, without arming it.
            # Stop on an unexpected capture. Never cancel or drive the axis.
            if self.monitor("level", lambda s: s["glideslope_status"] == 2
                            or (not s["gs_flag"] and s["hsi_gs"] >= .75), 148.):
                self.show("through")
            return
        if self.args.nav_apr:
            self.watch("inbound", 8.)
            self.show("inbound")
            select = self.read("select_approach")
            require(select["nav_status"] == select["alt_status"] == 2
                    and not select["glideslope_status"] and select["hsi_gs"] < -1.0,
                    "Unexpected guidance before APR")
            a.key(self.api, self.log, APR, duration=.14, wait=.45)
            self.watch("approach", .85)
            self.show("localizer")
        profile = self.log.get("profile")
        if profile:
            self.establish()
        elif not self.monitor("above", lambda s: s["glideslope_status"] == 2, 135.):
            return
        self.watch("capture", 1.15)
        self.show("glideslope")
        require(abs(self.api.get_scalar(toga.DIAL)-self.initial["altitude_dial_ft"]) < .1,
                "Altitude preselection changed externally")
        self.api.set_dataref(toga.DIAL, GO_ALT)
        if profile:
            self.set_power(max(.23, self.throttle-.15))
        else:
            self.set_power(max(.35, self.throttle-.14))
        self.watch("descending", 12. if profile else 9.)
        self.show("descent")
        if self.args.interrupt and "ils_tracking" in self.log["refs"]:
            # Pausing for the screenshot invalidated the live beam check.
            # Give the aircraft two continuous seconds at the controls.
            self.watch("coupled", 2.45)
        go = self.read("before_go")
        require(go["nav_status"] == go["glideslope_status"] == 2 and abs(go["hsi_dots"]) < 1.25
                and abs(go["bank"]) < 10 and -1580 < go["fpm"] < -180
                and go["pa_ft"] > 1550. and go["kias"] < 144., "Unstable before TO/GA")
        if self.args.interrupt:
            self.interrupt(go)
            return
        if profile:
            require(95. <= go["kias"] <= 110. and -740. < go["fpm"] < -275., "Outside GA comparison")
        self.log["go_time"] = go["time"]
        a.key(self.api, self.log, toga.TOGA, duration=.13, wait=.02)
        if profile:
            self.advance(go)
        else:
            self.set_power(.96)
        self.watch("command", .45 if profile else 1.2)
        self.show("goaround")
        self.watch("climbing", 9. if profile else 7.)
        self.show("climb")
        if self.args.capture:
            if not self.monitor("rejoin", lambda s: s["alt_status"] == 2
                                and abs(s["pa_ft"]-GO_ALT) < 50. and abs(s["fpm"]) < 180., 100.):
                return
            self.watch("hold", 4.)
            self.show("altitude")


# Display and tracking comparisons for this controlled simulator exercise.
# Not equipment tolerances or approach clearance limits.
ARMED = ("tuned", "armed", "localizer", "glideslope", "descent")
BEAM = ("lateral", "beam", "through", "inbound")
GA = ("goaround", "climb")
LOSS = ("lost", "alternate", "tracking", "expired")


def phases(log):
    if log.get("nav_only"):
        return ("tuned", "lateral", "beam", "through")
    if log.get("nav_apr"):
        return ("tuned", "lateral", "beam", "inbound")+ARMED[2:]+GA
    if log.get("interrupt"):
        extra = () if log["interrupt"] == "switch" else ("signal",)
        return ARMED+LOSS+extra
    return ARMED+GA+(("altitude",) if log["capture"] else ())


def state(name, s):
    """Each paired capture must carry the active AND armed indications."""
    heading, vertical = s["heading_mode"], s["vertical_mode"]
    loc, gs = s["nav_status"], s["glideslope_status"]
    if name in ARMED+BEAM:
        want = {
            "lateral": (1, 6, 1, 0), "beam": (2, 6, 2, 0),
            "through": (2, 6, 2, 0), "inbound": (2, 6, 2, 0),
            "tuned": (1, 6, 0, 0), "armed": (1, 6, 1, 1), "localizer": (2, 6, 2, 1),
            "glideslope": (2, 8, 2, 2), "descent": (2, 8, 2, 2),
        }[name]
        require(s["source"] == 0 and (heading, vertical, loc, gs) == want,
                f"{name} expected {want}, observed {(heading, vertical, loc, gs)}")
        require((s["alt_status"] == 2) == (vertical == 6), name+" ALT capture")
        if name in BEAM:
            require(s["key_nav"] and not s["key_apr"], "NAV without an approach")
        if name == "armed":
            require(s["hnav_armed"] and s["approach_status"], "Missing approach arm")
        if name == "descent":
            require(-1580 < s["fpm"] < -180 and abs(s["hsi_dots"]) < 1.25
                    and abs(s["hsi_gs"]) < 1 and abs(s["bank"]) < 10, "LOC/GS tracking")
    if name in GA:
        require(heading == vertical == 10 and s["lateral"] == s["vertical"] == 2
                and abs(s["target"]-7.) < .01
                and abs(s["flight_director_roll_deg"]) < .5 and s["altitude_hold_armed"]
                and not (gs or loc or s["approach_status"]) and abs(s["throttle"]-.96) < .01,
                name+" GA guidance")
        if name == "climb":
            require(abs(s["fd_pitch"]-7.) < .25 and s["fpm"] > 150 and abs(s["bank"]) < 5,
                    "No settled pitch cue or climb after TO/GA")
    if name == "altitude":
        require(vertical == 6 and s["alt_status"] == 2 and abs(s["pa_ft"]-GO_ALT) <= 55
                and abs(s["fpm"]) < 220 and not (gs or loc), "Missed go-around altitude")
    if name in GA or name in ("descent", "altitude"):
        require(abs(s["altitude_dial_ft"]-GO_ALT) < .1, name+" altitude selection")


def signal_modes(log, rows, metrics):
    """Check actual guidance and independent pilot action after a loss."""
    choice = log["interrupt"]
    transfer = log.get("transfer")
    require(bool(log.get("resume_vs")) == bool(transfer), "Missing VS transfer")
    require(all(s["source"] == (2 if choice == "switch" else 0)
                and s["altitude_dial_ft"] == GO_ALT and not s["glideslope_status"]
                and not s["approach_status"] and abs(s["bank"]) < 9. for s in rows),
            "Vertical approach persisted")
    require(all(s["vertical_mode"] == 3 and s["pitch_status"] == 2 for s in rows
                if not transfer or s["time"] < transfer), "Lost GS did not revert to pitch hold")
    if transfer:
        selected = log["selected_vs"]
        require(-1100 <= selected <= -200 and abs(log["after"]["vvi_dial_fpm"]-log["initial"]["vvi_dial_fpm"]) < .1
                and all(s["vertical_mode"] == 4 and s["vvi_status"] == 2
                        and abs(s["vvi_dial_fpm"]-selected) < .1 and not s["ils_gs_flash_s"]
                        for s in rows if s["time"] > transfer+.7), "Pilot VS or acknowledgement lost")
    if choice == "slope":
        require(all(s["heading_mode"] == s["nav_status"] == 2 and abs(s["hsi_dots"]) < 1.25
                    and s["flag"] == s["hsi_flag"] == 1 for s in rows),
                "Localizer failed with glideslope alone")
        require(all(log["captures"][k]["ident"] == log["station"]["ident"] for k in LOSS+("signal",)),
                "Lost station during isolated GS failure")
    else:
        require(all(s["heading_mode"] == 0 and s["roll_status"] == 2 and not s["nav_status"]
                    and abs(s["flight_director_roll_deg"]) < .5 for s in rows), "No return to level ROL")
    if "ils_tracking" not in rows[0]:
        return
    prior = log["before_loss"]
    require(prior["ils_tracking"] and prior["nav_status"] == prior["glideslope_status"] == 2
            and prior["time"] == log["loss_time"], "No confirmed beam")
    expected = dict(ils_loc_retained=int(choice == "slope"), ils_arms=int(choice != "slope"), ils_blocked=0)
    require(all(all(s[k]-prior[k] == count for k, count in expected.items())
                and s["altitude_hold_armed"] == s["alt_status"] == 1 and not s["ils_tracking"]
                and not s["key_apr"] and bool(s["key_nav"]) == (choice == "slope") for s in rows),
            "Unexpected mode, arm, lamp or command count")
    if choice == "slope":
        # Batch fields can straddle frames. A plugin count on its own
        # can arrive before the observer sees the active LOC selectors.
        arrivals = [s for s in log["trace"] if s["time"] > prior["time"]
                    and s["ils_loc_retained"] == prior["ils_loc_retained"]+1
                    and s["source"] == 0 and s["heading_mode"] == s["nav_status"] == 2
                    and s["flag"] == s["hsi_flag"] == 1 and abs(s["hsi_dots"]) < 1.25
                    and s["key_nav"] and not s["key_apr"]]
        require(arrivals and arrivals[0]["time"]-prior["time"] < .9, "Delayed lateral recovery")
        metrics["loc_confirmed_by_s"] = arrivals[0]["time"]-prior["time"]
    metrics.update(expected)


def loss_marks(log, name, marks):
    """Check which pilot cells alternate and the actual white altitude arm."""
    if name not in LOSS+("signal",) or not log.get("interrupt"):
        return
    s = log["captures"][name]["before"]
    if "ils_tracking" not in s:
        return
    require(marks["arm"][1]+marks["setting"][1] > 155, name+" white ALTS")
    choice = log["interrupt"]
    elapsed = s["time"]-log["loss_time"]
    for key, cell, fault in (("ils_loc_flash_s", "side", choice in ("locator", "receiver")),
                             ("ils_gs_flash_s", "vert", choice != "switch")):
        timer = s[key]
        pilot = key == "ils_gs_flash_s" and log.get("transfer") and s["time"] > log["transfer"]
        if fault and not pilot and elapsed < 10.:
            require(0. < timer <= 10. and abs(10.-timer-elapsed) < .45, name+" flash time "+cell)
        else:
            require(not timer, name+" unexpected timer "+cell)
        green, white, amber = marks[cell]
        if choice == "switch" and elapsed < 10.:
            # Source changes use the host's native mode indication.
            require(green > 100 or amber > 275, name+" no mode "+cell)
        elif timer and (10.-timer) % 1. < .5:
            require(amber > 300 and max(green, white) < 30, name+" lost mode "+cell)
        else:
            require(green > 96 and max(white, amber) < 30, name+" active mode "+cell)


def verify_interruption(log, metrics):
    """Check each affected axis after loss and look for unwanted recapture."""
    choice = log["interrupt"]
    require("go_time" not in log and not log.get("pending"), "Interruption not restored")
    at = log["loss_time"]
    rows = [s for s in log["trace"] if s["time"] >= at+.9]
    require(rows and rows[-1]["time"] > at+10., "Short signal test")
    for label in LOSS:
        for key in ("before", "after"):
            s = log["captures"][label][key]
            check_radios(s, None if choice == "switch" else choice)
    if choice != "switch":
        for key in ("before", "after"):
            check_radios(log["captures"]["signal"][key])
    signal_modes(log, rows, metrics)
    metrics.update(sample_s=rows[-1]["time"]-at, final_pitch=rows[-1]["fd_pitch"],
                   final_roll=rows[-1]["flight_director_roll_deg"])


def mode_marks(image):
    """Inspect the X1000 mode cells, excluding the borders and AP cell."""
    require(image.size == (1296, 759), "Unexpected pilot display size")
    def sample(left, right):
        region = image.crop((left, 94, right, 110)).convert("RGB")
        green = white = amber = 0
        for n, (r, g, b) in region.getcolors(region.width*region.height):
            green += n * (g >= 130 and g > max(r, b)*1.6)
            white += n * (min(r, g, b) >= 165)
            amber += n * (min(r, g) >= 145 and b < 95)
        return green, white, amber
    return dict(loc=sample(409, 456), side=sample(466, 516), vert=sample(614, 660),
                setting=sample(663, 762), arm=sample(766, 854))


def check_display(name, marks):
    """Get both the annunciator state and annunciations rendered by the host."""
    if name not in ARMED+BEAM+GA+("altitude",):
        return
    for k in ("vert", "side"):
        green, white, amber = marks[k]
        require(green > 102 and max(white, amber) < 16, name+" active "+k)
    loc, gs, setting = (marks[k] for k in ("loc", "arm", "setting"))
    require((loc[1] > 90 if name in ("armed", "lateral") else max(loc) < 16), name+" white LOC")
    if name in ("armed", "localizer"):
        require(gs[1] > 95 and max(gs[0], gs[2]) < 16, name+" white GS")
    elif name in GA:
        require(gs[1]+setting[1] > 165 and setting[0] < 16, name+" white ALTS")
    else:
        require(max(gs) < 16, name+" unexpected vertical arm")
    if name in BEAM+("tuned", "armed", "localizer", "altitude"):
        require(setting[0] > 312 and setting[1] < 16, name+" altitude field")
    if name in ("glideslope", "descent"):
        require(max(setting) < 16, name+" altitude remains on GS")


def check_beam(s):
    """Require actual reception, independent of the armed and active modes."""
    require(s["flag"] and not s["gs_flag"] and not s["hsi_gs_flag"]
            and abs(s["gs"]-s["hsi_gs"]) < .05, "Missing NAV1 signal or invalid GS")


def nav_path(log, loc):
    """Check that NAV alone never captured or even armed the GS."""
    captures = log["captures"]
    def at(name):
        return captures[name]["before"]
    first = at("lateral")["time"]
    start = loc["time"]
    end = at("through" if log.get("nav_only") else "inbound")["time"]
    require(first < start <= at("beam")["time"] < end, "Unexpected localizer timing")
    rows = [s for s in log["trace"] if first <= s["time"] <= end]
    require(rows and all(s["source"] == 0 and s["alt_status"] == 2 and s["vertical_mode"] == 6
                         and not s["glideslope_status"] and s["nav_status"] == (1 if s["time"] < start else 2)
                         and abs(s["pa_ft"]-2000.) <= 55 for s in rows), "NAV changed pitch mode or lost LOC")
    for s in rows:
        check_beam(s)
    if log.get("nav_only"):
        a, b = at("beam"), at("through")
        require(a["hsi_gs"] < -1. and b["hsi_gs"] >= .75 and abs(b["hsi_dots"]) < .45
                and abs(b["fpm"]) < 180. and any(abs(s["hsi_gs"]) <= .1 for s in rows),
                "Did not fly through a live GS in altitude hold")
        return dict(loc_s=start-first, loc_dots=b["hsi_dots"], gs_dots=b["hsi_gs"],
                    level_s=end-start, max_error_ft=max(abs(s["pa_ft"]-2000.) for s in rows))


def check_keys(log):
    expected = [nav.NAV] if log.get("nav_only") or log.get("nav_apr") else []
    if not log.get("nav_only"):
        expected.append(APR)
        if not log.get("interrupt"):
            expected.append(toga.TOGA)
    require([k for k in log["commands"] if k in (APR, nav.NAV, toga.TOGA)] == expected,
            "Unexpected NAV, APR or TO/GA")


def profile_metrics(log, selected):
    """Keep the lever schedule and mode checks separate from outcome measures."""
    first = selected["time"]
    target = {"half": .5, "clean": 0.}[log["profile"]]
    rows = [s for s in log["trace"] if s["time"] >= first and not s["paused"]]
    ramp = [s for s in rows if s["phase"] == "advance"]
    require(95. <= selected["kias"] <= 110. and -740. < selected["fpm"] < -275.
            and abs(first-log["go_time"]) < .01 and abs(log["after"]["handle"]) < .01,
            "Invalid slower entry or restoration")
    require(len(ramp) >= 8 and ramp[0]["time"]-first < .55 and 2. <= ramp[-1]["time"]-first < 2.5
            and abs(ramp[0]["throttle"]-selected["throttle"]) < .01
            and all(0 <= b["time"]-a["time"] < .35
                    and abs(b["throttle"]-profile_power(selected["throttle"], a["time"]-first)) < .012
                    for a, b in zip(ramp, ramp[1:])), "Unexpected power travel")
    require(rows[-1]["time"]-first > 10.5 and
            all(abs(s["flaps"]-target) < .01 and abs(s["handle"]-target) < .01
                and abs(s["mixture"]-selected["mixture"]) < .015
                and not s["warning"] and not s["usp"]
                and s["servos"] and s["flight_director_mode"] == 2
                and s["eis_power_pct"] >= 0 and s["eis_map_inhg"] >= 0
                and (s["time"] <= first+.5 or s["heading_mode"] == s["vertical_mode"] == 10)
                and (s["time"] <= ramp[-1]["time"] or abs(s["throttle"]-.96) < .01)
                for s in rows), "GA reference, coupling or configuration changed")
    out = dict(start_kt=selected["kias"], start_fpm=selected["fpm"], start_deg=selected["pitch"],
               start_kg=selected["kg"], start_map=selected["map_inhg"])
    for key in ("pilot_fpm", "vy"):
        require(rows[0][key] < 0 and rows[-1][key] > 0, "No "+key+" reversal")
        out[key+"_positive_s"] = next(s["time"]-first for s in rows if s[key] > 0)
    return out


def assess(log, folder):
    """Assess the entire trace, including the handoff and paused release."""
    final, first = log["after"], log["initial"]
    station, captures = log["station"], log["captures"]
    names = phases(log)
    require(not log.get("limited") and set(captures) == set(names), "Incomplete LOC/GS exercise")
    require(final["paused"] and not final["flight_director_mode"] and not final["servos"]
            and all(abs(first[k]-final[k]) < .02 for k in
                    ("freq", "crs", "source", "gcu", "throttle", level.HDG, "altitude_dial_ft")),
            "Settings were not restored")
    rows = log["trace"]
    require(all(s["servos"] and s["flight_director_mode"] == 2 and s["ap_disc_events"] == 0
                and not any(s[k] for k in CLEAN) for s in rows), "AP interruption or override")
    require(all(s["time"] <= t["time"] for s, t in zip(rows, rows[1:])), "Out of sequence")
    check_keys(log)
    previous = -1.
    for name in names:
        pair = captures[name]
        image = configured.frame_at(folder, log, name)
        cell = configured.air.ap_pixels(image)
        require(cell["ap"] and not cell["fd"] and max(cell["red"], cell["amber"]) < 12,
                name+" AP indication")
        marks = mode_marks(image)
        check_display(name, marks)
        loss_marks(log, name, marks)
        require(previous < pair["before"]["time"] and pair["after"]["time"] >= pair["before"]["time"],
                name+" capture sequence")
        previous = pair["after"]["time"]
        for s in (pair["before"], pair["after"]):
            require(s["paused"] and s["freq"] == station["channel"], name+" channel")
            if name in ARMED+BEAM:
                check_beam(s)
                require(pair["ident"] == station["ident"] and abs(delta(s["obs"], station["mag"])) < 3.,
                        name+" identity or course")
            state(name, s)
    def at(name):
        return captures[name]["before"]
    loc = next(s for s in rows if s["nav_status"] == 2)
    if log.get("nav_only") or log.get("nav_apr"):
        nav_metrics = nav_path(log, loc)
        if log.get("nav_only"):
            return nav_metrics
    armed = at("lateral" if log.get("nav_apr") else "armed")
    gs = next(s for s in rows if s["glideslope_status"] == 2)
    require(armed["time"] < loc["time"] <= at("localizer")["time"] < gs["time"]
            <= at("glideslope")["time"], "Out-of-order LOC and GS capture")
    require(all(r["nav_status"] == 2 and (r["time"] < gs["time"] or r["glideslope_status"] == 2)
                for r in rows if loc["time"] <= r["time"] <= at("descent")["time"]),
            "Lost beam before decision")
    metrics = dict(loc_s=loc["time"]-armed["time"], gs_s=gs["time"]-loc["time"],
                   loc_dots=at("descent")["hsi_dots"], gs_dots=at("descent")["hsi_gs"])
    if log.get("interrupt"):
        require([k for k in log["commands"] if k == level.slow.VS] ==
                ([level.slow.VS] if log.get("resume_vs") else []), "Unexpected VS selection")
        verify_interruption(log, metrics)
        return metrics
    start = log["go_time"]
    go = [s for s in rows if s["time"] > start]
    coupled = [s for s in go if at("goaround")["time"] <= s["time"] <= at("climb")["time"]]
    require(coupled and all(r["heading_mode"] == r["vertical_mode"] == 10 and not r["nav_status"]
                            and not r["glideslope_status"] and r["altitude_hold_armed"] for r in coupled),
            "Transient guidance change after TO/GA")
    # The host moves the FD bar progressively. Check the selection at
    # the first photograph, the transition, and the final bar separately.
    until = [s for s in go if s["time"] <= at("climb")["time"] and s["vertical_mode"] == 10]
    require(until and until[0]["time"] <= start+.65 and
            until[-1]["time"]-start > 6. and max(s["fd_pitch"] for s in until) < 7.26
            and all(abs(s["target"]-7.) < .01 and abs(s["flight_director_roll_deg"]) < .5
                    for s in until if s["time"] > start+.5)
            and all(b["fd_pitch"] >= a["fd_pitch"]-.12 for a, b in zip(until, until[1:])),
            "Initial or reversed GA reference")
    selected = next(r for r in rows if r["phase"] == "before_go")
    metrics.update(loss_ft=selected["pa_ft"]-min(s["pa_ft"] for s in go),
                   bar_s=next(s for s in until if s["fd_pitch"] >= 6.95)["time"]-start,
                   positive_s=next(s for s in go if s["fpm"] > 0)["time"]-start,
                   climb_fpm=at("climb")["fpm"], peak_rpm=max(s["rpm"] for s in go))
    if log.get("profile"):
        metrics.update(profile_metrics(log, selected))
    if log["capture"]:
        metrics.update(end_ft=at("altitude")["pa_ft"], overshoot=max(s["pa_ft"]-GO_ALT for s in go))
        require(metrics["overshoot"] <= 55, "Go-around altitude overshoot")
    return metrics


def restore(c):
    api, log, first = c.api, c.log, c.initial
    t.pause(api, True, 10)
    verify_aircraft(api, c.args.acf)
    require(api.get_scalar(t.PAUSED) == 1 and not api.get_scalar(REFS["replay"]), "Paused cleanup required")
    # Restore the radio fault before requesting a director change. Still
    # isolate the AP on a failed restoration or an external diagnostic.
    try:
        repair_radio(api, log)
    finally:
        if api.get_scalar(REFS["flight_director_mode"]) or api.get_scalar(REFS["servos"]):
            a.key(api, log, toga.OFF, wait=.32)
    require(not api.get_scalar(REFS["flight_director_mode"]) and not api.get_scalar(REFS["servos"]),
            "Director still active")
    try:
        c.set_power(first["throttle"])
    finally:
        if c.handle:
            c.set_flaps(0.)
    if api.get_scalar(a.HSI) == 0:
        a.key(api, log, nav.GPS, wait=.4)
    for k, expected, tolerance in (("altitude_dial_ft", GO_ALT, .1), ("crs", log["station"]["mag"], 3.),
                                   ("freq", log["station"]["channel"], .1)):
        value = api.get_scalar(REFS[k])
        if abs(value-first[k]) > .01:
            require(abs(value-expected) <= tolerance, k+" changed externally")
            api.set_dataref(REFS[k], first[k])
    if "selected_vs" in log:
        dial = REFS["vvi_dial_fpm"]
        value = api.get_scalar(dial)
        if abs(value-first["vvi_dial_fpm"]) >= .1:
            require(abs(value-log["selected_vs"]) < .1, "Vertical speed changed externally")
            api.set_dataref(dial, first["vvi_dial_fpm"])
    after = log["after"] = a.sample(api, dict(refs=log["refs"], trace=[]), "restored")
    check_radios(after)
    require(after["paused"] and not after["servos"] and not after["flight_director_mode"]
            and abs(after["handle"]-first["handle"]) < .01
            and all(abs(after[k]-first[k]) < .02 for k in ("source", "crs", "freq", "gcu", "throttle",
                                                              "altitude_dial_ft", level.HDG)),
            "Incomplete ILS restoration")


def run(api, args, log):
    api.refresh_catalogs()
    verify_aircraft(api, args.acf)
    api.require_datarefs({*log["refs"].values(), nav.IDENT})
    if args.resume_vs:
        require(level.slow.VS in api.commands, "Missing VS key")
    for cmd in (APR, nav.NAV, nav.VLOC, nav.GPS, toga.TOGA, toga.OFF, toga.POP):
        require(cmd in api.commands, "Missing "+cmd)
    first = log["initial"] = a.sample(api, log, "initial")
    entry.guard_entry(first, args)
    check_radios(first)
    power.verify_faults(first, None)
    a.check_capture(api, args, first)
    require(a.heading_alt(first) and first["paused"] and first["source"] == 2
            and abs(first["handle"]) < .01
            and first["freq"] in range(10800, 11800) and abs(first["fpm"]) < 160
            and abs(first["altitude_dial_ft"]-2000.) < 45. and .45 < first["throttle"] < .95
            and not first["usp_events"] and not first["ap_disc_events"], "Fresh ILS entry required")
    plane = Approach(api, args, log)
    plane.read("ready", True)
    capture.command(api, toga.POP)
    try:
        plane.fly()
    finally:
        try:
            restore(plane)
        finally:
            capture.command(api, toga.POP)
    if args.verify:
        log["metrics"] = assess(log, args.out)
        print("ILS", log["metrics"], flush=True)
        log["status"] = "passed"
    else:
        log["status"] = "limited" if log.get("limited") else "observed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--acf", required=True)
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    ending = parser.add_mutually_exclusive_group()
    ending.add_argument("--nav-only", action="store_true", help="Select NAV and fly across the GS in ALT")
    ending.add_argument("--nav-apr", action="store_true", help="Capture LOC via NAV, then select APR")
    ending.add_argument("--capture", action="store_true", help="Continue through altitude capture after TO/GA")
    ending.add_argument("--profile", choices=("clean", "half"),
                        help="Slower recorded-speed comparison, with fixed two-second power travel")
    ending.add_argument("--interrupt", choices=(*FAULTS, "switch"),
                        help="Observe a single radio failure or a manual GPS selection instead of TO/GA")
    parser.add_argument("--resume-vs", action="store_true",
                        help="Select pilot VS while the missed vertical mode is flashing")
    parser.add_argument("--verify", action="store_true", help="Check mode sequence, captures and cleanup")
    args = parser.parse_args()
    if not t.field_trial(args.acf, 139, first="y") or args.version != 139:
        parser.error("Use the separate 1.39Y or later trial")
    if (args.interrupt or args.nav_only or args.nav_apr) and args.acf.split("/")[-2] < "r139z":
        parser.error("Use 1.39Z or later for approach interruptions")
    if args.profile and not args.acf.split("/")[-2].startswith("u139"):
        parser.error("GA comparisons require a second series trial")
    if args.resume_vs and (args.acf.split("/")[-2] < "u139c" or args.interrupt not in FAULTS):
        parser.error("VS requires an isolated approach failure on a supported trial")
    args.ils = True
    hidden(args)
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, refs=measurements(args.acf), capture=args.capture,
               station=station(args.xplane), resume_vs=args.resume_vs,
               interrupt=args.interrupt, nav_only=args.nav_only, nav_apr=args.nav_apr, profile=args.profile,
               trace=[], commands=[], captures={}, status="incomplete",
               script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"ils.json").open("x", encoding="utf8") as out:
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
