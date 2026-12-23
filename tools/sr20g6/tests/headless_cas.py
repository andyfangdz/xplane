"""Crew alerting scenarios (cas.md). See headless.py.

Each message is raised from the input the plugin really reads, just inside
and just outside its limit and delay, at its level, and cleared again. The
host answers nothing: these prove the plugin's decisions, not the engine or
the electrical behaviour X-Plane would produce. Display scenarios run on a
paced clock because the display page repaints its live layer at most every
33 ms of wall time.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cas_card import LINES, NAMES  # noqa: E402

W, C, A = 3, 2, 1
KG_PER_GAL = 6.0 * 0.45359237
RAD_PER_RPM = 3.14159265 / 30
OIL = "sim/cockpit2/engine/indicators/oil_pressure_psi[0]"
TACH = "sim/flightmodel/engine/ENGN_tacrad[0]"
RUNNING = "sim/flightmodel/engine/ENGN_running[0]"
CHT = "sim/flightmodel2/engines/CHT_CYL_cel"
OIL_T = "sim/flightmodel/engine/ENGN_oil_temp_c[0]"
FUEL = "sim/flightmodel/weight/m_fuel"
FLAPS = "sim/cockpit2/controls/flap_system_deploy_ratio"
GROUND = "sim/flightmodel/failures/onground_any"
TAS = "sim/flightmodel/position/true_airspeed"
VSI = "sim/flightmodel/position/vh_ind_fpm"
OAT = "sim/weather/aircraft/temperature_ambient_deg_c"
PARK = "sim/flightmodel/controls/parkbrake"
STARTER = "sim/cockpit2/engine/actuators/starter_hit[0]"
AVIONICS = "sim/cockpit2/switches/avionics_power_on"
PITOT_SW = "sim/cockpit2/ice/ice_pitot_heat_on_pilot"
PITOT_FAIL = "sim/operation/failures/rel_ice_pitot_heat1"
STALL = "sim/cockpit2/annunciators/stall_warning"
DETECTOR = "sim/operation/failures/rel_stall_warn"
BACKUP = "sim/cockpit2/EFIS/G1000_reversionary_mode"
OVERLAY = "sim/cockpit/g1000/g1000_n1_overlay"
PAUSED = "sim/time/paused"
REPLAY = "sim/operation/prefs/replay_mode"

# Idle on the ground with nothing to report: 1,200 RPM, 75 psi, 15 C,
# flaps up, parking brake off, both tanks 18 gal.
QUIET = {
    "cockpit2/engine/indicators/oil_pressure_psi": ("float_array", [75]),
    "flightmodel/engine/ENGN_tacrad": ("float_array", [1200 * RAD_PER_RPM]),
    "flightmodel/engine/ENGN_oil_temp_c": ("float_array", [190]),
    "weather/aircraft/temperature_ambient_deg_c": ("float", 15),
    "flightmodel/failures/onground_any": ("int", 1),
    "cockpit2/EFIS/G1000_reversionary_mode": ("int_array", [0, 0]),
}


def code(name, level, acked=False):
    return NAMES.index(name) + 1 + 100 * level + (1000 if acked else 0)


def shows(*lines):
    """Expect exactly these lines, top first: (name, level) or (name, level, acked)."""
    out = [f"expect @cas_line_{i} {code(*line)} {code(*line)}" for i, line in enumerate(lines)]
    if len(lines) < LINES:
        out.append(f"expect @cas_line_{len(lines)} 0 0")
    return "\n".join(out)


def counts(w=0, c=0, a=0):
    return f"expect @cas_warnings {w} {w}\nexpect @cas_cautions {c} {c}\nexpect @cas_advisories {a} {a}"


def chimes(n):
    return f"expect @cas_chimes {n} {n}\nexpect @cas_played {n} {n}"


QUIET_CHECK = "wait 1\n" + counts() + "\n" + chimes(0)


def run(host, name, script, seeds=None, paced=False, **kw):
    return host.run(name, script, seeds={**QUIET, **(seeds or {})}, clock="real" if paced else "fast", **kw)

def threshold(host, name, setup, inside, outside, line, settle="1", seeds=None, extra=""):
    """Outside the limit: nothing. Inside: the line. Back outside: cleared."""
    run(host, name, f"""
{QUIET_CHECK}
{setup}
{outside}
wait {settle}
{shows()}
{inside}
wait {settle}
{shows(line)}
{extra}
{outside}
wait {settle}
{shows()}
""", seeds)


def scenarios(host):
    run(host, "quiet", QUIET_CHECK + "\nexpect @cas_softkey 0 0\nexpect @cas_unacked 0 0")

    # Engine page values. OIL PRESS: red below 25 or above 115 at any RPM,
    # yellow below 55 above 1,000 RPM (finding 22: on with the engine stopped).
    run(host, "oil_press_low_red", f"""
{QUIET_CHECK}
set {OIL} 25.1
wait 1
{shows(('OIL PRESS', C))}
set {OIL} 24.9
wait 1
{shows(('OIL PRESS', W))}
set {OIL} 75
wait 1
{shows()}
""")
    threshold(host, "oil_press_low_yellow", "", f"set {OIL} 54.9", f"set {OIL} 55.1", ("OIL PRESS", C))
    threshold(host, "oil_press_high_red", "", f"set {OIL} 115.1", f"set {OIL} 114.9", ("OIL PRESS", W))
    run(host, "oil_press_yellow_needs_1000_rpm", f"""
{QUIET_CHECK}
set {TACH} {990 * RAD_PER_RPM}
set {OIL} 40
wait 1
{shows()}
set {TACH} {1010 * RAD_PER_RPM}
wait 1
{shows(('OIL PRESS', C))}
""")
    run(host, "oil_press_engine_stopped", f"""
set {RUNNING} 0
set {TACH} 0
set {OIL} 0
wait 2
{shows(('OIL PRESS', W, True))}
{chimes(0)}
""")
    run(host, "cht_red", f"""
{QUIET_CHECK}
set {CHT}[2] {(464.5 - 32) / 1.8}
wait 1
{shows(('CHT', C))}
set {CHT}[2] {(465.5 - 32) / 1.8}
wait 1
{shows(('CHT', W))}
set sim/operation/failures/rel_CHT_ind_0 6
wait 1
{shows()}
""")
    # Finding 23: losing the engine data takes only the messages that need it.
    run(host, "engine_data_lost", f"""
{QUIET_CHECK}
set {PARK} 1
set {OIL} 20
wait 1
{shows(('OIL PRESS', W), ('PARK BRAKE', C))}
set sim/operation/failures/rel_g_gea 6
wait 1
{shows(('PARK BRAKE', C))}
set sim/operation/failures/rel_g_gea 0
wait 2
expect @cas_warnings 1 1
""")
    threshold(host, "cht_yellow", "", f"set {CHT}[0] {(435.5 - 32) / 1.8}", f"set {CHT}[0] {(434 - 32) / 1.8}",
              ("CHT", C))
    threshold(host, "oil_temp_red", "", f"set {OIL_T} 235.5", f"set {OIL_T} 234.5", ("OIL TEMP", W))
    run(host, "rpm_red_delays", f"""
{QUIET_CHECK}
set {GROUND} 0
set {TACH} {2740 * RAD_PER_RPM}
wait 4.8
{shows()}
wait 0.5
{shows(('RPM', W))}
set {TACH} {2720 * RAD_PER_RPM}
wait 9.5
{shows()}
wait 0.8
{shows(('RPM', W))}
set {TACH} {2700 * RAD_PER_RPM}
wait 0.5
{shows()}
""")

    # Fuel (the electrical model's sensed tank levels).
    gal = lambda g: g * KG_PER_GAL  # noqa: E731
    threshold(host, "fuel_imbalance_advisory", "", f"set {FUEL}[1] {gal(18 - 5.6)}", f"set {FUEL}[1] {gal(18 - 5.4)}",
              ("FUEL IMBALANCE", A), seeds={"flightmodel/weight/m_fuel": ("float_array", [gal(18), gal(18)])})
    threshold(host, "fuel_imbalance_warning", "", f"set {FUEL}[1] {gal(18 - 9.6)}", f"set {FUEL}[1] {gal(18 - 5.4)}",
              ("FUEL IMBALANCE", W), seeds={"flightmodel/weight/m_fuel": ("float_array", [gal(18), gal(18)])})
    run(host, "fuel_low", f"""
{QUIET_CHECK}
set {FUEL}[0] {gal(8.3)}
set {FUEL}[1] {gal(8.3)}
wait 1
{shows()}
set {FUEL}[0] {gal(8.1)}
wait 1
{shows(('FUEL LOW LEFT', A))}
set {FUEL}[1] {gal(8.1)}
wait 1
expect @cas_cautions 2 2
set {FUEL}[0] {gal(4.9)}
set {FUEL}[1] {gal(4.9)}
wait 1
{counts(0, 3, 0)}
set {FUEL}[0] {gal(0.9)}
wait 1
{counts(2, 1, 0)}
""", seeds={"flightmodel/weight/m_fuel": ("float_array", [gal(18), gal(18)])})

    # Switches, breakers and the plugin's own conditions.
    threshold(host, "park_brake", "", f"set {PARK} 1", f"set {PARK} 0", ("PARK BRAKE", C), extra=chimes(0))
    threshold(host, "avionics_off", "", f"set {AVIONICS} 0", f"set {AVIONICS} 1", ("AVIONICS OFF", C),
              extra=chimes(1))
    threshold(host, "pitot_heat_fail", f"set {PITOT_SW} 1", f"set {PITOT_FAIL} 6", f"set {PITOT_FAIL} 0",
              ("PITOT HEAT FAIL", C))
    run(host, "pitot_heat_reqd", f"""
{QUIET_CHECK}
set {GROUND} 0
set {OAT} 4.9
wait 14.5
{shows()}
wait 1
{shows(('PITOT HEAT REQD', C))}
{chimes(1)}
set {PITOT_SW} 1
wait 1
{shows()}
""")
    for breaker, line in (("cb_fan2", ("PFD FAN FAIL", A)), ("cb_fan1", ("MFD FAN FAIL", A)),
                          ("cb_stall", ("STALL WARN FAIL", C))):
        run(host, breaker, f"""
{QUIET_CHECK}
cmd @{breaker}
wait 1
{shows(line)}
{chimes(1 if line[1] == C else 0)}
cmd @{breaker}
wait 1
{shows()}
""")
    for breaker, line in (("cb_alt1", ("ALT 1", C)), ("cb_alt2", ("ALT 2", C))):
        run(host, breaker, f"""
{QUIET_CHECK}
cmd @{breaker}
wait 19
{shows()}
wait 2
{shows(line)}
{chimes(0)}
cmd @{breaker}
wait 1
{shows()}
""")
    run(host, "co", f"""
{QUIET_CHECK}
cmd @co_test
wait 1
{shows(('CO LVL HIGH', W))}
cmd @co_test
wait 1
{shows()}
""")
    run(host, "brake_temp", f"""
{QUIET_CHECK}
cmd @brake_test
wait 4.5
{shows()}
wait 1
{shows(('BRAKE TEMP', C))}
cmd @brake_test
wait 1
{shows(('BRAKE TEMP', W))}
cmd @brake_test
wait 1
{shows()}
""")
    run(host, "start_engaged", f"""
{QUIET_CHECK}
set {STARTER} 1
wait 14.5
{shows(('M BUS 1', C))}
wait 1
{shows(('START ENGAGED', C), ('M BUS 1', C))}
wait 15
{shows(('START ENGAGED', W), ('M BUS 1', C))}
set {STARTER} 0
wait 1
{shows()}
""")
    run(host, "stall", f"""
{QUIET_CHECK}
set {STALL} 1
wait 1
{shows()}
set {GROUND} 0
wait 1
{shows(('STALL', W))}
set {STALL} 0
wait 1
{shows()}
""")
    # A failed pressure switch and a dead feed remove the same signal.
    # A breaker repair must leave an independently failed detector failed.
    run(host, "stall_detector", f"""
{QUIET_CHECK}
set {DETECTOR} 1
wait 0.4
{shows()}
set {DETECTOR} 6
wait 0.5
{shows(('STALL WARN FAIL', C))}
cmd @cb_stall
wait 0.5
expect {DETECTOR} 6 6
{shows(('STALL WARN FAIL', C))}
cmd @cb_stall
wait 0.5
expect {DETECTOR} 6 6
{shows(('STALL WARN FAIL', C))}
set {GROUND} 0
set {STALL} 1
wait 1
{shows(('STALL WARN FAIL', C))}
set {DETECTOR} 0
wait 0.5
{shows(('STALL', W))}
cmd @cb_stall
wait 0.5
{shows(('STALL WARN FAIL', C))}
set {STALL} 0
cmd @cb_stall
wait 0.5
expect {DETECTOR} 0 0
{shows()}
""")
    run(host, "flaps_overspeed", f"""
{QUIET_CHECK}
set {GROUND} 0
set {FLAPS} 1
set {TAS} 59.0
wait 6
expect @kias 110 114.9
{shows()}
set {TAS} 61.5
wait 4.5
expect @kias 115.1 120
{shows()}
wait 1
{shows(('FLAPS OVERSPEED', C))}
set {TAS} 50
wait 1
{shows()}
""")
    run(host, "takeoff_flaps", f"""
{QUIET_CHECK}
set {FLAPS} 0.5
set {TACH} {2510 * RAD_PER_RPM}
wait 1
{shows()}
set {FLAPS} 0.56
wait 1
{shows(('TAKEOFF FLAPS', C))}
set {TACH} {2490 * RAD_PER_RPM}
wait 1
{shows()}
""")
    run(host, "flaps_climb", f"""
{QUIET_CHECK}
set {GROUND} 0
set {FLAPS} 0.5
set {TACH} {2510 * RAD_PER_RPM}
set {VSI} 400
wait 59
{shows()}
wait 2
{shows(('FLAPS CLIMB', A))}
set {VSI} 200
wait 1
{shows()}
""", timeout=90)

    # Practice faults: the same list and tones as a real condition.
    run(host, "practice", f"""
{QUIET_CHECK}
set @cas_practice {NAMES.index('SPIN SPIN SPIN') + 1}
set @cas_practice {NAMES.index('PFD FAN FAIL') + 1}
wait 1
{shows(('SPIN SPIN SPIN', W), ('PFD FAN FAIL', A))}
expect @cas_practice 2 2
set @cas_practice {NAMES.index('SPIN SPIN SPIN') + 1}
set @cas_practice {NAMES.index('PFD FAN FAIL') + 1}
wait 1
{shows()}
""")

    # Order, acknowledgement, softkey, Alerts window and tones.
    run(host, "order_ack_and_tones", f"""
{QUIET_CHECK}
set {PARK} 1
wait 1
{shows(('PARK BRAKE', C))}
expect @cas_softkey 2 2
{chimes(0)}
expect @cas_window 0 0
cmd @cas_ack
wait 0.2
{shows(('PARK BRAKE', C, True))}
expect @cas_softkey 0 0
expect @cas_window 1 1
cmd @cas_ack
wait 0.2
expect @cas_window 0 0
cmd @cb_fan2
wait 1
{shows(('PFD FAN FAIL', A), ('PARK BRAKE', C, True))}
expect @cas_softkey 1 1
{chimes(0)}
set {AVIONICS} 0
wait 0.5
{shows(('AVIONICS OFF', C), ('PFD FAN FAIL', A), ('PARK BRAKE', C, True))}
expect @cas_softkey 2 2
{chimes(1)}
cmd @co_test
wait 0.2
{shows(('CO LVL HIGH', W), ('AVIONICS OFF', C), ('PFD FAN FAIL', A), ('PARK BRAKE', C, True))}
expect @cas_softkey 3 3
wait 10
expect @cas_chimes 5 6
cmd @cas_ack
wait 0.2
{shows(('AVIONICS OFF', C), ('PFD FAN FAIL', A), ('CO LVL HIGH', W, True), ('PARK BRAKE', C, True))}
expect @cas_softkey 2 2
expect @cas_unacked 2 2
expect @cas_window 1 1
cmd @cas_ack
wait 0.2
expect @cas_unacked 1 1
expect @cas_window 1 1
cmd @cas_ack
wait 0.2
{shows(('CO LVL HIGH', W, True), ('AVIONICS OFF', C, True), ('PARK BRAKE', C, True), ('PFD FAN FAIL', A, True))}
expect @cas_window 1 1
cmd @cas_ack
wait 0.2
expect @cas_window 0 0
cmd @cas_ack
wait 0.2
expect @cas_window 1 1
wait 10
expect @cas_chimes 5 6
""")

    # Pause, replay, the switch, another aircraft and a new flight: nothing stale, no tone.
    lifecycle = f"""
{QUIET_CHECK}
cmd @co_test
set {PARK} 1
wait 1
expect @cas_warnings 1 1
"""
    run(host, "pause_holds", lifecycle + f"""
{chimes(1)}
set {PAUSED} 1
wait 20
{chimes(1)}
set {PAUSED} 0
wait 0.2
expect @cas_warnings 1 1
""")
    run(host, "replay", lifecycle + f"""
set {REPLAY} 1
wait 0.2
{counts()}
expect @cas_window 0 0
wait 10
{chimes(1)}
set {REPLAY} 0
wait 1
expect @cas_warnings 1 1
""")
    run(host, "disabled_and_back", lifecycle + f"""
set @enabled 0
wait 1
{counts()}
wait 5
{chimes(1)}
set @enabled 1
wait 1
{shows(('PARK BRAKE', C, True))}
""")
    run(host, "new_flight", lifecycle + f"""
set @cas_practice {NAMES.index('SPIN SPIN SPIN') + 1}
wait 0.5
cmd sim/operation/reset_flight
wait 0.1
expect @cas_practice 0 0
expect @cas_warnings 0 0
wait 1
{shows(('PARK BRAKE', C, True))}
""")
    run(host, "another_aircraft", f"""
cmd @co_test
set {PARK} 1
wait 2
{counts()}
{chimes(0)}
expect @cas_draws 0 0
""", acf="Other.acf")

    # Words on the displays.
    r = run(host, "draw_normal", f"""
wait 1
cmd @cb_stall
set {PARK} 1
wait 1
draw warm.json
wait 0.5
draw normal.json
expect @cas_window 0 0
cmd sim/GPS/g1000n1_softkey12
set {OVERLAY} 1
wait 0.5
expect @cas_unacked 0 0
expect @cas_window 1 1
expect @cas_cursor 0 0
draw window.json
cmd sim/GPS/g1000n1_fms_inner_up
wait 0.2
expect @cas_cursor 1 1
cmd sim/GPS/g1000n1_fms_outer_down
wait 0.2
expect @cas_cursor 0 0
cmd sim/GPS/g1000n1_softkey12
set {OVERLAY} 0
wait 0.5
expect @cas_window 0 0
draw seen.json
cmd sim/GPS/g1000n1_fms_inner_up
wait 0.2
expect @cas_cursor 0 0
cmd sim/GPS/g1000n1_softkey12
set {OVERLAY} 1
wait 0.5
expect @cas_window 1 1
set {OVERLAY} 3
wait 0.5
expect @cas_window 0 0
draw beside.json
""", paced=True)
    if not r.errors:
        normal = r.texts("normal.json", "6")
        r.need("STALL WARN FAIL" in normal and "PARK BRAKE" in normal and "CAUTION" in normal,
               f"pilot display words: {normal[:20]}")
        r.need("ALERTS" in r.texts("seen.json", "6"), "the softkey does not read ALERTS once all are seen")
        beside = r.texts("beside.json", "6")
        r.need("PARK BRAKE" in beside and "ALERTS" in beside,
               f"the message window goes away beside another of the simulator's windows: {beside[:20]}")
        window = r.texts("window.json", "6")
        for line in ("PARK BRAKE - Parking brake", "is set.", "STALL WARN FAIL - Stall", "warning is inoperative."):
            r.need(line in window, f"the Alerts window lacks {line!r}: {window[:30]}")
            r.need(line not in normal, f"{line!r} shows without the Alerts window")
            r.need(line not in r.texts("seen.json", "6"), f"{line!r} stays after the Alerts window closed")
    r = run(host, "draw_reversion", f"""
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait 1
cmd @cb_fan2
wait 1
draw warm.json
wait 0.5
draw backup.json
""", paced=True)
    if not r.errors:
        words = r.texts("backup.json", "6")
        r.need("PFD FAN FAIL" in words and "ADVISORY" in words, f"reversionary pilot display: {words[:20]}")
    r = run(host, "draw_mfd_only", f"""
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait 1
cmd @cb_pfd_a
cmd @cb_pfd_b
set {PARK} 1
wait 1
draw warm.json
wait 0.5
draw mfd.json
""", paced=True)
    if not r.errors:
        r.need("PFD FAN FAIL" not in r.texts("mfd.json", "6"), "the dark pilot display still draws")
        words = r.texts("mfd.json", "7")
        r.need("PARK BRAKE" in words and "CAUTION" in words, f"the MFD shows no alert when it is the only display: {words[:40]}")
