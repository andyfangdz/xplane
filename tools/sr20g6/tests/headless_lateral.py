"""Timed pilot flight director messages in the compiled plugin.

The host supplies simulated lateral statuses directly. These scenarios
exercise qualification, timing, priority, silence, acknowledgement and
clearing. The live tests use the actual G1000 keys.
"""
from headless_afcs import AP, DIRECTOR, SERVO, START
from headless_cas import A, C, OAT, PAUSED, shows
from headless_comparison import PAIR

BUG = AP+"heading_dial_deg_mag_pilot"
ROLL = AP+"roll_status"
HDG = AP+"heading_status"
MODE = AP+"heading_mode"
FIXTURE = {
    **PAIR, OAT[4:]: ("float", 15.), HDG[4:]: ("int", 0), BUG[4:]: ("float", 48.69),
    MODE[4:]: ("int", 2), ROLL[4:]: ("int", 0),
}


def scenarios(host):
    for coupled in (0, 1):
        pilot = f"""
set {SERVO} {coupled}
set {DIRECTOR} {coupled+1}
"""
        host.run(f"roll_{coupled}", START+pilot+f"""
set {MODE} 0
wait 31
expect @afcs_lateral_time_s 0 0
{shows()}
set {ROLL} 2
wait 28
set {BUG} 185
set {PAUSED} 1
wait 5
{shows()}
expect @afcs_lateral_time_s 27.8 28.1
set {PAUSED} 0
wait 1.6
{shows()}
wait 0.7
{shows(("ROL MODE", A))}
expect @afcs_lateral_time_s 30 30
expect @cas_softkey 1 1
expect @cas_chimes 0 0
cmd @cas_ack
wait 0.25
{shows(("ROL MODE", A, True))}
expect @cas_unacked 0 0
set {MODE} 2
set {ROLL} 0
wait 0.25
{shows()}
expect @afcs_lateral_time_s 0 0
expect {SERVO} {coupled} {coupled}
expect {DIRECTOR} {coupled+1} {coupled+1}
expect @cas_chimes 0 0
expect @afcs_releases 0 0
""", seeds=FIXTURE)
    host.run("cold_priority", START+f"""
set {MODE} 0
set {ROLL} 2
wait 30.45
{shows(("PITOT HEAT REQD", C), ("ROL MODE", A))}
expect @cas_softkey 2 2
expect @cas_chimes 1 1
cmd @cas_ack
wait 0.3
{shows(("ROL MODE", A), ("PITOT HEAT REQD", C, True))}
expect @cas_softkey 1 1
cmd @cas_ack
wait 0.3
expect @cas_unacked 0 0
expect @cas_chimes 1 1
set {MODE} 1
set {ROLL} 0
set {HDG} 2
wait 0.5
{shows(("PITOT HEAT REQD", C, True))}
expect @cas_chimes 1 1
""", seeds={**FIXTURE, OAT[4:]: ("float", 3.)})

    host.run("heading_changes", START+f"""
set {MODE} 1
set {HDG} 2
wait 240
expect @afcs_lateral_time_s 239.7 240.1
set {BUG} 360
wait 299
set {BUG} 0
wait 300
expect @afcs_lateral_time_s 598.7 599.1
{shows()}
wait 1.4
{shows(("HDG MODE", A))}
expect @afcs_lateral_time_s 600 600
expect @cas_chimes 0 0
cmd @cas_ack
wait 1.2
{shows(("HDG MODE", A, True))}
set {BUG} 1
wait .3
expect @afcs_lateral_time_s 0.1 0.4
{shows()}
expect {MODE} 1 1
expect {HDG} 2 2
expect {SERVO} 1 1
expect {DIRECTOR} 2 2
expect @afcs_releases 0 0
expect @cas_chimes 0 0
""", seeds=FIXTURE, dt=.05)
