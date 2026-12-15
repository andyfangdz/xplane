"""Engine, overrides and clock scenarios (condition.md). See headless.py."""

PITCH = "sim/operation/override/override_prop_pitch"
THROTTLE = "sim/operation/override/override_throttles"
FAILURE = "sim/operation/failures/rel_engfai0"
OIL_PUMP = "sim/operation/failures/rel_oilpmp0"
STARTER = "sim/cockpit2/engine/actuators/starter_hit[0]"
KEY = "sim/cockpit2/engine/actuators/ignition_key[0]"
FULL = "sim/aircraft2/engine/max_power_limited_watts"
RUNNING = "sim/flightmodel/engine/ENGN_running[0]"
SPEED = "sim/flightmodel/engine/ENGN_tacrad[0]"
MIXTURE = "sim/flightmodel/engine/ENGN_mixt[0]"
THROTTLE_LEVER = "sim/flightmodel/engine/ENGN_thro[0]"
FLOW = "sim/flightmodel/engine/ENGN_FF_[0]"
PRESSURE = "sim/flightmodel/engine/ENGN_fuel_press_psi[0]"
LEFT, RIGHT = (f"sim/flightmodel/weight/m_fuel[{n}]" for n in (0, 1))
SELECTOR = "sim/cockpit2/fuel/fuel_tank_selector"
BOOST = "sim/cockpit2/engine/actuators/fuel_pump_on[0]"
ICE = "sim/flightmodel/failures/frm_ice"
OAT = "sim/weather/aircraft/temperature_ambient_deg_c"
ALT_AIR = "laminar/sr22/alt_air_pull"
USED = "sim/flightmodel/engine/ENGN_thro_use[0]"
LOSS = "sim/aircraft2/engine/engine_friction_ratio"
AIRSPEED = "sim/flightmodel/position/true_airspeed"
INTAKE = "sim/flightmodel2/engines/engine_fuel_in_intake[0]"
KG_PER_GAL = 6.0 * 0.45359237

# On the ground, stopped, 60 F oil (this aircraft reports Fahrenheit here).
COLD = {
    "flightmodel/engine/ENGN_running": ("int_array", [0]),
    "flightmodel/engine/ENGN_tacrad": ("float_array", [0]),
    "flightmodel/engine/ENGN_oil_temp_c": ("float_array", [60]),
    "flightmodel/engine/ENGN_mixt": ("float_array", [0]),
    "flightmodel/engine/ENGN_thro": ("float_array", [.1]),
    "flightmodel/engine/ENGN_FF_": ("float_array", [0]),
    "flightmodel/engine/ENGN_oil_press_psi": ("float_array", [0]),
}


def prime(seconds):
    """The boost pump at full rich with the engine stopped."""
    return f"""
wait 0.5
set {MIXTURE} 1
set {PRESSURE} 23
set {FLOW} 0.00097
wait {seconds}
set {MIXTURE} 0
set {PRESSURE} 0
set {FLOW} 0
"""


# The simulator's engine fires on the crank, whatever the plugin thinks.
FIRES = f"""
set {STARTER} 1
set {SPEED} 20
wait 0.5
set {RUNNING} 1
set {SPEED} 30
wait 0.5
"""


def scenarios(host):
    starts(host)
    idle_drag(host)
    tanks(host)
    induction(host)
    oil(host)
    ownership(host)


def idle_drag(host):
    """The friction ratio with the propeller driven by the airflow."""
    host.run("idle_drag_in_flight", f"""
wait 1
expect {LOSS} 1 1
set {THROTTLE_LEVER} 0
set {SPEED} 219.9
set {AIRSPEED} 55
wait 0.2
expect {LOSS} 0.706 0.707
expect @windmill_loss 0.706 0.707
set {THROTTLE_LEVER} 0.25
wait 0.2
expect {LOSS} 0.852 0.854
set {THROTTLE_LEVER} 0.45
wait 0.2
expect {LOSS} 1 1
set {THROTTLE_LEVER} 0
wait 0.2
set {AIRSPEED} 25
wait 0.2
expect {LOSS} 1 1
expect @windmill_loss 0 0
set {AIRSPEED} 33
wait 0.2
expect {LOSS} 0.83 0.87
""")
    host.run("idle_drag_yields", f"""
set {THROTTLE_LEVER} 0
set {SPEED} 219.9
set {AIRSPEED} 55
wait 0.5
expect {LOSS} 0.706 0.707
set {LOSS} 0.9
wait 0.5
expect {LOSS} 0.9 0.9
expect @conflict 8 8
set {LOSS} 1
wait 3
expect @conflict 0 0
expect {LOSS} 0.706 0.707
set @enabled 0
wait 0.2
expect {LOSS} 1 1
""")


def starts(host):
    host.run("start_unprimed_is_held", prime(0) + FIRES + f"""
expect @underprimed 1 1
expect @start_caught 0 0
expect @start_factor 0 0.03
expect {FULL} 1500 5400
set @enabled 0
wait 0.1
expect {FULL} 160325 160325
""", seeds=COLD)
    # The simulator's automatic start cranks without priming and still runs.
    host.run("start_automatic_is_not_held", "cmd sim/operation/auto_start\n" + prime(0) + FIRES + """
expect @start_caught 1 1
expect @start_factor 1 1
""", seeds=COLD)
    host.run("start_primed_catches", prime(4) + FIRES + f"""
expect @flooded 0 0
expect @start_caught 1 1
expect @start_factor 1 1
expect {FULL} 103000 180000
""", seeds=COLD)
    r = host.run("start_flooded_puffs", prime(12) + FIRES + f"""
expect @flooded 1 1
expect @start_caught 0 0
trace puffs.tsv 0.0166 @start_factor
wait 3
trace_off
""", seeds=COLD)
    factor = [row[1] for row in r.trace("puffs.tsv")]
    r.need(max(factor) <= .1201 and min(factor) >= .0199, f"flooded power {min(factor)}..{max(factor)} of the limit")
    r.need(max(factor) - min(factor) > .03, "flooded firing does not pulse")
    # The starter released: the simulator's intake is emptied so the engine
    # stops, and the flooded charge is still there for the clearing crank.
    host.run("start_flooded_stops_and_stays_flooded", prime(12) + FIRES + f"""
set {INTAKE} 0.3
wait 0.1
expect {INTAKE} 0.29 0.31
set {STARTER} 0
wait 0.1
expect {INTAKE} 0 0
expect {FAILURE} 6 6
set {RUNNING} 0
set {SPEED} 10
wait 1
expect {FAILURE} 6 6
set {SPEED} 0
wait 0.5
expect {FAILURE} 0 0
expect @flooded 1 1
expect @prime_s 9 12.5
set {THROTTLE_LEVER} 0.5
set {STARTER} 1
set {SPEED} 20
wait_until @start_quality >= 0.95 8
wait 0.1
expect {INTAKE} 0.274 0.276
""", seeds=COLD)
    # Clearing: cutoff, lever open, keep cranking until the charge is right.
    host.run("start_flooded_clears", prime(12) + f"""
set {THROTTLE_LEVER} 1
set {STARTER} 1
set {SPEED} 20
wait_until @flooded <= 0 30
expect @start_quality 0.95 1
set {RUNNING} 1
set {SPEED} 60
wait 0.3
expect @start_caught 1 1
expect @start_factor 1 1
""", seeds=COLD)
    # Loaded in the air, or relit by the windmilling propeller: never held.
    host.run("start_found_running_is_left_alone", f"""
wait 0.3
expect @start_factor 1 1
expect {FULL} 103000 180000
set {RUNNING} 0
wait 1
set {RUNNING} 1
wait 0.2
expect @start_factor 1 1
""")


def tanks(host):
    def gal(tank, amount):
        return f"set {tank} {amount * KG_PER_GAL:.4f}\n"

    r = host.run("tank_surges_before_it_is_dry", gal(LEFT, .45) + """
wait 2
expect @feed_surge 0 0
""" + gal(LEFT, .2) + """
trace surge_half.tsv 0.0166 @feed_loss
wait 4
trace_off
""" + gal(LEFT, .02) + """
trace surge.tsv 0.0166 @feed_loss
wait 4
trace_off
expect @starved 0 0
""" + f"""
set {SELECTOR} 3
wait 3
expect @feed_loss 0 0.001
expect @feed_surge 0 0.001
""")
    # Half way down the surge range takes a quarter of the full 80 % surge.
    for name, low, high in (("surge_half.tsv", .18, .2001), ("surge.tsv", .65, .8001)):
        loss = [row[1] for row in r.trace(name)]
        r.need(low < max(loss) <= high, f"{name}: surge peaks at {max(loss)}")
        r.need(min(loss) < .05, f"{name}: surge never lets go ({min(loss)})")
    # Run dry, then the other tank: the boost pump clears the air in the lines
    # in under two seconds, the engine-driven pump alone in about eight.
    dry = gal(LEFT, 0) + f"""
set {RUNNING} 0
set {SPEED} 150
wait 1
expect @starved 1 1
expect @feed_air_s 7.9 8
set {SELECTOR} 3
set {RUNNING} 1
"""
    host.run("dry_tank_with_boost", f"wait 0.5\n{dry}set {BOOST} 1\nwait 1.2\nexpect @feed_air_s 0.5 8\n"
                                    "wait 0.9\nexpect @feed_air_s 0 0\nexpect @feed_loss 0 0.001\n")
    host.run("dry_tank_without_boost", f"wait 0.5\n{dry}set {BOOST} 0\nwait 6\nexpect @feed_air_s 1 3\n"
                                       "wait 3\nexpect @feed_air_s 0 0\nexpect @feed_loss 0 0.001\n")
    # The fuller tank is not the selected one: low fuel on the right does
    # nothing while the left one feeds.
    host.run("unselected_tank_is_ignored", gal(RIGHT, 0) + "wait 3\nexpect @feed_loss 0 0\nexpect @starved 0 0\n")


def induction(host):
    host.run("alternate_air_bypasses_a_blocked_filter", f"""
wait 0.5
expect {USED} 0.91 0.92
set @fault/induction_block 1
wait 0.5
expect @induction_opening 0.14 0.16
expect {USED} 0.13 0.14
set {ALT_AIR} 1
wait 0.5
expect @alt_air 1 1
expect @induction_opening 1 1
expect {USED} 0.91 0.92
set {ALT_AIR} 0
set @fault/induction_block 0
wait 0.5
expect {USED} 0.91 0.92
""")
    # Ice forms with the airframe's, only in the cold, and melts when warm.
    host.run("filter_ice", f"""
set {OAT} 10
set {ICE} 0.1
wait 2
expect @filter_ice 0 0
set {ICE} 0
set {OAT} -5
wait 1
set {ICE} 0.1
wait 1
expect @filter_ice 0.55 0.65
expect @induction_blockage 0.55 0.65
set {OAT} 12
set {ICE} 0
wait 40
expect @filter_ice 0 0.05
""")


def oil(host):
    # The same failure at 120, 60 and 10 frames a second gives the same
    # engine: no model may depend on the frame rate.
    damage = {}
    for fps in (120, 60, 10):
        r = host.run(f"oil_pump_failure_{fps}_fps", f"""
wait 1
set {OIL_PUMP} 6
wait 10
expect @oil_psi 0 2
expect @oil_damage 0.001 0.05
wait 110
expect @oil_temp_rise_f 40 90
trace oil.tsv 0.2 @oil_damage @oil_temp_rise_f
wait 0.5
trace_off
""", dt=1 / fps, timeout=120)
        rows = r.trace("oil.tsv")
        damage[fps] = rows[-1][1:] if rows else [0, 0]
        r.need(rows, "no samples")
        for now, want, what in zip(damage[fps], damage[120], ("damage", "temperature rise")):
            r.need(abs(now - want) <= .01 * want, f"{what} {now:.5g} at {fps} fps, {want:.5g} at 120")
    host.run("oil_leak_drains_the_sump", f"""
wait 0.5
expect @oil_qt 5.79 5.81
set @fault/oil_leak_qt_h 60
wait 120
expect @oil_qt 3.75 3.85
set {RUNNING} 0
set {SPEED} 0
wait 60
expect @oil_qt 3.75 3.85
""", timeout=90)


def ownership(host):
    # The plugin holds two overrides. When something else releases one, it
    # must let go of the other as well, then take both back once they have
    # been free for two seconds: an override held by nobody freezes the
    # throttle or the propeller for the rest of the flight.
    for name, released, other in (("pitch_override_released", PITCH, THROTTLE),
                                  ("throttle_override_released", THROTTLE, PITCH)):
        host.run(name, f"""
wait 0.2
expect @coupled 1 1
expect {PITCH} 1 1
expect {THROTTLE} 1 1
set {released} 0
wait 0.1
expect @coupled 0 0
expect {other} 0 0
wait 3
expect @coupled 1 1
expect {PITCH} 1 1
expect {THROTTLE} 1 1
""")

    # Another plugin takes an override that it releases later. The governor
    # stands down without touching it and returns afterwards.
    host.run("foreign_override", f"""
wait 0.2
set @enabled 0
wait 0.1
set {PITCH} 1
set @enabled 1
wait 3
expect @coupled 0 0
expect {PITCH} 1 1
expect {THROTTLE} 0 0
expect @active 1 1
set {PITCH} 0
wait 3
expect @coupled 1 1
expect {THROTTLE} 1 1
""")

    # Power never drops for a frame when the plugin starts with the engine
    # running, or after a pause.
    r = host.run("no_power_dip", f"""
wait 0.2
trace power.tsv 0.0166 {FULL} @active @coupled
wait 1
set sim/time/paused 1
wait 5
set sim/time/paused 0
wait 1
set @enabled 0
wait 0.5
set @enabled 1
wait 1
trace_off
""")
    rows = r.trace("power.tsv")
    r.need(len(rows) > 100, f"only {len(rows)} samples")
    held = [row for row in rows if row[0] < 7.1]
    gone = [row[0] for row in held if not (row[2] and row[3])]
    r.need(not gone, f"the plugin let go for {len(gone)} frames around the pause, first at {gone[:1]} s")
    low = [row for row in rows if row[1] < 100000]
    r.need(not low, f"power limit fell to {min((row[1] for row in low), default=0):.0f} W "
                    f"in {len(low)} samples, first at {low[0][0] if low else 0} s")

    # Time that passes while paused belongs to no model: five minutes paused
    # with a failed oil pump must not age the engine.
    host.run("pause_holds_the_models", f"""
wait 0.5
set {OIL_PUMP} 6
wait 2
set sim/time/paused 1
wait 300
set sim/time/paused 0
wait 0.5
expect @oil_damage 0 0.001
expect @oil_delivery 0.2 0.95
expect {FAILURE} 0 0
""", timeout=90)

    # An engine run without oil pressure seizes. The failure the plugin
    # raised goes away with the plugin's other changes, and on a new flight;
    # one that somebody else set stays.
    seized = f"""
wait 0.5
set {OIL_PUMP} 6
wait_until {FAILURE} >= 1 1200
expect @seized 1 1
expect {FAILURE} 6 6
wait 0.1
expect {LOSS} 10 10
set {OIL_PUMP} 0
"""
    host.run("seizure_cleared_when_disabled", seized + f"""
set @enabled 0
wait 0.2
expect {FAILURE} 0 0
""", timeout=120)
    host.run("seizure_cleared_by_a_new_flight", seized + f"""
cmd sim/operation/reset_flight
wait 0.2
expect {FAILURE} 0 0
expect @seized 0 0
""", timeout=120)
    host.run("foreign_seizure_is_left_alone", f"""
wait 0.5
set {FAILURE} 6
wait 0.5
set @enabled 0
wait 0.2
expect {FAILURE} 6 6
""")

    # One dead magneto: nothing on BOTH, and the engine dies only on that
    # magneto's own position. This aircraft's switch reports 1 for R and 2
    # for L (read in flight after the simulator's right and left commands),
    # the other way round from the simulator's dataref list.
    host.run("dead_left_magneto", f"""
wait 0.5
set @fault/magneto 1
wait 0.5
expect @dead_cylinders 0 0
set {KEY} 1
wait 0.5
expect @dead_cylinders 0 0
set {KEY} 2
wait 0.5
expect @dead_cylinders 4 4
set {KEY} 3
wait 0.5
expect @dead_cylinders 0 0
""")
