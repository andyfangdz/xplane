"""COURSE SEL against the compiled plugin. Only the host sets the inputs."""
from headless_lateral import AP, BUG, DIRECTOR, FIXTURE, HDG, MODE, PAUSED, ROLL, SERVO, START

NAV = AP+"nav_status"
SOURCE = "sim/cockpit2/radios/actuators/HSI_source_select_pilot"
COURSE = "sim/cockpit2/radios/actuators/hsi_obs_deg_mag_pilot"
DOTS = "sim/cockpit2/radios/indicators/hsi_hdef_dots_pilot"
FLAG = "sim/cockpit2/radios/indicators/hsi_flag_from_to_pilot"
TRACK = "sim/cockpit2/gauges/indicators/ground_track_mag_pilot"
SEEDS = {**FIXTURE, **{k[4:]: ("int", 0) for k in (
    NAV, SOURCE, FLAG, AP+"gpss_status", AP+"approach_status", AP+"glideslope_status",
    "sim/operation/override/override_navneedles")},
    COURSE[4:]: ("float", 30.), TRACK[4:]: ("float", 49.), DOTS[4:]: ("float", -2.5)}
SET = f"""
set {MODE} 0
set {ROLL} 2
set {FLAG} 1
wait .65
expect @cas_advisories 0 0
set {NAV} 1
"""
ADVISORY = """
expect @cas_advisories 1 1
expect @cas_line_0 137 137
expect @cas_line_1 0 0
expect @cas_softkey 1 1
expect @cas_chimes 0 0
"""


def scenarios(host):
    for source in (0, 1):
        host.run(f"vor{source+1}", START+f"""
set {SOURCE} {source}
{SET}
wait .3
set {PAUSED} 1
wait 2.
expect @cas_advisories 0 0
set {PAUSED} 0
wait .4
{ADVISORY}
cmd @cas_ack
wait .3
expect @cas_line_0 1137 1137
expect @cas_unacked 0 0
expect @cas_chimes 0 0
set {COURSE} 355
set {DOTS} 2.5
wait .8
expect @cas_advisories 0 0
set {TRACK} 345
wait .7
{ADVISORY}
set {FLAG} 0
wait .3
expect @cas_advisories 0 0
set {FLAG} 2
wait .7
{ADVISORY}
set {ROLL} 0
set {MODE} 1
set {HDG} 2
wait .7
expect @cas_line_0 0 0
expect {COURSE} 355 355
expect {BUG} 48 49
expect {SOURCE} {source} {source}
expect {NAV} 1 1
expect {SERVO} 1 1
expect {DIRECTOR} 2 2
expect @afcs_releases 0 0
expect @cas_chimes 0 0
""", seeds=SEEDS)
    host.run("capture", START+SET+f"""
wait .25
set {NAV} 2
set {MODE} 2
set {ROLL} 0
wait .7
expect @cas_advisories 0 0
expect @cas_unacked 0 0
expect @cas_chimes 0 0
expect {NAV} 2 2
expect {SERVO} 1 1
""", seeds=SEEDS)
