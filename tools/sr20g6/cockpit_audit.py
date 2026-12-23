"""Audit the clickable cockpit of a built SR20 G6 against the POH checklists.

Usage: python cockpit_audit.py <aircraft folder> [--xplane <root>] [--json <out>]

Reads the object the .acf flags as the cockpit object, lists every
manipulator (type, commands or datarefs, centre of its click surface in
object metres, unanimated), then checks two things:

1. every command or dataref a manipulator uses exists and can be written:
   X-Plane's own (Resources/plugins/Commands.txt and DataRefs.txt), the
   aircraft's XLua scripts (create_command, create_dataref) or this
   plugin (sr20g6/field/...);
2. every control the POH normal and abnormal checklists ask the pilot to
   operate has a manipulator that reaches it.

It exits 1 when a checklist control has no honoured manipulator or a target
is unrecognised. See avionics.md for the table this prints.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins/sr20g6-field/src"
ELEC = ROOT / "crates/sr20g6-core/src/elec/mod.rs"

# Require these on builds with the cabin panel conversion. Historical builds
# can still be checked with the checklist that applied when they were staged.
VENTS = [
    ("Panel air", "7-63", ("sr20g6/field/vent_panel",)),
    ("Panel and feet", "7-63", ("sr20g6/field/vent_feet",)),
    ("Panel, feet and windshield", "7-63", ("sr20g6/field/vent_split",)),
    ("Windshield", "7-64", ("sr20g6/field/vent_defrost",)),
    ("Recirculate", "7-64", ("sr20g6/field/vent_recirc",)),
    ("Air conditioning", "7-64", ("laminar/sr22/button/air_con_toggle",)),
    ("Temperature", "7-64", ("laminar/sr22/temp_control",)),
    ("Fan selector", "7-63", ("laminar/sr22/fan_speed_right",)),
]

# Section 4 normal procedures and sections 3 and 3A, POH 11934-005. Each
# control is satisfied by any one of the listed targets.
CHECKLIST: list[tuple[str, str, tuple[str, ...]]] = [
    ("BAT 1 switch", "4 Before Starting Engine", ("sim/electrical/battery_1_on",)),
    ("BAT 2 switch", "4 Before Starting Engine", ("sim/electrical/battery_2_on",)),
    ("ALT 1 switch", "4 Before Starting Engine; 3A ALT 1 caution", ("sim/electrical/generator_1_on",)),
    ("ALT 2 switch", "4 Before Starting Engine; 3A ALT 2 caution", ("sim/electrical/generator_2_on",)),
    ("AVIONICS switch", "4 Before Taxiing; 3 smoke and fume", ("sim/systems/avionics_on",)),
    ("Ignition / starter key", "4 Starting Engine; 3 engine failure", ("sim/ignition/ignition_up_1",)),
    ("Throttle", "4 throughout", ("sim/cockpit2/engine/actuators/throttle_beta_rev_ratio",
                                  "sim/cockpit2/engine/actuators/throttle_ratio")),
    ("Mixture", "4 throughout; 3 engine fire", ("sim/cockpit2/engine/actuators/mixture_ratio",)),
    ("Fuel selector", "4 Before Starting Engine; 3 engine failure", ("laminar/sr22/fuel_sel_left",)),
    ("Fuel selector OFF release", "7-40; 3 engine fire", ("sr20g6/field/fuel_release",)),
    ("Boost pump", "4 Before Takeoff; 3 engine partial power loss", ("laminar/sr22/switch/boost_pump_up",)),
    ("Flaps", "4 Before Takeoff, Landing", ("sim/flight_controls/flaps_down",)),
    ("Pitot heat", "4 Before Takeoff; 3 unintentional icing", ("sim/ice/pitot_heat0_on",)),
    ("Alternate induction air", "3 engine partial power loss; 7-32", ("laminar/sr22/alt_air_pull",
                                                                      "sim/altair/alternate_air_on_1")),
    ("Alternate static source", "3A static source blocked; 7-67", ("sim/ice/alternate_static_port",)),
    ("Parking brake", "4 Before Starting Engine, Shutdown", ("sim/flight_controls/park_brake_valve_toggle",)),
    ("CAPS handle", "3 CAPS deployment", ("sr20g6/caps/pull_handle",)),
    ("CAPS cover and pin", "4 Preflight; 3 CAPS deployment", ("sr20g6/caps/toggle_pin",)),
    ("Autopilot engage", "4 Climb; 3A autopilot", ("sim/GPS/g1000n1_ap",)),
    ("Autopilot lateral modes", "4 Climb", ("sim/GPS/g1000n1_hdg", "sim/GPS/g1000n1_nav")),
    ("Autopilot vertical modes", "4 Climb", ("sim/GPS/g1000n1_vs", "sim/GPS/g1000n1_flc")),
    ("Autopilot LVL", "3 spatial disorientation", ("sim/autopilot/return_to_level",)),
    ("AP disconnect / trim interrupt", "3A autopilot or trim failure", ("sim/autopilot/ap_disc_trim_interrupt",)),
    ("Electric pitch trim", "4 Before Takeoff; 3A trim failure", ("sim/flight_controls/pitch_trim_up_elec",)),
    ("Electric roll trim", "3A trim failure", ("sim/flight_controls/aileron_trim_left",)),
    ("NAV lights", "4 Before Taxiing", ("sim/lights/nav_lights_on",)),
    ("Strobe lights", "4 Before Takeoff", ("sim/lights/strobe_lights_on",)),
    ("Landing lights", "4 Before Takeoff", ("sim/lights/landing_01_light_on",)),
    ("INSTRUMENT dimmer", "3A flight displays too dim", ("sim/cockpit2/switches/instrument_brightness_ratio",)),
    ("Display backup", "3A display failure", ("sim/GPS/G1000_display_reversion",)),
    ("Cabin doors", "4 Before Starting Engine", ("sim/flight_controls/door_open_1",)),
    ("Cabin fan / air conditioning", "3 smoke and fume elimination", ("laminar/sr22/fan_speed_right",
                                                                      "laminar/sr22/button/air_con_toggle")),
    ("Audio panel COM select", "3A communications failure", ("sim/audio_panel/transmit_audio_com1",)),
    ("Standby altimeter setting", "4 Before Takeoff; 7-21", ("sr20g6/field/standby_right",)),
    ("Standby control push", "7-21; MD302 guide", ("sr20g6/field/standby_push",)),
    ("Circuit breakers", "3 and 3A, many", ("sr20g6/field/cb_",)),
]

TARGET = re.compile(r"^(?:sim|laminar|sr20g6|xpdr)/\S+$")


def parse_obj(text: str) -> list[dict]:
    """Every manipulator with the triangles it covers."""
    verts: list[tuple[float, float, float]] = []
    idx: list[int] = []
    manips: list[dict] = []
    current: dict | None = None
    # Static part of each open animation: the first translation key. Rotations
    # are left out, so centres inside rotated parts are approximate.
    stack: list[list[float]] = [[0.0, 0.0, 0.0]]
    first_key = False
    for raw in text.splitlines():
        parts = raw.split()
        if not parts:
            continue
        word = parts[0]
        if word == "ANIM_begin":
            stack.append(list(stack[-1]))
        elif word == "ANIM_end" and len(stack) > 1:
            stack.pop()
        elif word == "ANIM_trans":
            stack[-1] = [stack[-1][k] + float(parts[1 + k]) for k in range(3)]
        elif word == "ANIM_trans_begin":
            first_key = True
        elif word == "ANIM_trans_key" and first_key:
            stack[-1] = [stack[-1][k] + float(parts[2 + k]) for k in range(3)]
            first_key = False
        elif word == "VT":
            verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif word == "IDX10":
            idx.extend(int(p) for p in parts[1:11])
        elif word == "IDX":
            idx.append(int(parts[1]))
        elif word == "ATTR_manip_none":
            current = None
        elif word == "ATTR_manip_wheel":
            if current is not None:
                current["wheel"] = float(parts[1])
        elif word.startswith("ATTR_manip_"):
            kind = word[len("ATTR_manip_"):]
            args = parts[1:]
            # The tooltip is free text after the last command or dataref.
            last = max((i for i, a in enumerate(args) if TARGET.match(a)), default=-1)
            targets = [a for a in args[:last + 1] if TARGET.match(a)]
            current = dict(kind=kind, cursor=args[0] if args else "", targets=targets,
                           tooltip=" ".join(args[last + 1:]), tris=[])
            manips.append(current)
        elif word == "TRIS" and current is not None:
            current["tris"].append((int(parts[1]), int(parts[2]), tuple(stack[-1])))
    for m in manips:
        pts = [tuple(v + d for v, d in zip(verts[idx[i]], off))
               for start, count, off in m.pop("tris") for i in range(start, start + count)
               if i < len(idx) and idx[i] < len(verts)]
        m["triangles"] = len(pts) // 3
        m["center"] = [round(sum(p[k] for p in pts) / len(pts), 3) for k in range(3)] if pts else None
    return manips


def cockpit_object(aircraft: Path) -> Path:
    """The object the .acf marks as the cockpit object (flag 2048)."""
    acf = next(aircraft.glob("*.acf"))
    flags, files = {}, {}
    for line in acf.read_text(encoding="latin1").splitlines():
        m = re.match(r"P _obja/(\d+)/_(obj_flags|v10_att_file_stl) (.+)$", line)
        if m:
            (flags if m[2] == "obj_flags" else files)[m[1]] = m[3].strip()
    found = [files[k] for k, v in flags.items() if int(v) & 2048 and k in files]
    if len(found) != 1:
        raise ValueError(f"expected one cockpit object, found {found}")
    return (aircraft / "objects" / found[0]).resolve()


def known(aircraft: Path, xplane: Path | None) -> tuple[set[str], dict[str, bool]]:
    """Commands and datarefs (name -> writable) that exist for this aircraft."""
    commands: set[str] = set()
    datarefs: dict[str, bool] = {}
    if xplane:
        for line in (xplane / "Resources/plugins/Commands.txt").read_text(encoding="latin1").splitlines():
            if line.strip():
                commands.add(line.split()[0])
        for line in (xplane / "Resources/plugins/DataRefs.txt").read_text(encoding="latin1").splitlines():
            cols = line.split("\t")
            if len(cols) >= 3 and "/" in cols[0]:
                datarefs[cols[0]] = cols[2].strip() == "y"
    for lua in aircraft.glob("plugins/xlua/scripts/**/*.lua"):
        text = lua.read_text(encoding="latin1")
        commands.update(re.findall(r'create_command\(\s*"([^"]+)"', text))
        for name in re.findall(r'create_dataref\(\s*"([^"]+)"', text):
            datarefs[name] = True
    for rs in PLUGIN.rglob("*.rs"):
        for key in re.findall(r'"([a-z0-9_]+)"', rs.read_text(encoding="utf-8")):
            commands.add("sr20g6/field/" + key)
    for key in re.findall(r'cb\("([a-z0-9_]+)"', ELEC.read_text(encoding="utf-8")):
        commands.add("sr20g6/field/cb_" + key)
    return commands, datarefs


# Manipulators whose targets are datarefs they write, by kind.
WRITES = {"drag_xy", "drag_axis", "axis_knob", "drag_axis_pix", "axis_switch_up_down",
          "axis_switch_left_right", "toggle", "push", "radio", "delta", "wrap", "drag_rotate"}


def check(manip: dict, commands: set[str], datarefs: dict[str, bool]) -> list[str]:
    """Targets that do not exist or cannot be written."""
    bad = []
    for t in manip["targets"]:
        if manip["kind"] in WRITES:
            if not datarefs.get(re.sub(r"\[\d+\]$", "", t), False):
                bad.append(t)
        elif t not in commands:
            bad.append(t)
    return bad


def audit(aircraft: Path, xplane: Path | None) -> dict:
    obj = cockpit_object(aircraft)
    manips = parse_obj(obj.read_text(encoding="latin1"))
    commands, datarefs = known(aircraft, xplane)
    for m in manips:
        m["unknown"] = check(m, commands, datarefs) if xplane else []
    rows = []
    manifest = aircraft/"field-build.json"
    equipped = ((manifest.is_file() and "climate.py" in json.loads(manifest.read_bytes())["source"])
                or any(t.startswith("sr20g6/field/vent_") for m in manips for t in m["targets"]))
    for control, ref, wanted in [*CHECKLIST, *(VENTS if equipped else [])]:
        hits = [m for m in manips
                if any(re.sub(r"\[\d+\]$", "", t) == w or (w.endswith("_") and t.startswith(w))
                       for t in m["targets"] for w in wanted) and not m["unknown"] and m["triangles"]]
        if control == "Standby altimeter setting":
            hits = [m for m in hits if m["kind"] == "command_knob" and m["targets"] ==
                    ["sr20g6/field/standby_right", "sr20g6/field/standby_left"]]
        if control == "Fan selector":
            hits = [m for m in hits if m["kind"] == "command_knob" and m["targets"] ==
                    ["laminar/sr22/fan_speed_right", "laminar/sr22/fan_speed_left"]]
        rows.append(dict(control=control, poh=ref, manipulators=len(hits),
                         kind=hits[0]["kind"] if hits else "",
                         target=next((t for t in hits[0]["targets"]), "") if hits else "",
                         center=hits[0]["center"] if hits else None))
    gaps = [r["control"] for r in rows if not r["manipulators"]]
    broken = [(m["tooltip"], m["unknown"]) for m in manips if m["unknown"]]
    return dict(object=obj.name, manipulators=manips, checklist=rows, gaps=gaps, broken=broken)


def table(result: dict) -> str:
    lines = ["| Control | POH | Manipulator | Target | Centre (m) |", "| --- | --- | --- | --- | --- |"]
    for r in result["checklist"]:
        where = " ".join(f"{v:.3f}" for v in r["center"]) if r["center"] else ""
        what = f"{r['kind']} ×{r['manipulators']}" if r["manipulators"] else "missing"
        lines.append(f"| {r['control']} | {r['poh']} | {what} | `{r['target']}` | {where} |")
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("aircraft", type=Path)
    p.add_argument("--xplane", type=Path, default=Path(r"D:\X-Plane 12"))
    p.add_argument("--json", type=Path)
    a = p.parse_args(argv)
    result = audit(a.aircraft, a.xplane if a.xplane.is_dir() else None)
    kinds: dict[str, int] = {}
    for m in result["manipulators"]:
        kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    print(f"{result['object']}: {len(result['manipulators'])} manipulators "
          + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())))
    print(table(result))
    for tooltip, bad in result["broken"]:
        print(f"unhonoured: {tooltip or '(no tooltip)'}: {', '.join(bad)}")
    if result["gaps"]:
        print("gaps: " + ", ".join(result["gaps"]))
    if a.json:
        a.json.write_text(json.dumps(result, indent=1), encoding="utf-8", newline="\n")
    return 1 if result["gaps"] or result["broken"] else 0


if __name__ == "__main__":
    sys.exit(main())
