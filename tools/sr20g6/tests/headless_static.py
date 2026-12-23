"""Alternate static during a blockage, with the compiled plugin on xphost."""
ALT = "sim/cockpit2/switches/alternate_static_air_ratio"
BLOCK = "sim/operation/failures/rel_static"
LOCK = "sim/operation/override/override_ias"
IAS = "sim/cockpit2/gauges/indicators/airspeed_kts_"
TAS = "sim/flightmodel/position/true_airspeed"

START = f"""
set {TAS} 57.617778
set sim/flightmodel/failures/onground_any 0
wait 0.2
expect @ias_active 1 1
expect @kcas 111.99 112.01
expect @kias 110.99 111.01
set {BLOCK} 6
wait 0.1
expect {LOCK} 0 0
expect @ias_active 0 0
expect @kcas 0 0
expect @kias 0 0
"""

CABIN = f"""
wait 0.1
expect {TAS} 57.617 57.619
expect {BLOCK} 6 6
expect {LOCK} 1 1
expect @ias_active 1 1
expect @kcas 111.99 112.01
expect @kias 119.99 120.01
expect {IAS}pilot 119.99 120.01
expect {IAS}copilot 119.99 120.01
expect {IAS}stby 119.99 120.01
"""

YIELD = f"""
wait 0.1
expect {BLOCK} 6 6
expect {LOCK} 0 0
expect @ias_active 0 0
expect @kcas 0 0
expect @kias 0 0
"""


def scenarios(host):
    host.run("alternate_static", START+f"""
set {ALT} 0.999
{YIELD}
set {ALT} 1
{CABIN}
set {ALT} 0
{YIELD}
set {ALT} 1
{CABIN}
set {BLOCK} 0
wait 0.1
expect {LOCK} 1 1
expect {IAS}pilot 119.99 120.01
set {ALT} 0
wait 0.1
expect {IAS}pilot 110.99 111.01
expect {TAS} 57.617 57.619
""")
    host.run("alternate_static_foreign", START+f"""
set {LOCK} 1
set {IAS}pilot 77
set {ALT} 1
wait 0.1
expect {BLOCK} 6 6
expect @ias_active 0 0
expect {LOCK} 1 1
expect {IAS}pilot 77 77
set {LOCK} 0
{CABIN}
set sim/time/paused 1
{CABIN}
set sim/time/paused 0
set sim/operation/prefs/replay_mode 1
{YIELD}
set sim/operation/prefs/replay_mode 0
{CABIN}
""")
    series = START+f"set {ALT} 1\n"+CABIN
    for name, value in (("operation/failures/rel_pitot", 6), ("operation/failures/rel_static2", 6),
                        ("operation/failures/rel_static1_err", 6), ("operation/failures/rel_adc_comp", 6),
                        ("flightmodel/failures/pitot_ice", .02), ("flightmodel/failures/stat_ice", .02)):
        series += f"set sim/{name} {value}\n{YIELD}set sim/{name} 0\n{CABIN}"
    host.run("alternate_static_other_failures", series)
    # No blockage. Check that an invalid or unpowered ADC can't move
    # the other indicators off the aircraft calibration. Use a distinct
    # sentinel on the failed side to detect writes to that gauge.
    for side, selector in (("pilot", "rel_adc_comp"), ("copilot", "rel_adc_comp_2")):
        valid = "pilot" if side == "copilot" else "copilot"
        host.run("isolated_air_data_"+side, START+f"""
set {BLOCK} 0
set sim/operation/failures/{selector} 6
set {IAS}{side} 51
wait 0.2
expect {LOCK} 1 1
expect @ias_active 1 1
expect {IAS}{side} 51 51
expect {IAS}{valid} 110.99 111.01
expect {IAS}stby 110.99 111.01
expect sim/operation/failures/{selector} 6 6
set sim/operation/failures/{selector} 0
wait 0.2
expect {IAS}{side} 110.99 111.01
expect {IAS}{valid} 110.99 111.01
expect {IAS}stby 110.99 111.01
""")

    # Keep the pilot and standby on the POH curve. Move the simulator's
    # raw pressure input and then freeze the second indicator separately.
    raw = "sim/cockpit2/gauges/indicators/calibrated_airspeed_kts_copilot"
    host.run("secondary_instrument", START+f"""
set {BLOCK} 0
set {raw} 132
set sim/operation/failures/rel_static2_err 6
wait 0.2
expect {LOCK} 1 1
expect {IAS}pilot 110.99 111.01
expect {IAS}stby 110.99 111.01
expect {raw} 132 132
expect {IAS}copilot 129.99 130.01
set {raw} 89
wait 0.2
expect {raw} 89 89
expect {IAS}copilot 89.99 90.01
expect {IAS}pilot 110.99 111.01
expect {IAS}stby 110.99 111.01
set sim/operation/failures/rel_static2_err 0
set sim/operation/failures/rel_cop_asi 6
set {IAS}copilot 95
wait 0.2
expect {IAS}copilot 95 95
expect {IAS}pilot 110.99 111.01
expect {IAS}stby 110.99 111.01
set sim/operation/failures/rel_cop_asi 0
wait 0.2
expect {IAS}copilot 110.99 111.01
""")
