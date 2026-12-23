"""Airframe corrections: propeller installation loss and brake schedule (airframe.md). See headless.py.

The host has no flight model: nothing clears the plugin force between frames
and nothing answers the force or the brake coefficient. The scenarios prove
what the plugin writes and what it hands back.
"""
import math

AXIAL = "sim/flightmodel/forces/faxil_plug_acf"
THRUST = "sim/flightmodel/engine/POINT_thrust[0]"
TAS = "sim/flightmodel/position/true_airspeed"
GROUND = "sim/flightmodel/position/groundspeed"
BRAKE = "sim/aircraft/overflow/acf_brake_co"
RUNNING = "sim/flightmodel/engine/ENGN_running[0]"
SPEED = "sim/flightmodel/engine/ENGN_tacrad[0]"
PAUSED = "sim/time/paused"
REPLAY = "sim/operation/prefs/replay_mode"
ICAO = "sim/aircraft/view/acf_ICAO"

RPM = 2700.0
RAD_S = RPM * math.pi / 30
DIAMETER = 1.8796
SHARE, FADE_FROM, FADE_TO = 0.17, 0.302, 0.495
HOLD, ROLLING, SLOW, FAST = 0.75, 0.269, 0.5, 3.0
FILE_BRAKE = 0.55  # the aircraft file's value

SEEDS = {
    "flightmodel/engine/ENGN_tacrad": ("float_array", [RAD_S]),
    "flightmodel/engine/POINT_thrust": ("float_array", [4000.0]),
    "flightmodel/position/true_airspeed": ("float", 0.0),
    "flightmodel/position/groundspeed": ("float", 0.0),
    "aircraft/overflow/acf_brake_co": ("float", FILE_BRAKE),
    "flightmodel/forces/faxil_plug_acf": ("float", 0.0),
}


def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def loss(thrust, tas, rpm=RPM):
    j = tas / (rpm / 60 * DIAMETER)
    low = SHARE * (1 - smooth((j - FADE_FROM) / (FADE_TO - FADE_FROM)))
    residual = .015 * (1 - smooth((j - .65) / .10))
    # Algebraically equivalent to the quadratic blend in the compiled model.
    extension = max(0., 2*residual-low)**2/(4*residual) if residual else 0.
    return thrust * (low+extension)


def brake(speed):
    if abs(speed) >= 20:
        return ROLLING + (0.215 - ROLLING) * smooth((abs(speed) - 20) / 14)
    return HOLD + (ROLLING - HOLD) * smooth((abs(speed) - SLOW) / (FAST - SLOW))


def band(value, tol=0.5):
    return f"{value - tol:.3f} {value + tol:.3f}"


def scenarios(host):
    thrust_loss(host)
    hand_back(host)
    brakes(host)
    odd_inputs(host)
    flap_drag(host)


def flap_drag(host):
    drag = "sim/aircraft/controls/acf_flap_cd"
    flaps = "sim/cockpit2/controls/flap_system_deploy_ratio"
    seeds = {**SEEDS, drag[4:]: ("float", .0585), flaps[4:]: ("float", .5),
             "aircraft/controls/acf_flap_cl": ("float", .7),
             "aircraft/controls/acf_flap_cm": ("float", -.306)}
    host.run("flap_drag", f"""
wait 0.3
expect {drag} .0439 .0441
expect sim/aircraft/controls/acf_flap_cm -.2501 -.2499
set {flaps} 0.75
wait 0.1
expect {drag} .0529 .0531
expect sim/aircraft/controls/acf_flap_cm -.3251 -.3249
set {flaps} 1
wait 0.1
expect {drag} .0619 .0621
set {REPLAY} 1
wait 0.1
expect {drag} .0584 .0586
set {REPLAY} 0
wait 0.2
expect {drag} .0619 .0621
set {drag} .06
wait 0.2
expect {drag} .0599 .0601
expect sim/aircraft/controls/acf_flap_cl .699 .701
expect sim/aircraft/controls/acf_flap_cm -.307 -.305
""", seeds=seeds)


def thrust_loss(host):
    # Standstill, through the fade, lift-off, the climb range; the force is
    # positive along the aircraft's axial (aft) axis and follows thrust.
    steps = [(0.0, 4000.0), (30.0, 3200.0), (36.0, 3000.0), (38.6, 2900.0), (41.0, 2850.0),
             (43.0, 2800.0), (45.0, 2700.0), (49.4, 2500.0), (55.0, 2350.0),
             (57., 2300.), (60.0, 2200.0), (62.5, 2100.), (64., 2000.), (70., 1800.)]
    script = "wait 0.3\n"
    for tas, thrust in steps:
        want = loss(thrust, tas)
        script += f"""set {TAS} {tas}
set {THRUST} {thrust}
set {AXIAL} 0
wait 0.1
expect @prop_loss_n {band(want)}
expect {AXIAL} {band(want)}
"""
    host.run("loss_profile", script, seeds=SEEDS)
    host.run("loss_through_climb_and_follows_power", f"""
wait 0.3
expect {AXIAL} {band(loss(4000, 0))}
set {TAS} 46
wait 0.1
expect {AXIAL} 59.9 60.1
expect @prop_loss_n 59.9 60.1
set {TAS} 65
wait 0.1
expect {AXIAL} 0 0
expect @prop_loss_n 0 0
set {TAS} 10
set {THRUST} 2000
wait 0.1
expect {AXIAL} {band(loss(2000, 10))}
set {THRUST} -300
wait 0.1
expect {AXIAL} 0 0
""", seeds=SEEDS)
    # The engine stopped and the propeller standing: no thrust to correct.
    host.run("loss_zero_engine_stopped", f"""
wait 0.3
set {RUNNING} 0
set {SPEED} 0
set {THRUST} 0
wait 0.3
expect {AXIAL} 0 0
expect @prop_loss_n 0 0
""", seeds=SEEDS)
    # Nothing clears the force here: repeated frames must not add up, and a
    # value another plugin added stays when the plugin takes its part back.
    own = loss(4000, 0)
    host.run("loss_no_accumulation_foreign_kept", f"""
wait 2
expect {AXIAL} {band(own)}
set {AXIAL} 25
wait 1
expect {AXIAL} {band(own + 25)}
set @enabled 0
wait 0.1
expect {AXIAL} 24.9 25.1
expect @prop_loss_n 0 0
set @enabled 1
wait 0.5
expect {AXIAL} {band(own + 25)}
""", seeds=SEEDS)
    host.run("loss_tunables", f"""
wait 0.3
set @tune/prop_loss 0.1
wait 0.1
expect {AXIAL} {band(400)}
set @tune/prop_loss 0.5
wait 0.1
expect @tune/prop_loss 0.0999 0.1001
set @tune/prop_loss_fade_to 0.2
wait 0.1
expect @tune/prop_loss_fade_to {FADE_TO - 0.001} {FADE_TO + 0.001}
""", seeds=SEEDS)


def hand_back(host):
    """Disabled, replay, another aircraft, a new flight: the plugin's
    force is withdrawn and the aircraft file's brake value is back."""
    running = f"""
wait 0.5
expect {AXIAL} {band(loss(4000, 0))}
expect {BRAKE} {HOLD - 0.001} {HOLD + 0.001}
set {GROUND} 10
wait 0.1
expect {BRAKE} {ROLLING - 0.001} {ROLLING + 0.001}
"""
    back = f"""expect {AXIAL} 0 0
expect @prop_loss_n 0 0
expect {BRAKE} {FILE_BRAKE - 0.0001} {FILE_BRAKE + 0.0001}
expect @brake_co 0 0
"""
    host.run("handback_disabled", running + "set @enabled 0\nwait 0.2\n" + back + f"""
set @enabled 1
wait 0.5
expect {BRAKE} {ROLLING - 0.001} {ROLLING + 0.001}
expect {AXIAL} {band(loss(4000, 0))}
""", seeds=SEEDS)
    host.run("handback_replay", running + f"set {REPLAY} 1\nwait 0.2\n" + back + f"""
set {REPLAY} 0
wait 0.5
expect {BRAKE} {ROLLING - 0.001} {ROLLING + 0.001}
""", seeds=SEEDS)
    # While paused no simulated time passes: the plugin holds every value as
    # it stands, as the engine side does, so nothing jumps on the way out.
    host.run("paused_holds", running + f"""set {PAUSED} 1
wait 1
expect {AXIAL} {band(loss(4000, 0))}
expect {BRAKE} {ROLLING - 0.001} {ROLLING + 0.001}
set {PAUSED} 0
wait 0.3
expect {BRAKE} {ROLLING - 0.001} {ROLLING + 0.001}
expect {AXIAL} {band(loss(4000, 0))}
""", seeds=SEEDS)
    host.run("handback_other_aircraft", running + f"sets {ICAO} C172\nwait 0.3\n" + back, seeds=SEEDS)
    # A new flight: whatever the plugin held is handed back; a running
    # aircraft is corrected again from the next valid frame.
    r = host.run("handback_new_flight", running + f"""
trace reset.tsv 0.0166 {AXIAL} {BRAKE} @prop_loss_n
cmd sim/operation/reset_flight
wait 1
trace_off
expect {BRAKE} {ROLLING - 0.001} {ROLLING + 0.001}
""", seeds=SEEDS)
    rows = r.trace("reset.tsv") if (r.folder / "reset.tsv").is_file() else []
    r.need(rows and all(row[1] is not None and abs(row[1]) < 1e4 for row in rows), "axial force ran away after a reset")


def brakes(host):
    script = "wait 0.3\n"
    for speed in (0.0, 0.4, 1.0, 1.75, 2.5, 3.0, 5.0, 20.0, 27.0, 34.0, 60.0, -0.2, -10.0, -27.0):
        want = brake(speed)
        script += f"set {GROUND} {speed}\nwait 0.1\nexpect {BRAKE} {want - 0.0005} {want + 0.0005}\n"
    script += f"""set @tune/brake_rolling 0.3
set {GROUND} 10
wait 0.1
expect {BRAKE} 0.2995 0.3005
set @tune/brake_hold 0.6
set {GROUND} 0
wait 0.1
expect {BRAKE} 0.5995 0.6005
set @tune/brake_rolling 0.9
wait 0.1
expect @tune/brake_rolling 0.2999 0.3001
set @tune/brake_fast 0.2
set {GROUND} 40
wait 0.1
expect {BRAKE} 0.1999 0.2001
set @tune/brake_fast 0.4
wait 0.1
expect @tune/brake_fast 0.1999 0.2001
"""
    host.run("brake_schedule", script, seeds=SEEDS)
    # A light axle at full braking uses the capped correction. Differential
    # only and zero-speed braking must retain the native schedule.
    host.run("brake_load", f"""
wait 0.3
set {GROUND} 15
set sim/cockpit2/controls/left_brake_ratio 1
set sim/cockpit2/controls/right_brake_ratio 1
wait 0.8
expect @brake_main_n 4999 5001
expect @brake_factor 1.4999 1.5001
expect {BRAKE} {ROLLING*1.5-.0005} {ROLLING*1.5+.0005}
set sim/cockpit2/controls/right_brake_ratio 0
wait 0.1
expect @brake_factor 1 1
set sim/cockpit2/controls/right_brake_ratio 1
set {GROUND} 0
wait 0.1
expect @brake_factor 1 1
expect {BRAKE} 0.7499 0.7501
""", seeds=SEEDS | {
        "flightmodel2/gear/tire_vertical_force_n_mtr": ("float_array", [3000., 2500., 2500.]),
        "cockpit2/controls/left_brake_ratio": ("float", 1.),
        "cockpit2/controls/right_brake_ratio": ("float", 1.),
    })
    # Another writer: the plugin stands down and never overwrites it, also
    # not when it is disabled.
    host.run("brake_foreign_writer", f"""
wait 0.3
set {BRAKE} 0.7
wait 0.3
expect {BRAKE} 0.7 0.7
set {GROUND} 10
wait 0.2
expect {BRAKE} 0.7 0.7
set @enabled 0
wait 0.2
expect {BRAKE} 0.7 0.7
""", seeds=SEEDS)
    # It is published, and the schedule comes back once the value has been
    # the aircraft's own for two seconds.
    host.run("brake_comes_back", f"""
wait 0.3
set {BRAKE} 0.7
wait 0.3
expect @conflict 64 64
set {GROUND} 10
set {BRAKE} {FILE_BRAKE}
wait 1
expect {BRAKE} {FILE_BRAKE - 0.0001} {FILE_BRAKE + 0.0001}
wait 1.5
expect @conflict 0 0
expect {BRAKE} {ROLLING - 0.001} {ROLLING + 0.001}
""", seeds=SEEDS)


def odd_inputs(host):
    # A one-second frame is still a frame (the host refuses longer steps;
    # the plugin's own dt guard is covered by its unit tests).
    host.run("frame_one_second", f"""
wait 3
expect {AXIAL} {band(loss(4000, 0) )}
expect {BRAKE} {HOLD - 0.001} {HOLD + 0.001}
""", seeds=SEEDS, dt=1.0)
    # Out-of-range or absurd simulator values write nothing harmful.
    host.run("absurd_values", f"""
wait 0.3
set {THRUST} 1e30
set {TAS} -50
wait 0.1
expect @prop_loss_n 0 0
expect {AXIAL} 0 0
set {THRUST} 4000
set {SPEED} 1000
wait 0.2
expect {AXIAL} 0 0
set {SPEED} {RAD_S}
set {GROUND} 1e30
wait 0.1
expect {BRAKE} 0.214 0.216
""", seeds=SEEDS)
