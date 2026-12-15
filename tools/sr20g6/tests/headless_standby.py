"""MD302 standby attitude module scenarios (electrics.md, standby). See headless.py.

The sequence breaker_card.py flies in the simulator, proved on the plugin's
own outputs: aircraft power, power-up test, own battery, the ground auto-off
countdown, keep on, power off, a battery run flat (standby_capacity_min is a
test input), its own failure, and independence from the G1000 air data and
attitude failures. X-Plane's standby gauges follow rel_ss_ahz/alt/asi.
"""
from headless_breakers import COLD, SETTLE

SS = ("sim/operation/failures/rel_ss_ahz", "sim/operation/failures/rel_ss_alt",
      "sim/operation/failures/rel_ss_asi")
OFF, STARTING, AIRCRAFT, BATTERY, COUNTDOWN = range(5)
LOST = "cmd @cb_stby_a\ncmd @cb_stby_b\nwait 1\n"
# In the air, both buses lost: no countdown, it runs on its battery.
AIR = {**COLD, "flightmodel/failures/onground_any": ("int", 0),
       "flightmodel/position/true_airspeed": ("float", 55.0),
       "flightmodel/position/indicated_airspeed": ("float", 105.0),
       "cockpit2/gauges/indicators/airspeed_kts_pilot": ("float", 105.0)}


def mode(m, showing):
    flag = 0 if showing else 6
    return (f"expect @standby_mode {m} {m}\nexpect @standby_showing {showing} {showing}\n"
            + "".join(f"expect {f} {flag} {flag}\n" for f in SS))


def scenarios(host):
    host.run("aircraft_power", SETTLE + mode(AIRCRAFT, 1) + """expect @standby_on_battery 0 0
expect @standby_charge_pct 99.9 100
expect @standby_failed 0 0
""", seeds=COLD)
    host.run("ground_countdown_then_off", SETTLE + LOST + mode(COUNTDOWN, 1) + """expect @standby_on_battery 1 1
expect @standby_countdown_s 58 59.5
wait 30
expect @standby_countdown_s 28 29.5
wait 31
""" + mode(OFF, 0), seeds=COLD)
    host.run("keep_on_and_power_off", SETTLE + LOST + "cmd @standby_keep_on\nwait 0.5\n" + mode(BATTERY, 1)
             + "wait 70\n" + mode(BATTERY, 1) + "cmd @standby_power_off\nwait 0.5\n" + mode(OFF, 0),
             seeds=COLD)
    host.run("power_off_ignored_on_aircraft_power", SETTLE + "cmd @standby_power_off\nwait 0.5\n"
             + mode(AIRCRAFT, 1), seeds=COLD)
    host.run("in_flight_no_countdown", SETTLE + LOST + mode(BATTERY, 1) + "wait 70\n" + mode(BATTERY, 1),
             seeds=AIR)
    # One-minute battery: flat within it, low-battery symbol below 20 %.
    host.run("battery_runs_flat", SETTLE + "set @standby_capacity_min 1\n" + LOST
             + "cmd @standby_keep_on\nwait 40\nexpect @standby_low_battery 0 0\n"
             + "expect @standby_charge_pct 25 40\nwait 12\nexpect @standby_low_battery 1 1\n"
             + mode(BATTERY, 1) + "wait 15\n" + mode(OFF, 0) + "expect @standby_charge_pct 0 0.5\n"
             # Power back: five-second test, then it shows and recharges.
             + "set @standby_capacity_min 60\ncmd @cb_reset\nwait 1\n" + mode(STARTING, 0)
             + "wait 3\n" + mode(STARTING, 0) + "wait 2.5\n" + mode(AIRCRAFT, 1)
             + "wait 60\nexpect @standby_charge_pct 0.3 5\n", seeds=COLD, timeout=90)
    host.run("capacity_limits", SETTLE + """set @standby_capacity_min 0.5
wait 0.2
expect @standby_capacity_min 60 60
set @standby_capacity_min 1
wait 0.2
expect @standby_capacity_min 1 1
set @standby_capacity_min 600
wait 0.2
expect @standby_capacity_min 600 600
set @standby_capacity_min 601
wait 0.2
expect @standby_capacity_min 600 600
""", seeds=COLD)
    host.run("own_failure_and_repair", SETTLE + "cmd @standby_fail\nwait 0.5\nexpect @standby_failed 1 1\n"
             + mode(AIRCRAFT, 0) + "cmd @cb_reset\nwait 0.5\nexpect @standby_failed 0 0\n"
             # Repaired with power never lost: it shows again at once.
             + mode(AIRCRAFT, 1), seeds=COLD)
    g1000 = "".join(f"set sim/operation/failures/rel_{n} 6\n" for n in ("adc_comp", "g_arthorz", "g_pfd", "g_gia1"))
    host.run("independent_of_g1000", SETTLE + g1000 + "wait 2\n" + mode(AIRCRAFT, 1)
             + "cmd @cb_adahrs1\ncmd @cb_adahrs2\ncmd @cb_pfd_a\ncmd @cb_pfd_b\nwait 2\n" + mode(AIRCRAFT, 1),
             seeds=COLD)
    host.run("pause_holds_the_battery", SETTLE + LOST + "cmd @standby_keep_on\nwait 1\n"
             + "set sim/time/paused 1\nwait 600\nset sim/time/paused 0\nwait 0.5\n"
             + mode(BATTERY, 1) + "expect @standby_charge_pct 99.5 99.99\n", seeds=COLD, timeout=90)
    host.run("new_flight_restarts", SETTLE + "cmd @standby_fail\nwait 0.5\ncmd sim/operation/reset_flight\n"
             + "wait 8\nexpect @standby_failed 0 0\n" + mode(AIRCRAFT, 1), seeds=COLD)
    host.run("disable_hands_back_flags", SETTLE + "cmd @standby_fail\nwait 0.5\nset @enabled 0\nwait 0.5\n"
             + "".join(f"expect {f} 0 0\n" for f in SS) + "set @enabled 1\nwait 8\n" + mode(AIRCRAFT, 1),
             seeds=COLD)
