"""Observe airborne air-data and attitude failures on a separate SR20 trial.

Run after trial.py --case cruise --alt 6000 --map 22.3 --wb-route. This
test never flies an axis, selects an AP mode, or attempts to re-engage.
Reload the offshore case between runs. Leave both popups closed on entry.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import time

import adahrs_card as air
import adahrs_pixels
import afcs_card as a
import automatic_card as parked
import backup_card as b
import capture
from lifecycle import verify_aircraft
import sensor_labels as pixels
import trial as t


CASES = ("primary", "secondary", "adc1", "ahrs1", "alternate", "both", "manual")
WARN = ("ap_disc_cause", "ap_disc_events", "ap_disc_age_s", "ap_disc_ack", "ap_disc_pulses",
        "ap_disc_played")
DROPS = ("primary", "alternate", "both", "ahrs1")
PROTECTED = ("source", "heading_dial_deg_mag_pilot", "altitude_dial_ft", "baro", "squawk",
             "xpdr_mode", "gps_id", "backup", "view", "overlay", "menu", "gcu", "mfd_page")
IND = "sim/cockpit2/gauges/indicators/"
REFS = {
    **a.REFS, **air.EXTRA, **parked.EXTRA, **parked.PROTECT,
    **{k: b.REFS[k] for k in (*b.FAULTS, "page1", "eis_fuel_stage", "eis_map_inhg", "eis_power_pct")},
    "ias_override": "sim/operation/override/override_ias", "ias_active": t.MOD+"ias_active",
    "tas_mps": t.REFS["tas_mps"], "standby_speed": IND+"airspeed_kts_stby",
    "gps_solution": t.MOD+"gps_solution", "gps_reversions": t.MOD+"gps_reversions",
    **{k+"_"+side: IND+k+"_"+side for side in ("pilot", "copilot") for k in
       ("altitude_ft", "airspeed_kts", "pitch_AHARS_deg", "heading_AHARS_deg_mag", "roll_AHARS_deg")},
}
CLEAN = (*air.PRISTINE, "oat1", "oat2", "eis_fuel_stage", "menu", "overlay", "gps1_failed",
         "gps2_failed", "approach_status", "glideslope_status", "gps_seq")
SELECTED = air.MONITORS[:4]


def guard(s, version, *, alerts=False):
    # The pilot IAS gauge itself is under test. Check the independently
    # powered standby instrument and true speed in addition to the model.
    a.guard(dict(s, kias=s["standby_speed"] if s["adc1"] == 6 else s["kias"]), version)
    b.require(105 < s["standby_speed"] < 157 and 60 < s["tas_mps"] < 88
              and s["standby_showing"] and not s["standby_failed"]
              and abs(s["latitude"]-32) < 1 and abs(s["longitude"]+121) < 1
              and s["gps_solution"] == 3 and s["gps_id"] in ("", "KLAX")
              and s["page1"] == "PFD - PFD" and s["pfd_overlay"] == int(alerts)
              and (not alerts or s.get("cas_window") == 1)
              and not s["external"], "Outside dedicated instrument test")


def aligned(s):
    return min(s["spin"][:2]) >= .97 and not any(s["gyro_flag"][:2]) and not s["sensor_compare"]


def shot_checks(frame, selected, opened, external, menu):
    i, j = selected
    lost_air = bool(opened[i-1] or "adc"+str(i) in external)
    lost_att = bool(opened[j-1] or "ahrs"+str(j) in external)
    errors = pixels.check(frame, selected, bool(any(opened) or "adc1" in external),
                          bool(any(opened) or "ahrs1" in external))
    errors += pixels.temperature(frame, lost_air)
    if menu:
        lost = ("A" if lost_air else "")+("T" if lost_att else "")
        errors += adahrs_pixels.measure("airborne", frame, (i, j, lost))
    return errors


def ap_pixels(frame):
    """Measure the native AP cell without including the GPS or ALT fields."""
    area = frame.crop((527, 93, 553, 112))
    bins = area.getcolors(area.width * area.height)
    def pixels(test):
        return sum(n for n, rgb in bins if test(*rgb))
    # The same cell also carries green FD with the servos off. The F has
    # a full-height left edge, D has a lower bowl and A has a right leg.
    green = lambda r, g, b: g > 130 and g > r*1.6 and g > b*1.4
    def stroke(box):
        return sum(n for n, rgb in frame.crop(box).getcolors(200) if green(*rgb))
    stem = stroke((527, 95, 530, 101))
    bowl = stroke((546, 104, 552, 109))
    leg = stroke((537, 104, 540, 109))
    return dict(red=pixels(lambda r, g, b: r > 151 and g < 94 and b < 94),
                white=pixels(lambda r, g, b: min(r, g, b) > 207),
                amber=pixels(lambda r, g, b: min(r, g) > 152 and b < 82),
                green=pixels(green), fd=min(stem, bowl) >= 10 and leg < 4,
                ap=max(stem, bowl) < 4 and leg >= 9)


def verify_ap(label, item, case, start, *, moving=False):
    p = item["ap_pixels"]
    def check(ok, why):
        b.require(ok, f"{label} {why}, pixels {p}")
    prior = label in ("healthy", "original", "preselected")
    dropped = case in DROPS and not prior
    manual = case == "manual" and not prior
    acknowledged = label in ("acknowledged", "healthy_again", "verify", "restored")
    warning = dropped and not acknowledged
    cause = 2 if case == "ahrs1" else 3
    for s in (item["before"], item["after"]):
        check(s["ap_disc_events"] == start["ap_disc_events"] + int(dropped), "disconnect count")
        check(s["ap_disc_ack"] == start["ap_disc_ack"] + int(dropped and acknowledged),
              "acknowledgement count")
        check(s["ap_disc_cause"] == (cause if warning else 0), "disconnect cause")
        if dropped or manual:
            check(not s["servos"], "unexpected servo engagement")
            if dropped:
                check(not s["flight_director_mode"], "FD left on after loss of attitude")
        else:
            check(s["servos"] and s["flight_director_mode"] == 2 and s["heading_mode"] == 1,
                  "lost heading hold")
            if case == "adc1" and not prior:
                recovered = moving and label in ("verify", "restored", "healthy_again")
                if recovered:
                    check(s["adc1"] == 0 and s["vertical_mode"] in (3, 6), "invalid recovery")
                else:
                    check(s["vertical_mode"] == 3, "ADC loss did not revert ALT to PIT")
            else:
                check(a.heading_alt(s), "lost altitude hold")
    if warning:
        check(min(p["red"], p["white"]) > 32 and max(p["white"], p["red"]) > 220
              and p["green"] < 15 and p["amber"] < 12, "missing red/white AP")
        if label in ("red_phase", "white_phase") or label.startswith("late_"):
            if label in ("red_phase", "white_phase"):
                check((p["red"] > p["white"]) == (label == "red_phase"), "wrong flash phase")
            check(all(item[t]["ap_disc_age_s"] > 5.1 and not item[t]["autopilot_disconnect"]
                      for t in ("before", "after")), "warning not demonstrated after native disconnect")
    elif manual:
        check(p["red"] < 12 and not p["ap"] and (p["green"] < 12 or p["fd"]),
              "manual AP warning")
        if label == "healthy_again":
            check(p["fd"] and p["amber"] < 12 and item["after"]["flight_director_mode"] == 1,
                  "native FD did not return")
    elif dropped:
        check(p["red"] < 12 and p["green"] < 12 and p["amber"] < 12 and p["white"] < 45,
              "stale AP label")
    else:
        check(p["red"] < 12 and p["ap"] and p["green"] > 54 and p["amber"] < 12, "native AP obscured")


def check_recapture(log):
    """Check the moving-entry ADC 1 flight separately from settled PIT hold."""
    target = log["initial"]["altitude_dial_ft"]
    c = log["captures"]
    failed = c["loss"]["before"]
    require = b.require
    require(log["case"] == "adc1" and target == 6000 and failed["adc1"] == 6
            and 0.5 < failed["altitude_ft_pilot"]-target < 8 and -55 < failed["fpm"] < -5,
            "Need the descending ADC 1 entry close to the armed altitude")
    allowed = {b.d.PFD, *(b.key(b.PILOT, k) for k in (3, 4, 11))}
    require(set(log["commands"]) <= allowed, "Unexpected command during ADC 1 recovery")
    armed, repaired, captured = set(), False, None
    for s in log["trace"]:
        require(s["servos"] == 1 and s["flight_director_mode"] == 2 and s["heading_mode"] == 1
                and s["altitude_dial_ft"] == target and s["altitude_hold_ft"] == target
                and s["adc2"] == 0 and s["adc1"] in (0, 6), "Lost engagement, target or ADC")
        if s["adc1"] == 6:
            require(not repaired, "Failure recurred after repair")
            require(s["phase"] not in ("repair", "verify_before", "restored_before", "paused"),
                    "Failure during repair")
            armed.add(s["adc_source"])
        elif not armed:
            continue
        else:
            require(armed == {1, 2}, "Missing either failed ADC 1 or alternate display selection")
            repaired = True
        if repaired and s["vertical_mode"] == 6:
            require(s["alt_status"] == 2 and not s["altitude_hold_armed"]
                    and abs(s["altitude_ft_pilot"]-target) <= 4, "Spurious ALT recapture")
            if captured is None:
                captured = s
        else:
            require(captured is None and s["vertical_mode"] == 3 and s["pitch_status"] == 2
                    and s["altitude_hold_armed"] and s["alt_status"] == 1, "Lost PIT or ALTS")
    require(captured and c["healthy_again"]["before"]["vertical_mode"] == 6, "No confirmed capture")
    return dict(target=target, captured=captured["altitude_ft_pilot"], fpm=captured["fpm"],
                adc=captured["adc_source"], time=captured["time"])


def validate_flight(log):
    case = log["case"]
    start, end = log["initial"], log["after"]
    c = log["captures"]
    for label, item in c.items():
        verify_ap(label, item, case, start, moving=log.get("moving", False))
    if log.get("moving"):
        log["recapture"] = check_recapture(log)
    loss = c["loss"]["before"]
    healthy = c["healthy"]["after"]
    # Compare the same settled flight seconds apart, prior to any large
    # bank after AP disconnect. Catch a step to uncorrected IAS.
    for k in ("standby_speed", "airspeed_kts_pilot", "airspeed_kts_copilot"):
        if (k == "airspeed_kts_pilot" and loss["adc1"]) or (k == "airspeed_kts_copilot" and loss["adc2"]):
            continue
        b.require(abs(loss[k]-healthy[k]) < .65, "Unexpected healthy IAS change "+k)
    b.require(all(s["ias_override"] == s["ias_active"] == 1 for s in (loss, healthy)),
              "IAS correction released")
    if case in DROPS:
        late = [item["ap_pixels"] for name, item in c.items()
                if name in ("white_phase", "red_phase") or name.startswith("late_")]
        b.require({p["red"] > p["white"] for p in late} == {True, False}
                  and "acknowledged" in c, "No paired red and white warning captures")
        b.require(c["acknowledged"]["after"]["ap_disc_pulses"] == end["ap_disc_pulses"]
                  > start["ap_disc_pulses"], "Wrong warning continuation")
        b.require(not end["servos"] and not end["disc_held"], "Uncommanded engagement or held switch")
    else:
        b.require(all(s["ap_disc_events"] == start["ap_disc_events"] and not s["ap_disc_cause"]
                      and s["ap_disc_pulses"] == start["ap_disc_pulses"] for s in log["trace"]),
                  "False automatic AP warning")
    if case == "manual":
        b.require(any(c[x]["ap_pixels"]["amber"] > 260 for x in ("loss", "native")),
                  "No native manual indication")


@contextmanager
def separated_target(flight):
    """Leave ALT holding 6000, put ALTS out of reach for ADC mode probes.

    Restore only this test's exact preselection, and only on its paused
    aircraft. Never restore a mode. A separate test keeps ALTS at 6000.
    """
    api, args, log = flight.api, flight.args, flight.log
    s = log["entry"] = flight.read("check_offset", paused=True)
    dial = flight.refs["altitude_dial_ft"]
    original, test = s["altitude_dial_ft"], 7000.
    b.require(args.case == "adc1" and not log.get("moving") and a.heading_alt(s)
              and original == s["altitude_hold_ft"] == 6000. and abs(s["pa_ft"]-6000.) < 80.
              and not any(s[k] for k in CLEAN) and all(s[k] == 1 for k in SELECTED),
              "Expect a fresh ADC 1 HDG/ALT 6000 entry")
    try:
        api.set_dataref(dial, test)
        b.require(api.get_scalar(dial) == test, "Altitude preselection not accepted")
        yield
    finally:
        verify_aircraft(api, args.acf)
        b.require(api.get_scalar(t.PAUSED) and not api.get_scalar(flight.refs["replay"]),
                  "Not in paused test session")
        if api.get_scalar(dial) == test:
            api.set_dataref(dial, original)
        log["restored_dial"] = api.get_scalar(dial)
        b.require(log["restored_dial"] == original, "Preselection externally changed")


class Flight:
    def __init__(self, api, args, log):
        self.api, self.args, self.log = api, args, log
        self.before = None
        self.menu = False
        self.opened = [0, 0]
        self.external = ()
        self.refs = log["refs"] = REFS.copy()
        api.refresh_catalogs()
        verify_aircraft(api, args.acf)
        if args.verify:
            self.refs.update({k: t.MOD+k for k in WARN})
            self.refs["disc_held"] = t.MOD+"disconnect_held"
            b.require(a.YOKE_DISCONNECT in api.commands, "No acknowledgement command")
        api.require_datarefs(set(self.refs.values()))
        for cmd in (*(b.key(b.PILOT, i) for i in (3, 4, 6, 7, 11)), *(t.MOD+k for k in air.BREAKER)):
            b.require(cmd in api.commands, "Missing command "+cmd)

    def command(self, cmd, delay=.35):
        a.key(self.api, self.log, cmd, duration=.2, wait=delay)

    def read(self, phase, paused=False, *, alerts=False):
        raw = self.api.get_batch(set(self.refs.values()))
        s = {k: v[0] if isinstance(v, list) and k not in ("gps_id", "backup", "spin",
             "gyro_flag", "page1") else v for k, name in self.refs.items() for v in (raw[name],)}
        s.update(phase=phase, gps_id=a.wb.nav_id(raw), page1=b.display_text(s["page1"]))
        self.log["trace"].append(s)
        guard(s, self.args.version, alerts=alerts)
        b.require(bool(s["paused"]) == paused and (paused or s["active"]), "Unexpected pause or suspension")
        if self.before:
            b.require(all(s[k] == self.before[k] for k in (*PROTECTED, "gps_reversions")),
                      phase+" changed a protected selection")
        return s

    def wait(self, label, seconds, condition=None):
        end = time.monotonic()+8+3*seconds
        start = self.read(label)["time"]
        count = 0
        while time.monotonic() < end:
            s = self.read(label)
            count = count+1 if condition and condition(s) else 0
            if count >= 2 or (not condition and s["time"]-start >= seconds):
                return s
            if s["time"]-start >= seconds:
                break
            time.sleep(.09)
        raise TimeoutError(label)

    def key(self, n):
        self.command(b.key(b.PILOT, n))

    def shot(self, name, expected, timed=None):
        s = timed if timed is not None else self.wait(name+"_before", .35)
        capture.screenshot(self.api, self.args.xplane/"Output"/"screenshots", self.args.out, name,
                           self.log, paused=False)
        after = self.read(name+"_after")
        frame = pixels.frame_at(self.args.out, self.log, name)
        item = self.log["captures"][name]
        item.update(before=s, after=after, selected=expected, opened=self.opened.copy(),
                    external=self.external, menu=self.menu)
        if self.menu:
            b.require(pixels.highlights(frame) == expected, name+" wrong native sensor row")
        for r in (s, after):
            b.require(tuple(r[k] for k in SELECTED) == (*expected, 1, 1), name+" source readback")
            row = dict(r, pilot_overlay=r["pfd_overlay"], mode=r["mfd_page"])
            b.require(not air.check(row, tuple(self.opened), self.external), name+" sensor readback")
        item["errors"] = shot_checks(frame, expected, self.opened, self.external, self.menu)
        if self.args.verify:
            item["ap_pixels"] = ap_pixels(frame)
            verify_ap(name, item, self.args.case, self.before, moving=self.log.get("moving", False))
        print(name, "AP,FD,lat,vert,disconnect", *(s[k] for k in ("servos", "flight_director_mode",
              "heading_mode", "vertical_mode", "disconnect_light")), "issues", item["errors"], flush=True)

    @contextmanager
    def row(self, label, expected):
        self.key(3)
        self.menu = True
        try:
            self.shot(label, expected)
            yield
        finally:
            self.key(11)
            self.menu = False

    @contextmanager
    def fault(self, case):
        if case == "manual":
            self.command(a.YOKE_DISCONNECT, .15)
            yield
        elif case in ("adc1", "ahrs1"):
            name = self.refs[case]
            b.require(self.api.get_scalar(name) == 0, "Pre-existing failure")
            self.external = (case,)
            try:
                self.api.set_dataref(name, 6)
                self.wait("lost_"+case, 3, lambda s: s[case] == 6)
                yield
            finally:
                if self.api.get_scalar(name) == 6:
                    self.api.set_dataref(name, 0)
                self.external = ()
        else:
            i = int(case == "secondary")
            with air.pull(self, i):
                self.opened[i] = 1
                try:
                    yield
                finally:
                    self.opened[i] = 0


    def warning(self, selected):
        # X-Plane renders after the request, and PNG completion can take
        # over one cycle. Classify the actual frames. Retain every request,
        # including repeats, and require both phases after the native tone.
        phases = set()
        for i in range(4):
            target = .5 if True in phases else 0
            start = time.monotonic()
            while time.monotonic()-start < 8:
                timing = self.read("wait_phase")
                age = timing["ap_disc_age_s"]
                if (not timing["autopilot_disconnect"] and age > 5.1
                        and (age-target+.10) % 1 < .19):
                    break
                time.sleep(.012)
            else:
                raise RuntimeError("No sustained AP warning")
            label = f"late_{i+1}"
            self.shot(label, selected, timed=timing)
            color = self.log["captures"][label]["ap_pixels"]
            phases.add(color["red"] > color["white"])
            if len(phases) == 2:
                break
        b.require(len(phases) == 2, "Only one disconnect color after the native tone")
        self.command(a.YOKE_DISCONNECT, .32)
        self.shot("acknowledged", selected)

    def run(self):
        api, args, log = self.api, self.args, self.log
        s = self.before = log["initial"] = self.read("initial", paused=True)
        a.check_capture(api, args, s)
        b.require(a.heading_alt(s) and s["source"] == 2 and
                  (not s["gps_id"] or (s["gps_has_dme"] and 70 < s["gps_nm"] < 200))
                  and abs(s["pa_ft"]-6000) < 80
                  and abs(s["bank"]) < 3 and abs(s["fpm"]) < 250 and not any(s[k] for k in CLEAN)
                  and all(s[k] == 1 for k in SELECTED), "Requires the paused offshore HDG/ALT case")
        if args.verify:
            b.require(not s["ap_disc_cause"] and not s["disc_held"], "Pre-existing disconnect")
        primary = (1, 1)
        alternate = (2, 2)
        automatic = args.case in ("primary", "both")
        selected = (1, 2) if automatic else (alternate if args.case == "alternate" else primary)
        try:
            t.pause(api, False, 8)
            self.wait("aligned", 45, aligned)
            self.command(b.d.PFD, .7)
            try:
                self.shot("healthy", primary)
                if args.case == "alternate":
                    with self.row("original", primary):
                        self.key(4)
                        self.key(7)
                        self.shot("preselected", selected)
                ready = self.wait("ready", 1.4)
                b.require(aligned(ready) and a.heading_alt(ready), "Unstable baseline")
                with self.fault(args.case):
                    self.shot("loss", selected)
                    if args.case == "both":
                        with self.fault("secondary"):
                            self.shot("both_failed", selected)
                        # The two gyro spin-up periods can take longer than
                        # an unpiloted bank stays in the observation envelope.
                        # Restore both feeds before checking alignment.
                    else:
                        with self.row("native", selected):
                            if args.case in ("primary", "adc1", "ahrs1"):
                                if args.case == "ahrs1":
                                    self.key(7)
                                    selected = (1, 2)
                                else:
                                    self.key(4)
                                    selected = (2, selected[1])
                                self.shot("reselected", selected)
                # The gauge flags and the gyro spin-up are independent. Once
                # the input feed returns, verify the AP latch and acknowledge
                # it even if the gyro has not finished aligning.
                self.wait("repair", 5, lambda r: not any(r[k] for k in CLEAN))
                if args.verify and args.case in DROPS:
                    self.warning(selected)
                if selected != primary:
                    with self.row("verify", selected):
                        self.wait("alignment", 48, aligned)
                        if selected[0] == 2:
                            self.key(3)
                        if selected[1] == 2:
                            self.key(6)
                        self.shot("restored", primary)
                else:
                    self.wait("alignment", 48, aligned)
                if args.case == "manual":
                    early = log["captures"]["loss"]["before"]["time"]
                    self.wait("wait_fd", 8, lambda r: not r["autopilot_disconnect"] and r["time"]-early > 5.4)
                self.shot("healthy_again", primary)
            finally:
                self.command(b.d.PFD)
        finally:
            t.pause(api, True, 8)
            after = log["after"] = self.read("paused", paused=True)
            b.require(not any(after[k] for k in CLEAN), "Flight instrument restoration incomplete")
        b.require(after["ahrs_auto"] == s["ahrs_auto"] + int(automatic)
                  and all(after[k] == 1 for k in SELECTED), "Unexpected transfers or sources")
        errors = {name: item["errors"] for name, item in log["captures"].items() if item["errors"]}
        b.require(not errors, "Screen discrepancies "+str(errors))
        if args.verify:
            validate_flight(log)
        log["status"] = "passed" if args.verify else "observations_only"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--acf", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--version", type=int, required=True, choices=(139,))
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--case", choices=CASES, required=True)
    p.add_argument("--verify", action="store_true", help="Check AP warning and healthy IAS on 1.39K or later")
    p.add_argument("--moving", action="store_true", help="Check near-target recapture on ADC 1 repair")
    p.add_argument("--offset", action="store_true", help="Arm 7000 to exclude automatic ALT recapture")
    args = p.parse_args()
    if args.offset and (args.moving or args.case != "adc1" or not args.verify):
        p.error("--offset requires --case adc1 --verify without --moving")
    if args.moving and (args.case != "adc1" or not args.verify):
        p.error("Use --moving only with --case adc1 --verify")
    if not t.field_trial(args.acf, 139):
        p.error("Use a dedicated systems trial")
    if args.case == "manual" and not args.verify:
        p.error("Manual disconnect needs --verify")
    args.out.mkdir(parents=True, exist_ok=False)
    log = dict(version=args.version, acf=args.acf, case=args.case, verify=args.verify, moving=args.moving,
               status="incomplete", trace=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"air.json").open("x", encoding="utf8") as out:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                flight = Flight(api, args, log)
                if args.offset:
                    from afcs_esp import hidden
                    hidden(args)
                    with separated_target(flight):
                        flight.run()
                else:
                    flight.run()
        except Exception as exc:
            log.update(status="failed", error=repr(exc))
            raise
        finally:
            json.dump(log, out, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
