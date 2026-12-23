"""Exercise the two G1000 key rows after display reversion.

Run only on a disposable Field trial in a hidden harness session after
idle.py. Requires an instrumented systems build with independent backup menus.
"""
from argparse import ArgumentParser
from contextlib import contextmanager
from pathlib import Path
import base64
import hashlib
import json
import math
import time

import capture
import cas_card
import display_card as d
import lifecycle
import trial as t

KG_PER_GAL = 6.0/2.20462262
PILOT, MULTI = 1, 3
NAMES = {PILOT: "pfd", MULTI: "mfd"}
POPUP = {PILOT: d.PFD, MULTI: d.MFD}
REFS = dict(d.REFS,
            page1="sim/cockpit/g1000/g1000_n1_page",
            page2="sim/cockpit/g1000/g1000_n2_page",
            initial="sim/cockpit2/fuel/fuel_totalizer_init_kg",
            used="sim/cockpit2/fuel/fuel_totalizer_sum_kg",
            tanks="sim/flightmodel/weight/m_fuel",
            cas_window=t.MOD+"cas_window",
            cas_unacked=t.MOD+"cas_unacked",
            cas_softkey=t.MOD+"cas_softkey",
            adc1="sim/operation/failures/rel_adc_comp",
            adc2="sim/operation/failures/rel_adc_comp_2")
REFS.update({k: t.MOD+k for k in ("eis_used_gal", "eis_remaining_gal", "eis_dest_gal", "eis_backup_pfd",
                                 "eis_backup_mfd", "eis_power_pct", "eis_map_inhg", "eis_oil_psi",
                                 "fuel_endurance_hr", "fuel_economy", "fuel_range_nm", "cas_practice",
                                 "cas_cursor")})
FAULTS = (*d.FAULTS, "adc1", "adc2", "cas_practice")
MESSAGE_FAULTS = {k: "sim/operation/failures/rel_"+v for k, v in
                  dict(gps1="gps", gps2="gps2", gia1="g_gia1", gia2="g_gia2", xpdr="xpndr",
                       com1="com1", com2="com2").items()}


def key(unit, code):
    return f"sim/GPS/g1000n{unit}_" + ("softkey"+str(code) if type(code) is int else code)


def display_text(raw):
    buf = base64.b64decode(raw) if isinstance(raw, str) else bytes(raw)
    return buf.partition(b"\0")[0].decode("ascii", "replace")


def require(ok, what):
    if not ok:
        raise RuntimeError(what)


class Displays:
    def __init__(self, api, args, log):
        self.api, self.args, self.log = api, args, log
        self.refs = REFS.copy()
        if args.messages:
            self.refs.update(MESSAGE_FAULTS)
            self.refs.update({k: t.MOD+k for k in (
                "cas_chimes", "cas_window_mfd", "cas_window_pfd", "cas_line_0",
                "cas_cursor_pfd", "cas_cursor_mfd", "cas_message_active", "cas_message_pending",
                "cas_message_cleared", "gps_sources", "gps_solution")})
        api.refresh_catalogs()
        lifecycle.verify_aircraft(api, args.acf)
        api.require_datarefs(self.refs.values())
        for cmd in (capture.SHOT, d.BACKUP, d.MFD, d.PFD, d.ENTER,
                    *(key(u, i) for u in NAMES for i in (*range(1, 13), "clr", "fms_inner_up", "fms_outer_down"))):
            require(cmd in api.commands, "No command for " + cmd)

    def read(self, label):
        raw = self.api.get_batch(self.refs.values())
        def extract(k, v):
            if k in ("page1", "page2"):
                return display_text(v)
            return v[:3] if isinstance(v, list) else v

        s = {k: extract(k, raw[r]) for k, r in self.refs.items()}
        s["label"] = label
        self.log["observations"].append(s)
        require(s["version"] == self.args.version and s["enabled"] and s["eis_selected"]
                and s["eis_registered"] and s["running"][0] == 1
                and 0 <= s["speed"] < .25 and s["contact"] == [1, 1, 1],
                label + " needs the stationary running trial with both overlays registered")
        return s

    def command(self, cmd, delay=.5):
        self.log["commands"].append(cmd)
        self.api.command(cmd, .2)
        time.sleep(delay)

    def wait(self, label, predicate, limit=10):
        deadline = time.monotonic() + limit
        while True:
            s = self.read(label)
            if predicate(s):
                return s
            require(time.monotonic() < deadline, f"{label} timed out. Last state {s}")
            time.sleep(.3)

    def normal(self):
        answered = False

        def ready(s):
            nonlocal answered
            if s["overlay"] == -1 and not answered:
                self.command(d.ENTER)
                answered = True
            return (s["backup"] == [0, 0] and s["mode"] == s["overlay"] == s["pilot_overlay"] == 0
                    and not any(s[k] for k in FAULTS))

        return self.wait("normal", ready, 45)

    @contextmanager
    def window(self, unit):
        self.command(POPUP[unit], .9)
        try:
            yield
        finally:
            self.command(POPUP[unit])

    @contextmanager
    def backup(self):
        require(self.read("before_backup")["backup"] == [0, 0], "Already in backup")
        try:
            self.command(d.BACKUP)
            self.wait("dual_backup", lambda s: s["backup"] == [1, 1])
            yield
        finally:
            if self.api.get_raw(self.refs["backup"]) != [0, 0]:
                self.command(d.BACKUP)
            self.normal()

    def shot(self, label):
        s = self.read(label)
        print(label, s["backup"], s["mode"], s["pilot_overlay"], s["overlay"],
              s["page1"], s["page2"], flush=True)
        capture.screenshot(self.api, self.args.xplane/"Output"/"screenshots",
                           self.args.out, label, self.log, paused=False)
        return s

    @contextmanager
    def failure(self, field):
        ref = self.refs[field]
        require(self.api.get_scalar(ref) == 0, f"Pre-existing failure for {field}")
        try:
            self.api.set_dataref(ref, 6)
            self.wait(field+"_failed", lambda s: s[field] == 6)
            if field in ("mfd", "pfd"):
                self.wait("automatic_reversion", lambda s: s["backup"] == [1, 1])
            yield
        finally:
            self.api.set_dataref(ref, 0)
            self.wait(field+"_restored", lambda s: s[field] == 0)

    def row(self, unit, code, expected, label, shot=False):
        self.command(key(unit, code), .55 if shot else .2)
        s = self.shot(label) if shot else self.read(label)
        require([s["eis_backup_pfd"], s["eis_backup_mfd"]] == expected
                and s["backup"] == [1, 1] and s["mode"] == 0
                and "ENGINE" not in (s["page1"], s["page2"]),
                f"{label} incorrect key routing, expected {expected}")
        return s

    def keys(self):
        with self.backup():
            with self.window(PILOT):
                self.shot("pfd_normal")
                self.row(PILOT, 1, [1, 0], "pfd_engine", True)
                self.row(PILOT, 2, [2, 0], "pfd_system", True)
                for code in range(3, 11):
                    self.row(PILOT, code, [2, 0], f"pfd_blank_{code}")
                self.row(MULTI, 1, [2, 1], "both")
                self.row(PILOT, 1, [1, 1], "pfd_engine_again", True)
                self.row(PILOT, 2, [2, 1], "both_again")
                self.row(PILOT, 11, [0, 1], "pfd_back", True)
            with self.window(MULTI):
                self.shot("mfd_engine")
                self.row(MULTI, 2, [0, 2], "mfd_system", True)
                for code in range(3, 11):
                    self.row(MULTI, code, [0, 2], f"mfd_blank_{code}")
                self.row(MULTI, 11, [0, 0], "mfd_back", True)
                self.row(MULTI, 1, [0, 1], "mfd_reopen")
                self.row(MULTI, 2, [0, 2], "mfd_exit_system")
        self.wait("exit_clears", lambda s: s["eis_backup_mfd"] == s["eis_backup_pfd"] == 0)

    def compare(self, unit, actual, parent, *, same=True):
        """Check visible native labels independently of our menu datarefs."""
        from io import BytesIO
        from PIL import Image

        def labels(name):
            data = (self.args.out/(name+".png")).read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            require(digest == self.log["captures"][name]["sha256"], "Changed screenshot")
            with Image.open(BytesIO(data)) as im:
                require(im.size == (1296, 759), "Requires calibrated English G1000 popup size")
                # Exclude key 12, which can flash an unrelated CAS warning.
                x = 168 if unit == PILOT else 184
                line = bytes(value for j in range(664, 679) for i in range(x, x+845)
                             for value in im.getpixel((i, j))[:3])
                require(max(line)-min(line) >= 110, "Blank softkey row")
                return hashlib.sha256(line).hexdigest()

        row, other = labels(actual), labels(parent)
        self.log.setdefault("rows", []).append(dict(actual=actual, reference=parent,
                                                    same=same, observed=row, expected=other))
        require((row == other) == same, f"Native labels disagree at {actual}, reference {parent}")

    def probe_engine(self, unit, name, top):
        self.row(unit, 1, [int(k == unit) for k in NAMES], name+"_engine", True)
        self.compare(unit, name+"_engine", top, same=False)
        self.row(unit, 11, [0, 0], name+"_back", True)
        self.compare(unit, name+"_back", top)

    def menus(self):
        """Check escape paths from native keys on both combined displays."""
        with self.backup():
            for unit, display in NAMES.items():
                with self.window(unit):
                    self.shot(display+"_top")
                    for code, menu in ((2, "inset"), (3, "sensor"), (4, "pfd"), (8, "xpdr")):
                        label = display+"_"+menu
                        self.row(unit, code, [0, 0], label, True)
                        self.row(unit, 11, [0, 0], label+"_back", True)
                        self.compare(unit, label, display+"_top", same=False)
                        self.compare(unit, label+"_back", display+"_top")
                        self.probe_engine(unit, label+"_check", display+"_top")
                    # Native submenus can hide the X1000 Engine key. Wait
                    # on the simulator clock before examining the timeout.
                    label = display+"_waiting"
                    s = self.row(unit, 4, [0, 0], label)
                    self.wait(label, lambda r: r["seconds"]-s["seconds"] >= 15, 30)
                    self.shot(display+"_after_15s")
                    self.command(key(unit, "clr"))
                    self.shot(display+"_clr")
                    self.compare(unit, display+"_after_15s", display+"_pfd")
                    self.compare(unit, display+"_clr", display+"_pfd")
                    self.row(unit, 1, [0, 0], label+"_syn", True)
                    self.compare(unit, label+"_syn", display+"_pfd", same=False)
                    self.row(unit, 11, [0, 0], label+"_up", True)
                    self.compare(unit, label+"_up", display+"_pfd")
                    self.row(unit, 11, [0, 0], label+"_top", True)
                    self.compare(unit, label+"_top", display+"_top")
                    self.probe_engine(unit, label, display+"_top")

    def digits(self):
        """Use only the existing simulated 1200 code. Never change mode or IDENT."""
        readback = "sim/cockpit2/radios/actuators/transponder_code"
        mode = "sim/cockpit2/radios/actuators/transponder_mode"
        self.api.require_datarefs([readback, mode])
        original = self.api.get_batch([readback, mode])
        require(original[readback] == 1200, "Requires original simulated code 1200")
        self.log["xpdr_start"] = original
        with self.backup():
            for unit, name in NAMES.items():
                with self.window(unit):
                    self.shot(name+"_root")
                    self.row(unit, 8, [0, 0], name+"_xpdr", True)
                    self.row(unit, 8, [0, 0], name+"_code", True)
                    for i, code in enumerate((2, 3, 1, 1), start=1):
                        self.row(unit, code, [0, 0], name+"_digit"+str(i), True)
                    self.shot(name+"_end")
                    self.compare(unit, name+"_digit3", name+"_code")
                    self.compare(unit, name+"_end", name+"_root")
                    self.probe_engine(unit, name+"_after", name+"_root")
        self.log["xpdr_end"] = self.api.get_batch([readback, mode])
        require(original == self.log["xpdr_end"], "XPDR changed")

    def timeout(self):
        """Observe native XPDR entry and map exit, leaving all digits alone."""
        with self.backup():
            for unit, name in NAMES.items():
                with self.window(unit):
                    self.shot(name+"_root")
                    self.row(unit, 8, [0, 0], name+"_xpdr", True)
                    s = self.row(unit, 8, [0, 0], name+"_code", True)
                    self.wait(name+"_await", lambda r: r["seconds"]-s["seconds"] >= 15, 30)
                    self.shot(name+"_timeout")
                    self.row(unit, 11, [0, 0], name+"_up", True)
                    self.row(unit, 11, [0, 0], name+"_top", True)
                    self.row(unit, 2, [0, 0], name+"_inset", True)
                    self.row(unit, 1, [0, 0], name+"_off", True)
                    self.compare(unit, name+"_timeout", name+"_code")
                    self.compare(unit, name+"_up", name+"_xpdr")
                    self.compare(unit, name+"_off", name+"_root")
                    self.probe_engine(unit, name+"_after", name+"_root")
                    self.row(unit, 2, [0, 0], name+"_reopen", True)
                    self.row(unit, 11, [0, 0], name+"_back", True)

    def carry(self):
        """Follow the native PFD key rows when backup mode comes and goes."""
        with self.window(PILOT):
            self.shot("normal_start")
            self.command(key(PILOT, 4))
            self.shot("normal_display")
            with self.backup():
                self.shot("pilot_entry")
                self.compare(PILOT, "pilot_entry", "normal_display")
                self.row(PILOT, 1, [0, 0], "pilot_syn", True)
                self.compare(PILOT, "pilot_syn", "normal_display", same=False)
                self.row(PILOT, 11, [0, 0], "pilot_up", True)
                self.compare(PILOT, "pilot_up", "normal_display")
                self.shot("pilot_before_exit")
            self.shot("normal_return")
            self.command(key(PILOT, 11))
            self.shot("normal_top")
            with self.backup():
                self.shot("pilot_entry2")
                self.command(key(PILOT, 4))
                self.shot("pilot_display")
            self.shot("normal_after_backup")
            with self.backup():
                self.shot("pilot_reentry")
                self.command(key(PILOT, 11))
                self.shot("pilot_root")
                self.compare(PILOT, "normal_after_backup", "normal_display")
                self.compare(PILOT, "pilot_reentry", "pilot_display")
                self.compare(PILOT, "pilot_root", "pilot_entry2")
                self.probe_engine(PILOT, "pilot_return", "pilot_root")
        with self.window(MULTI):
            self.shot("multi_start")
            with self.backup():
                self.shot("multi_entry")
                self.command(key(MULTI, 4))
                self.shot("multi_display")
                self.command(key(MULTI, 3))
                self.shot("multi_wind")
            self.shot("multi_map")
            with self.backup():
                self.shot("multi_reentry")
                self.command(key(MULTI, 11))
                self.shot("multi_step")
                self.compare(MULTI, "multi_wind", "multi_display", same=False)
                self.compare(MULTI, "multi_reentry", "multi_wind")
                self.compare(MULTI, "multi_step", "multi_display")
                self.row(MULTI, 1, [0, 0], "multi_syn", True)
                self.compare(MULTI, "multi_syn", "multi_display", same=False)
                self.row(MULTI, 11, [0, 0], "multi_up", True)
                self.compare(MULTI, "multi_up", "multi_display")
                self.command(key(MULTI, 11))
                self.shot("multi_root")
                self.compare(MULTI, "multi_root", "multi_entry")
                self.probe_engine(MULTI, "multi_return", "multi_root")

    def nested(self):
        """Exercise subordinate PFD and transponder rows without changing any settings."""
        for unit, display in NAMES.items():
            with self.backup(), self.window(unit):
                self.shot(display+"_start")
                for code, child, label in ((4, 3, "wind"), (4, 9, "units"),
                                           (4, 1, "syn"), (8, 8, "code")):
                    name = display+"_"+label
                    self.row(unit, code, [0, 0], name+"_parent", True)
                    self.row(unit, child, [0, 0], name, True)
                    self.row(unit, 11, [0, 0], name+"_up", True)
                    self.compare(unit, name, name+"_parent", same=False)
                    self.compare(unit, name+"_up", name+"_parent")
                    if code == 4:
                        self.row(unit, 1, [0, 0], name+"_syn", True)
                        self.row(unit, 11, [0, 0], name+"_again", True)
                        self.compare(unit, name+"_again", name+"_parent")
                    self.row(unit, 11, [0, 0], name+"_root", True)
                    self.compare(unit, name+"_root", display+"_start")
                    self.probe_engine(unit, name, display+"_start")

    def sensors(self):
        with self.backup(), self.window(PILOT):
            self.row(PILOT, 1, [1, 0], "pfd_again")
            before = self.row(PILOT, 2, [2, 0], "before_failure")
            require(before["eis_power_pct"] >= 0 and before["eis_dest_gal"] == -9999
                    and before["fuel_endurance_hr"] > 0, "Incomplete baseline")
            with self.failure("gea"):
                held = self.wait("held", lambda s: s["eis_power_pct"] < 0 and s["eis_map_inhg"] < 0)
                self.shot("gea_system")
                self.row(PILOT, 1, [1, 0], "gea_engine", True)
                self.row(PILOT, 2, [2, 0], "gea_return")
                absent = self.wait("missed", lambda s: s["used"] > held["used"]+.01, limit=25)
                for s in (held, absent):
                    require(0 <= s["eis_used_gal"] == held["eis_used_gal"]
                            and 0 < s["eis_remaining_gal"] == held["eis_remaining_gal"]
                            and s["fuel_endurance_hr"] == s["fuel_economy"] == s["fuel_range_nm"] == -1,
                            "No stable last known counts during engine communication loss")
            live = self.wait("link_restored", lambda s: s["eis_power_pct"] >= 0
                             and s["eis_map_inhg"] > 0 and s["fuel_endurance_hr"] > 0)
            after = self.wait("count_resumed", lambda s: s["eis_used_gal"] > live["eis_used_gal"]+.002,
                              limit=25)
            missed = ((after["used"]-held["used"])/KG_PER_GAL
                      - (after["eis_used_gal"]-held["eis_used_gal"]))
            self.log["excluded_gallons"] = missed
            require(missed > .002 and abs(after["eis_remaining_gal"]+after["eis_used_gal"]
                                         -after["initial"]/KG_PER_GAL) < .001,
                    "Hidden fuel burn was backfilled or estimate failed to resume")
            self.shot("gea_restored")
            with self.failure("adc1"):
                self.shot("single_air_data")
                with self.failure("adc2"):
                    self.wait("air_data_lost", lambda s: s["eis_power_pct"] < 0 and s["eis_map_inhg"] > 0
                              and s["fuel_endurance_hr"] > 0 and s["eis_oil_psi"] > 0)
                    self.shot("no_air_data")
            self.wait("air_data_restored", lambda s: s["eis_power_pct"] >= 0)
            self.row(PILOT, 11, [0, 0], "back_after_faults")

    def messages(self):
        """Check two live GDUs against actual receiver and LRU interruptions."""
        with self.backup():
            start = self.wait("quiet", lambda s: s["gps_sources"] == 3 and s["cas_softkey"] == 0
                              and not s["cas_message_active"] and not s["cas_window"])
            try:
                self.row(MULTI, 1, [0, 1], "multifunction")
                self.row(MULTI, 2, [0, 2], "multifunction_system")
                # The native primary selector removes the shared X1000
                # position solution even with GPS2 hardware still up.
                with self.failure("gps1"):
                    one = self.wait("gps1_lost", lambda s: s["cas_message_active"] == 9
                                    and s["cas_message_pending"] == 9 and s["gps_sources"] == 2
                                    and s["gps_solution"] == 0)
                    require(one["cas_softkey"] == 4 and not one["cas_unacked"]
                            and one["cas_line_0"] == start["cas_line_0"]
                            and one["eis_map_inhg"] > 0, "Wrong priority or engine data on GPS1")
                    with self.window(PILOT):
                        self.shot("pilot_message")
                    with self.window(MULTI):
                        self.shot("system_message")
                        rec = self.row(MULTI, 12, [0, 2], "multi_ack", True)
                        require(rec["cas_window_mfd"] and not rec["cas_window_pfd"]
                                and not rec["cas_message_pending"] and not rec["cas_softkey"],
                                "Acknowledgement or GDU ownership error")
                        before = self.row(PILOT, 12, [0, 2], "both_lists")
                        require(before["cas_window_mfd"] and before["cas_window_pfd"],
                                "Could not open second Alerts list")
                        after = self.row(MULTI, "fms_outer_down", [0, 2], "independent")
                        require(after["cas_cursor_mfd"] == before["cas_cursor_mfd"]-1
                                and after["cas_cursor_pfd"] == before["cas_cursor_pfd"],
                                "Scrolling one list moved the other")
                    with self.failure("gps2"), self.window(PILOT):
                        both = self.wait("dual_receiver", lambda s: s["gps_sources"] == 0
                                         and s["cas_message_active"] == 11)
                        require(both["cas_message_pending"] == 2 and both["cas_softkey"] == 4
                                and both["eis_map_inhg"] > 0 and both["eis_power_pct"] >= 0
                                and both["fuel_endurance_hr"] > 0
                                and both["fuel_economy"] == both["fuel_range_nm"] == -1,
                                "GPS navigation loss affected unrelated readings")
                        opened = self.row(PILOT, 12, [0, 2], "gps_lost", True)
                        require(opened["cas_window_mfd"] and opened["cas_window_pfd"]
                                and not opened["cas_softkey"] and not opened["cas_message_pending"],
                                "PFD did not acknowledge dual receiver loss")
                self.wait("restored_gps", lambda s: s["cas_message_cleared"] == 11
                          and s["gps_sources"] == 3 and not s["cas_message_active"])
                with self.window(PILOT):
                    self.shot("gps_cleared")
                    closed = self.row(PILOT, 12, [0, 2], "pfd_closed")
                    require(not closed["cas_window_pfd"] and closed["cas_window_mfd"]
                            and closed["cas_message_cleared"] == 11, "Cleared text lost too early")
                closed = self.row(MULTI, "clr", [0, 2], "mfd_closed")
                require(not closed["cas_window"] and not closed["cas_message_cleared"],
                        "Old messages retained after closing both lists")
                # At this idle RPM ALT 2 can reach its timer between
                # reading the key label and pressing it. A real caution
                # must be seen before a lower-priority system message.
                def acknowledge_radio(field, mask):
                    alt2 = 200 + cas_card.number("ALT 2")

                    def alt_line(rec):
                        return (rec["cas_line_0"] == alt2 and rec["cas_softkey"] == 2
                                and rec["cas_unacked"] == 1)

                    def check_priority(rec):
                        require(rec["cas_message_active"] == rec["cas_message_pending"] == mask
                                and (rec["cas_softkey"] == 4 or alt_line(rec)),
                                field+" lost system message or unexpected higher alert")

                    for n in range(3):
                        before = self.read(field+f"_before_{n}")
                        if before["cas_message_pending"]:
                            check_priority(before)
                        else:
                            require(alt_line(before) or not before["cas_softkey"],
                                    field+" unexpected alert before close")
                        rec = self.row(MULTI, 12, [0, 2], field+f"_press_{n}")
                        if rec["cas_message_pending"]:
                            check_priority(rec)
                            require(rec["cas_line_0"] == alt2+1000 and rec["cas_window_mfd"]
                                    and rec["cas_softkey"] == 4, "ALT 2 did not leave Message pending")
                            self.shot(field+"_priority")
                        elif rec["cas_window_mfd"]:
                            require(not rec["cas_softkey"] and not rec["cas_unacked"],
                                    field+" message not acknowledged")
                            if before["cas_message_pending"]:
                                self.shot(field+"_ack")
                        else:
                            require(not before["cas_message_pending"] and not rec["cas_softkey"],
                                    field+" closed without acknowledgement")
                            return
                    raise RuntimeError("Unexpected key count for "+field)

                for field, mask, gps in (("gps2", 2, 1), ("xpdr", 64, 3), ("com1", 16, 3), ("com2", 32, 3),
                                         ("gia1", 4, 2), ("gia2", 4, 1)):
                    with self.failure(field):
                        active = self.wait(field+"_message",
                                           lambda s: s["cas_message_pending"] == mask
                                           and s["gps_sources"] == gps)
                        require(active["cas_message_active"] == mask
                                and active["eis_map_inhg"] > 0, field+" advisory quality")
                        with self.window(MULTI):
                            acknowledge_radio(field, mask)
                    self.wait(field+"_gone", lambda s: s["gps_sources"] == 3
                              and not (s["cas_message_active"] or s["cas_message_pending"]
                                       or s["cas_window"] or s["cas_message_cleared"]))
                end = self.row(MULTI, 11, [0, 0], "end_messages")
                require(end["cas_chimes"] == start["cas_chimes"], "Message triggered a chime")
            finally:
                for unit, name in NAMES.items():
                    if self.api.get_scalar(self.refs["cas_window_"+name]):
                        self.command(key(unit, "clr"))

    def surviving_display(self):
        with self.failure("pfd"), self.window(MULTI):
            self.row(MULTI, 1, [0, 1], "automatic_engine")
            self.row(MULTI, 2, [0, 2], "automatic_system", True)
            require(self.api.get_scalar(self.refs["cas_practice"]) == 0, "Pre-existing practice")
            practice = cas_card.number("FLAPS OVERSPEED")
            try:
                self.api.set_dataref(self.refs["cas_practice"], practice)
                self.wait("flap_caution", lambda s: s["cas_practice"] and s["cas_unacked"])
                opened = self.row(MULTI, 12, [0, 2], "mfd_ack", True)
                require(opened["cas_window"] and not opened["cas_unacked"], "MFD did not acknowledge")
                self.row(MULTI, "fms_outer_down", [0, 2], "first_line")
                moved = self.row(MULTI, "fms_inner_up", [0, 2], "scroll", True)
                require(moved["cas_window"] and moved["cas_cursor"] == 1, "MFD knob did not scroll")
                closed = self.row(MULTI, 12, [0, 2], "closed")
                require(not closed["cas_window"], "MFD did not close Alerts")
            finally:
                if self.api.get_scalar(self.refs["cas_practice"]):
                    self.api.set_dataref(self.refs["cas_practice"], practice)
                if self.api.get_scalar(self.refs["cas_window"]):
                    self.command(key(MULTI, "clr"))
            self.row(MULTI, 11, [0, 0], "mfd_back_alone")
        self.normal()
        with self.failure("mfd"), self.window(PILOT):
            self.row(PILOT, 1, [1, 0], "survivor_engine")
            self.row(PILOT, 2, [2, 0], "survivor_system", True)
            self.row(PILOT, 11, [0, 0], "survivor_back")
        self.normal()


def run(api, args, log):
    c = Displays(api, args, log)
    before = c.read("start")
    faults = (*FAULTS, *MESSAGE_FAULTS) if args.messages else FAULTS
    require(before["paused"] and before["mode"] == before["eis_fuel_stage"] == 0
            and not any(before[k] for k in faults), "Start after idle.py without pre-existing faults")
    try:
        t.pause(api, False, 10)
        c.normal()
        if args.messages:
            c.messages()
        elif args.digits:
            c.digits()
        elif args.timeout:
            c.timeout()
        elif args.carry:
            c.carry()
        elif args.nested:
            c.nested()
        elif args.menus:
            c.menus()
        else:
            c.keys()
            c.sensors()
            c.surviving_display()
    finally:
        t.pause(api, True, 10)
        final = c.read("restored")
        for k in (*faults, "mode", "paused", "avionics", "eis_selected", "eis_fuel_stage"):
            require(final[k] == before[k], "Restore failed for "+k)
        require(final["backup"] == [0, 0] and final["overlay"] == final["pilot_overlay"] == 0,
                "Display configuration did not restore")
        require(math.isclose(before["initial"], final["initial"], abs_tol=.001),
                "Backup commands changed initial fuel")
    for prev, cur in zip(log["observations"], log["observations"][1:]):
        require(abs(cur["initial"]-before["initial"]) < .001 and cur["used"]+.001 >= prev["used"],
                "Native counter changed unexpectedly at "+cur["label"])
    delta = sum(before["tanks"])-sum(final["tanks"])
    require(delta > 0 and abs(delta-(final["used"]-before["used"])) < .01,
            "Counter and measured physical fuel deltas disagree")
    log["status"] = "passed"


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"))
    p.add_argument("--version", required=True, type=int, choices=(139,))
    p.add_argument("--acf", required=True)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--messages", action="store_true", help="Test the receiver and radio messages")
    group.add_argument("--digits", action="store_true", help="Observe native code entry")
    group.add_argument("--timeout", action="store_true", help="Check XPDR and inset exit paths")
    group.add_argument("--carry", action="store_true", help="Check native menu retention")
    group.add_argument("--nested", action="store_true", help="Check nested rows and Back")
    group.add_argument("--menus", action="store_true", help="Check native submenus and Back")
    args = p.parse_args()
    if not t.field_trial(args.acf, args.version):
        p.error("Use a separate matching Field trial")
    args.out.mkdir(parents=True, exist_ok=True)
    log = dict(version=args.version, acf=args.acf, status="incomplete", observations=[],
               commands=[], captures={}, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (args.out/"backup.json").open("x", encoding="utf8") as f:
        try:
            with t.XPlaneApi(args.port, workers=20, timeout=45) as api:
                run(api, args, log)
        except Exception as exc:
            log["error"] = repr(exc)
            raise
        finally:
            json.dump(log, f, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
