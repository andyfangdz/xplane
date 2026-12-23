"""Exercise pilot command hooks and both ILS reversion labels in the compiled plugin.

The host supplies the mode inputs. Only the simulator can test tracking.
"""
from headless_underspeed import AP, BACKUP, DIRECTOR, FIXTURE, SERVO, START, VERTICAL

RADIO = "sim/cockpit2/radios/"
NAV = RADIO+"indicators/nav1_"
HSI = RADIO+"indicators/hsi_"
FAIL = "sim/operation/failures/rel_"
PANEL = "sim/GPS/g1000n1_"
FLAG = "flag_from_to_pilot"
GS = "flag_glideslope"
SOURCE = RADIO+"actuators/HSI_source_select_pilot"
SEEDS = {
    **FIXTURE,
    SOURCE[4:]: ("int", 0),
    (NAV+"nav_id")[4:]: ("bytes", "ITST"),
    (RADIO+"actuators/nav1_frequency_hz")[4:]: ("int", 11170),
    (RADIO+"actuators/nav1_obs_deg_mag_pilot")[4:]: ("float", 71.),
    (RADIO+"actuators/hsi_obs_deg_mag_pilot")[4:]: ("float", 71.),
    (NAV+FLAG)[4:]: ("int", 1),
    (HSI+FLAG)[4:]: ("int", 1),
    (AP+"altitude_dial_ft")[4:]: ("float", 7000.),
    (AP+"heading_mode")[4:]: ("int", 2),
    (AP+"nav_status")[4:]: ("int", 2),
    (AP+"approach_status")[4:]: ("int", 2),
    (AP+"glideslope_status")[4:]: ("int", 2),
    VERTICAL[4:]: ("int", 8),
}
BEAM = START+f"""
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait 2.5
expect @ils_tracking 1 1
"""
DROP = f"""
set {AP}heading_mode 0
set {AP}nav_status 0
set {AP}roll_status 2
set {VERTICAL} 3
set {AP}pitch_status 2
set {AP}approach_status 0
set {AP}glideslope_status 0
"""
ARM = f"""
set {AP}altitude_hold_armed 1
set {AP}altitude_hold_status 1
"""
SLOPE = DROP+ARM+f"""
set {FAIL}gls 6
set {NAV}{GS}_mech 1
set {HSI}{GS}_pilot_mech 1
"""
BOTH = DROP+f"""
set {FAIL}nav1 6
set {NAV}{FLAG} 0
set {HSI}{FLAG} 0
"""
END = f"""
expect {DIRECTOR} 2 2
expect {SERVO} 1 1
expect {AP}altitude_dial_ft 7000 7000
expect {AP}glideslope_status 0 0
expect {AP}approach_status 0 0
expect @ils_tracking 0 0
expect @ils_blocked 0 0
"""


def marks(result, name, device, labels):
    words = []
    for surface in result.surfaces(name+".json"):
        if str(surface.get("device")) != device:
            continue
        for cmd in surface["commands"]:
            args = cmd["args"]
            if cmd["op"] != "text" or args["text"] not in ("LOC", "GS", "ROL", "PIT"):
                continue
            x, y = args["anchor"]
            left, low, right, top = cmd["clip"]
            if not (left <= x < right and low <= y < top):
                continue
            text = args["text"]
            expected = (336, 384) if text in ("LOC", "ROL") else (493, 542)
            color = 0xff000000 if text in ("LOC", "GS") else 0xff00ff00
            result.need((left, right) == expected and x+args["advance"] <= right
                        and args["color"] == color, f"{name} {text} bounds or tint")
            words.append(text)
    result.need(sorted(words) == sorted(labels), f"{name} display {device} modes {words}")


def commands(r, expected):
    lines = (r.folder/"commands.tsv").read_text(encoding="utf8").splitlines()
    actual = [row.split("\t")[1:] for row in lines[1:]]
    r.need(actual == [[cmd, phase] for cmd in expected for phase in ("0", "2")],
           f"Unexpected host commands {actual}")


def scenarios(host):
    for mode in ("vs", "nav", "apr", "hdg", "alt", "flc"):
        r = host.run("ils_interrupt_"+mode, BEAM+f"cmd {PANEL}{mode}\n"+SLOPE+"""
wait 0.88
expect @ils_loc_retained 0 0
expect @ils_gs_flash_s 0 0
expect @ils_loc_flash_s 0 0
"""+END, seeds=SEEDS)

        if not r.errors:
            commands(r, [PANEL+mode])

    r = host.run("ils_slope", BEAM+SLOPE+f"""
wait 0.20
expect @ils_loc_retained 0 0
expect @ils_loc_flash_s 0 0
expect @ils_gs_flash_s 9.6 10
set {AP}heading_mode 2
set {AP}nav_status 2
set {AP}roll_status 0
wait 0.2
expect @ils_loc_retained 1 1
set {FAIL}gls 0
wait 11.2
expect @ils_loc_retained 1 1
expect @ils_gs_flash_s 0 0
"""+END, seeds=SEEDS)

    if not r.errors:
        commands(r, [PANEL+"nav"])

    r = host.run("ils_cdi", BEAM+DROP+f"""
set {SOURCE} 2
wait 0.21
"""+ARM+"""
wait 0.5
expect @ils_arms 1 1
expect @ils_loc_retained 0 0
expect @ils_gs_flash_s 0 0
expect @ils_loc_flash_s 0 0
"""+END, seeds=SEEDS)

    arm = "sim/autopilot/altitude_arm"
    if not r.errors:
        commands(r, [arm])

    # The first draw initializes the two graphics surfaces.
    r = host.run("ils_lost", BEAM+"draw normal.json\n"+BOTH+"""
wait 0.28
expect @ils_gs_flash_s 9.6 10
expect @ils_loc_flash_s 9.6 10
draw lost.json
"""+ARM+f"""
wait 0.50
expect @ils_arms 1 1
draw roll.json
cmd {PANEL}vs
wait 0.45
expect @ils_gs_flash_s 0 0
expect @ils_loc_flash_s 8.6 9.2
draw lateral.json
cmd {PANEL}hdg
wait 0.45
expect @ils_gs_flash_s 0 0
expect @ils_loc_flash_s 0 0
draw clear.json
"""+END, seeds=SEEDS, clock="real")
    if not r.errors:
        commands(r, [arm, PANEL+"vs", PANEL+"hdg"])
        for device in ("6", "7"):
            marks(r, "lost", device, ["LOC", "GS"])
            marks(r, "roll", device, ["ROL", "PIT"])
            marks(r, "lateral", device, ["LOC"])
            marks(r, "clear", device, [])
