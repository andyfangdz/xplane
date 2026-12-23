"""Compiled AFCS annunciator and release checks on a scripted host.

The host does not fly the airplane or model the AP. Every selector, servo
and director readback below is an input. The plugin must observe the inputs
and publish the corresponding state without assuming its command succeeded.
"""
from headless_toga import AP, DIRECTOR, GROUND, OVERRIDE, SEEDS, SERVO

FAIL = "sim/operation/failures/rel_"
NATIVE = AP+"autopilot_disconnect"
BACKUP = "sim/cockpit2/EFIS/G1000_reversionary_mode"
OFF = "sim/autopilot/ap_disc_trim_interrupt"
WORDS = ("PTCH", "ROLL", "PTRM", "AFCS", "PFT")
FIXTURE = {
    **SEEDS, GROUND[4:]: ("int", 0),
    "cockpit2/EFIS/G1000_reversionary_mode": ("int_array", [0, 0]),
    "cockpit2/autopilot/autopilot_source": ("int", 0),
    "cockpit2/autopilot/autopilot_disconnect": ("int", 0),
}
START = f"""
wait 1
expect @active 1 1
expect @eis_selected 1 1
expect @eis_registered 1 1
expect @afcs_faults 0 0
expect @ap_disc_cause 0 0
set {DIRECTOR} 2
set {SERVO} 1
wait 0.55
"""


def equipment(r, name, device, white=False):
    bg, ink = (0xffffffff, 0xff000000) if white else (0xff0000ff, 0xffffffff)
    # The host records all text submissions for every scissor rectangle.
    # Count only the pass where the glyphs actually lie inside its clip.
    out = []
    backgrounds = 0
    target = [169, 687, 236, 707]
    for surface in r.surfaces(name+".json"):
        if str(surface.get("device")) != device:
            continue
        for c in surface["commands"]:
            args, clip = c["args"], c["clip"]
            if c["op"] == "polygon" and clip == target and args["color"] == bg:
                backgrounds += args["points"] == [[169, 707], [169, 687], [236, 687], [236, 707]]
            if c["op"] != "text" or args["text"] not in WORDS:
                continue
            x, y = args["anchor"]
            if clip[0] <= x < clip[2] and clip[1] <= y < clip[3]:
                r.need(clip == target and args["color"] == ink
                       and x+args["advance"] <= clip[2], f"{name} misplaced text on {device}")
                out.append(args["text"])
    r.need(backgrounds == len(out), f"{name} display {device} has {backgrounds} backgrounds for {out}")
    return out


def priority(host):
    sequence = [
        ("pitch", f"set {FAIL}servo_elev 6", 1, "PTCH"),
        ("roll", f"set {FAIL}servo_ailn 6", 3, "ROLL"),
        ("trim", "cmd @cb_pitch_trim", 7, "PTRM"),
        ("system", "cmd @cb_ap_servos", 15, "AFCS"),
        ("service", "cmd @cb_ap_servos", 7, "PTRM"),
        ("trim_back", "cmd @cb_pitch_trim", 3, "ROLL"),
        ("roll_back", f"set {FAIL}servo_ailn 0", 1, "PTCH"),
        ("restored", f"set {FAIL}servo_elev 0", 0, ""),
    ]
    script = f"""
wait 1
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait 0.5
draw warm.json
"""
    for name, action, mask, _ in sequence:
        script += f"{action}\nwait 0.45\nexpect @afcs_faults {mask} {mask}\ndraw {name}.json\n"
    script += "expect @ap_disc_events 0 0\nexpect @afcs_releases 0 0\n"
    r = host.run("afcs_priority", script, seeds=FIXTURE, clock="real")
    if not r.errors:
        for name, _, _, word in sequence:
            for device in ("6", "7"):
                actual = equipment(r, name, device)
                r.need(actual == ([word] if word else []),
                       f"{name} display {device} expected {word!r}, got {actual}")


def preflight(host):
    ground = {
        **FIXTURE, GROUND[4:]: ("int", 1),
        "cockpit/gyros/gyr_spin": ("float_array", [1, 1]),
        "cockpit/gyros/gyr_flag": ("int_array", [0, 0]),
    }
    cycle = """
wait 1
expect @afcs_pft_state 4 4
expect @afcs_pft_passes 0 0
cmd @cb_ap_servos
wait 0.35
expect @afcs_pft_state 0 0
expect @afcs_faults 8 8
cmd @cb_ap_servos
wait 0.25
expect @afcs_pft_state 1 1
expect @afcs_faults 0 0
"""
    r = host.run("afcs_parked_repair", START+f"""
draw warm.json
wait 0.3
cmd @cb_ap_servos
set {SERVO} 0
wait 0.06
expect {DIRECTOR} 2 2
expect @afcs_releases 0 0
set {DIRECTOR} 1
wait 0.2
expect @afcs_releases 1 1
expect @ap_disc_cause 4 4
expect @afcs_faults 8 8
cmd @cb_gia1
wait 0.4
draw one.json
cmd @cb_gia2
wait 0.4
draw neither.json
expect @afcs_faults 8 8
expect @ap_disc_events 1 1
expect @ap_disc_cause 4 4
cmd {OFF}
wait 0.1
expect @ap_disc_cause 0 0
expect @ap_disc_ack 1 1
cmd @cb_gia1
cmd @cb_gia2
cmd @cb_ap_servos
wait 1.6
expect @afcs_pft_state 2 2
cmd sim/GPS/g1000n1_ap
expect @afcs_pft_inhibits 1 1
expect {SERVO} 0 0
expect {DIRECTOR} 1 1
expect @afcs_release_blocked 0 0
""", seeds=ground, clock="real")
    if not r.errors:
        for shot in ("one", "neither"):
            r.need(any(str(s.get("device")) == "6" and s["commands"] for s in r.surfaces(shot+".json")),
                   f"Missing PFD surface at {shot}")
        r.need(equipment(r, "one", "6") == ["AFCS"], "Missing AFCS with one GIA")
        r.need(not equipment(r, "neither", "6"), "Equipment status survived three breaker outage")
    host.run("afcs_controller_shutdown", START+f"""
cmd @cb_keypads
set {AP}autopilot_has_power 0
wait 0.08
expect @afcs_release_blocked 0 0
set {SERVO} 0
set {DIRECTOR} 0
set {NATIVE} 1
wait 0.12
expect @ap_disc_cause 4 4
cmd {OFF}
set {NATIVE} 0
cmd @cb_keypads
set {AP}autopilot_has_power 1
wait 0.5
expect @afcs_release_blocked 0 0
expect @afcs_releases 0 0
expect @ap_disc_cause 0 0
expect @afcs_pft_state 4 4
expect @afcs_pft_passes 0 0
""", seeds=FIXTURE)
    host.run("afcs_pft_power", cycle+f"""
wait 1
expect @afcs_pft_state 2 2
expect @afcs_pft_passes 0 0
cmd sim/GPS/g1000n1_ap
cmd sim/GPS/g1000n3_ap
cmd sim/autopilot/servos_on
cmd sim/autopilot/servos_toggle
expect @afcs_pft_inhibits 4 4
set {OVERRIDE} 1
cmd sim/autopilot/servos_on
set {OVERRIDE} 0
set {SERVO} 1
cmd sim/autopilot/servos_toggle
set {SERVO} 0
expect @afcs_pft_inhibits 4 4
wait 11.9
expect @afcs_pft_state 3 3
expect @afcs_pft_passes 1 1
expect @afcs_pft_alerts 1 1
expect @afcs_pft_failures 0 0
wait 2
expect @afcs_pft_state 4 4
cmd sim/GPS/g1000n1_ap
expect @afcs_pft_inhibits 4 4
expect @ap_disc_events 0 0
expect @ap_disc_pulses 0 0
expect {SERVO} 0 0
expect {DIRECTOR} 0 0
""", seeds=ground)
    host.run("afcs_pft_alignment", cycle+"""
set sim/cockpit/gyros/gyr_spin[0] 0.95
set sim/cockpit/gyros/gyr_flag[1] 1
wait 8
expect @afcs_pft_state 1 1
set sim/cockpit/gyros/gyr_flag[1] 0
wait 1.1
expect @afcs_pft_state 2 2
cmd @cb_audio
wait 15
expect @afcs_pft_state 4 4
expect @afcs_pft_passes 1 1
expect @afcs_pft_alerts 0 0
cmd @cb_audio
wait 2
expect @afcs_pft_alerts 0 0
""", seeds=ground)
    r = host.run("afcs_pft_labels", f"""
set {BACKUP}[0] 1
set {BACKUP}[1] 1
wait 0.5
draw warm.json
"""+cycle+f"""
draw waiting.json
wait 1
expect @afcs_pft_state 2 2
draw testing.json
cmd {OFF}
wait 0.5
expect @afcs_pft_state 5 5
expect @afcs_pft_failures 1 1
expect @afcs_pft_alerts 1 1
draw failed.json
cmd sim/GPS/g1000n1_ap
cmd {OFF}
wait 0.4
expect @afcs_pft_inhibits 1 1
expect @afcs_pft_state 5 5
expect @afcs_pft_alerts 1 1
cmd @cb_ap_servos
wait 0.4
cmd @cb_ap_servos
wait 1.5
expect @afcs_pft_state 2 2
draw repeat.json
""", seeds=ground, clock="real")
    if not r.errors:
        for name, word, white in (("waiting","AFCS",False), ("testing","PFT",True),
                                  ("failed","PFT",False), ("repeat","PFT",True)):
            for device in ("6", "7"):
                got = equipment(r, name, device, white)
                r.need(got == [word], f"{name} display {device} expected {word}, got {got}")


def scenarios(host):
    preflight(host)
    priority(host)
    for state, expected in [(0, 8), (1, 8), (6, 0)]:
        host.run(f"afcs_stall_signal_{state}", START+f"""
set {FAIL}stall_warn {state}
wait 0.15
set sim/cockpit2/annunciators/stall_warning 1
set {NATIVE} 1
set {SERVO} 0
set {DIRECTOR} 1
wait 0.2
expect @ap_disc_cause {expected} {expected}
expect @afcs_releases 0 0
expect @afcs_release_blocked 0 0
""", seeds=FIXTURE)
    host.run("afcs_refused", START+f"""
set {FAIL}servo_elev 6
wait 2
expect @afcs_release_blocked 1 1
expect @afcs_releases 0 0
expect @afcs_faults 1 1
expect {DIRECTOR} 2 2
expect {SERVO} 1 1
expect @ap_disc_cause 0 0
set {FAIL}servo_elev 0
wait 0.2
expect @afcs_faults 0 0
""", seeds=FIXTURE)
    host.run("afcs_external", START+f"""
set {OVERRIDE} 1
set {FAIL}servo_ailn 6
wait 0.18
expect @afcs_release_blocked 1 1
set {OVERRIDE} 0
wait 1
expect @afcs_release_blocked 1 1
expect @afcs_releases 0 0
expect @ap_disc_events 0 0
""", seeds=FIXTURE)
    host.run("afcs_no_native_sound", START+f"""
set {FAIL}servo_ailn 6
wait 0.10
expect @ap_disc_cause 0 0
expect @afcs_releases 0 0
set {SERVO} 0
set {DIRECTOR} 1
wait 0.15
expect @afcs_releases 1 1
expect @afcs_release_blocked 0 0
expect @ap_disc_events 1 1
expect @ap_disc_cause 4 4
set {FAIL}servo_ailn 0
wait 6
expect @afcs_faults 0 0
expect @ap_disc_cause 4 4
expect @ap_disc_pulses 1 18
cmd {OFF}
wait 0.2
expect @ap_disc_cause 0 0
expect @ap_disc_ack 1 1
expect {DIRECTOR} 1 1
expect {SERVO} 0 0
""", seeds=FIXTURE)
    host.run("afcs_ack_before_repair", START+f"""
cmd @cb_ap_servos
set {SERVO} 0
set {NATIVE} 1
wait 0.15
expect @afcs_faults 8 8
expect @ap_disc_events 1 1
expect @ap_disc_cause 4 4
set {DIRECTOR} 1
wait 0.15
expect @afcs_releases 1 1
expect @ap_disc_pulses 0 0
cmd {OFF}
wait 0.1
expect @ap_disc_ack 1 1
expect @afcs_faults 8 8
expect @ap_disc_cause 0 0
set {NATIVE} 0
cmd @cb_ap_servos
wait 0.4
expect @afcs_faults 0 0
expect @ap_disc_pulses 0 0
expect {SERVO} 0 0
""", seeds=FIXTURE)
