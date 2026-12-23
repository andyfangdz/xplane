"""A mode key must not re-arm a continuous NO ADC MODES caution.

Script the brief native request and the subsequent return to pitch hold.
This isolates the alert state from the simulator's command interpreter.
"""
from headless_afcs import AP, DIRECTOR, SERVO, START
from headless_cas import C, shows
from headless_comparison import PAIR

ADC = "sim/operation/failures/rel_adc_comp"
MODE = AP+"altitude_mode"


def scenarios(host):
    for mode in (6, 4, 5):
        for ack in (True, False):
            operations = "cmd @cas_ack" if ack else ""
            expected = shows(("NO ADC MODES", C, ack))
            host.run(f"continuous_{mode}_{int(ack)}", START+f"""
set {MODE} 6
set {ADC} 6
wait 0.2
{shows()}
set {MODE} 3
wait 1.5
{shows(("NO ADC MODES", C))}
expect @cas_chimes 1 1
{operations}
wait 0.35
{expected}
set {MODE} {mode}
wait 0.06
{expected}
set {MODE} 3
wait 1.5
{expected}
expect @cas_chimes 1 1
expect @cas_unacked {int(not ack)} {int(not ack)}
expect {SERVO} 1 1
expect {DIRECTOR} 2 2
expect @afcs_releases 0 0
set {ADC} 0
wait 0.4
{shows()}
set {ADC} 6
wait 1.4
{shows(("NO ADC MODES", C))}
expect @cas_chimes 2 2
expect @cas_unacked 1 1
""", seeds=PAIR)
