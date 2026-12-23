"""A real LVL key edge and the native references on both backup displays.

The compiled plugin receives mode confirmations from this scripted host.
The separate flight test verifies what the simulator actually does.
"""
from headless_underspeed import AP, BACKUP, DIRECTOR, FIXTURE, SERVO, STALL, START, VERTICAL

R = "sim/autopilot/return_to_level"
LEVEL = {
    **FIXTURE,
    (AP+"heading_mode")[4:]: ("int", 0),
    (AP+"sync_hold_roll_deg")[4:]: ("float", 0.),
    (AP+"sync_hold_pitch_deg")[4:]: ("float", 1.),
    (AP+"roll_status")[4:]: ("int", 2),
    (AP+"vvi_status")[4:]: ("int", 0),
    (AP+"vvi_dial_fpm")[4:]: ("float", 0.),
    VERTICAL[4:]: ("int", 3),
}


def modes(result, name, device):
    ink = []
    for surface in result.surfaces(name+".json"):
        if str(surface.get("device")) != device:
            continue
        for c in surface["commands"]:
            args, clip = c["args"], c["clip"]
            if c["op"] != "text" or args["text"] != "LVL":
                continue
            x, y = args["anchor"]
            l, b, r, t = clip
            if not (l <= x < r and b <= y < t):
                continue
            result.need(x+args["advance"] <= r and args["color"] == 0xff00ff00, "LVL bounds or tint")
            ink.append((l, r))
    return ink


def scenarios(host):
    for key, heading in (("sim/GPS/g1000n1_vs", False), ("sim/GPS/g1000n3_vs", True),
                         ("sim/autopilot/vertical_speed", False)):
        # Native VS confirmation is supplied by the host. The first VS
        # press should acquire the current rate. The next one belongs to
        # the stock AP, even when the first selection acquired zero.
        selected = -484 if not heading else 35
        rate = -500 if not heading else 0
        roll = int(not heading)
        script = START+f"""
cmd {R}
wait 0.075
set {VERTICAL} 4
set {AP}vvi_status 2
wait 0.45
expect @afcs_level 1 1
set {AP}heading_mode {int(heading)}
set sim/flightmodel/position/vh_ind_fpm {selected}
wait 0.2
expect @afcs_level_vs 0 0
expect @afcs_level_pitch 1 1
cmd {key}
wait 0.15
expect @afcs_level_vs 1 1
expect @afcs_level_pitch 0 0
expect @afcs_level_roll {roll} {roll}
expect {AP}vvi_dial_fpm {rate} {rate}
set sim/flightmodel/position/vh_ind_fpm 327
cmd {key}
wait 0.1
expect @afcs_level_vs 1 1
expect @afcs_level_roll {roll} {roll}
expect {AP}vvi_dial_fpm {rate} {rate}
expect {SERVO} 1 1
expect {DIRECTOR} 2 2
"""
        r = host.run("level_vs_"+key.split("/")[-1], script, seeds=LEVEL)
        if not r.errors:
            commands = (r.folder/"commands.tsv").read_text(encoding="utf8").splitlines()
            actual = [row.split("\t")[1:] for row in commands[1:]]
            vs, arm = "sim/autopilot/vertical_speed", "sim/autopilot/altitude_arm"
            expected = [[R, "0"], [R, "2"], [vs, "0"], [vs, "2"],
                        [key, "0"], [arm, "0"], [arm, "2"], [key, "2"], [key, "0"], [key, "2"]]
            r.need(actual == expected, f"Unexpected command sequence {actual}")

    for refusal in (True, False):
        script = START+f"""
expect @afcs_level 0 0
set {STALL} 1
cmd {R}
wait 0.12
expect @afcs_level 0 0
expect @afcs_level_blocked 1 1
set {STALL} 0
wait 0.2
cmd {R}
wait 0.1
"""
        if not refusal:
            script += f"set {VERTICAL} 4\nset {AP}vvi_status 2\n"
        script += f"""
wait 0.75
expect @afcs_level {int(not refusal)} {int(not refusal)}
expect @afcs_level_entries {int(not refusal)} {int(not refusal)}
expect @afcs_level_pitch {int(not refusal)} {int(not refusal)}
expect @afcs_level_roll {int(not refusal)} {int(not refusal)}
expect {SERVO} 1 1
expect {DIRECTOR} 2 2
set {AP}vvi_dial_fpm 100
wait 0.2
expect @afcs_level 0 0
expect @afcs_level_roll {int(not refusal)} {int(not refusal)}
expect @afcs_level_pitch 0 0
expect {AP}vvi_dial_fpm 100 100
"""
        host.run("level_refused" if refusal else "level_pilot", script, seeds=LEVEL)
    for heading_first in (True, False):
        first = f"set {AP}heading_mode 1" if heading_first else f"set {VERTICAL} 6"
        second = f"set {VERTICAL} 6" if heading_first else f"set {AP}heading_mode 1"
        script = START+f"""
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait 0.6
draw normal.json
cmd {R}
wait 0.075
set {VERTICAL} 4
set {AP}vvi_status 2
wait 0.45
expect @afcs_level 1 1
draw active.json
{first}
wait 0.45
expect @afcs_level 0 0
expect @afcs_level_roll {int(not heading_first)} {int(not heading_first)}
expect @afcs_level_pitch {int(heading_first)} {int(heading_first)}
draw changed.json
{second}
wait 0.45
expect @afcs_level_roll 0 0
expect @afcs_level_pitch 0 0
draw released.json
set {VERTICAL} 4
set {AP}heading_mode 0
wait 0.2
expect @afcs_level_entries 1 1
expect @afcs_level_roll 0 0
expect @afcs_level_pitch 0 0
"""
        name = "level_draw" if heading_first else "level_roll"
        r = host.run(name, script, seeds=LEVEL, clock="real")
        if not r.errors:
            roll, pitch = (336, 384), (493, 638)
            expected = dict(normal=[], active=[roll, pitch], changed=[pitch if heading_first else roll], released=[])
            for device in ("6", "7"):
                for key, want in expected.items():
                    got = modes(r, key, device)
                    r.need(got == want, f"{key} display {device} LVL cells {got}")
