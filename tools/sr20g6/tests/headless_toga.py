"""Native reference ownership in the compiled host. There is no AFCS model here."""
AP = "sim/cockpit2/autopilot/"
TARGET = AP+"TOGA_pitch_deg"
MODE = AP+"TOGA_status"
LATERAL = AP+"TOGA_lateral_status"
SERVO = AP+"servos_on"
DIRECTOR = AP+"flight_director_mode"
GROUND = "sim/flightmodel/failures/onground_any"
OVERRIDE = "sim/operation/override/override_autopilot"
PAUSED = "sim/time/paused"
REPLAY = "sim/operation/prefs/replay_mode"
ICAO = "sim/aircraft/view/acf_ICAO"
SEEDS = {k.removeprefix("sim/"): ("int", int(k == AP+"autopilot_has_power")) for k in (
    MODE, LATERAL, SERVO, DIRECTOR, OVERRIDE, GROUND, AP+"autopilot_has_power")}
SEEDS.update({"operation/override/override_planepath": ("int_array", [0]),
              TARGET[4:]: ("float", 0.)})


def choose(ground, original):
    return f"""set {GROUND} {int(ground)}
set {TARGET} {original}
set {MODE} 2
set {LATERAL} 2
set {DIRECTOR} 1
wait 0.2
"""


def scenarios(host):
    parked = "wait 0.5\n"+choose(True, 13)+f"expect {TARGET} 7 7\n"
    flying = "wait 0.5\n"+choose(False, 10)+f"expect {TARGET} 7 7\n"
    host.run("toga_modes", parked+f"""
expect {SERVO} 0 0
expect {MODE} 2 2
set {GROUND} 0
set {LATERAL} 0
wait 0.15
expect {TARGET} 7 7
set {MODE} 0
wait 0.1
expect {TARGET} 13 13
"""+flying+f"""
set {PAUSED} 1
wait 0.2
expect {TARGET} 7 7
set {PAUSED} 0
set {REPLAY} 1
wait 0.25
expect {TARGET} 10 10
set {REPLAY} 0
wait 0.2
expect {TARGET} 10 10
""", seeds=SEEDS)
    host.run("toga_disable", parked+f"""
set @enabled 0
wait 0.3
expect {TARGET} 13 13
set @enabled 1
wait 0.2
expect {TARGET} 13 13
""", seeds=SEEDS)
    host.run("toga_foreign", flying+f"""
set {TARGET} 8
wait 0.3
set {MODE} 0
wait 0.2
expect {TARGET} 8 8
"""+choose(False, 10)+f"expect {TARGET} 10 10\n", seeds=SEEDS)
    # 11934-S57 p. 29. The host supplies an already engaged native
    # pilot AP. An airborne selection changes only the pitch reference.
    coupled = f"""
wait 0.5
set {DIRECTOR} 2
set {SERVO} 1
set {TARGET} 10
wait 0.2
set {MODE} 2
set {LATERAL} 2
wait 0.25
"""
    host.run("toga_coupled", coupled+f"""
expect {TARGET} 7 7
expect {DIRECTOR} 2 2
expect {SERVO} 1 1
set {MODE} 0
wait 0.1
expect {TARGET} 10 10
expect {SERVO} 1 1
""", seeds=SEEDS)
    for axis in ("ptch", "roll"):
        guard = "sim/operation/override/override_flightdir_"+axis
        host.run("toga_external_"+axis, f"set {guard} 1\n"+coupled+f"""
expect {TARGET} 10 10
set {guard} 0
wait 0.25
expect {TARGET} 10 10
""", seeds={**SEEDS, guard[4:]: ("int", 0)})
    host.run("toga_override", "wait 0.5\n"+f"set {OVERRIDE} 1\n"+choose(True, 13)+f"""
expect {TARGET} 13 13
set {OVERRIDE} 0
wait 0.3
expect {TARGET} 13 13
""", seeds=SEEDS)
    host.run("toga_aircraft", flying+f"sets {ICAO} C172\nwait 0.3\nexpect {TARGET} 10 10\n", seeds=SEEDS)
    host.run("toga_reset", parked+f"cmd sim/operation/reset_flight\nwait 1\nexpect {TARGET} 13 13\n",
             seeds=SEEDS)
