"""Keep the modelled control tubes, switches and click surfaces together.

Input is the hash-checked local donor. Geometry changes only, in OBJ meters.
See geometry.md for the distinct sources of the neutral angles and travel.
"""

from collections import Counter
import math


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Unexpected yoke animation")
    return text.replace(old, new)


def linkage(text):
    """Use the same key frames in the two interiors and the cockpit object."""
    if any(text.count("sim/cockpit2/controls/total_"+axis+"_ratio") != 2 for axis in ("pitch", "roll")):
        raise ValueError("Missing yoke inputs")
    # Grip centerlines are canted relative to the exported rotation frames.
    # Re-index each handle to about 45 degrees from vertical at zero input.
    for positive, negative, neutral in (("64.999768", "-9.9998324", 40.),
                                        ("-9.9998324", "-69.999972", -44.2)):
        def keys(a, b):
            return f"\tANIM_rotate_key\t1\t{a}\n\tANIM_rotate_key\t-1\t{b}\n"
        text = replace(text, keys(positive, negative), keys(neutral+45., neutral-45.))
    # Both tubes translate from their mounting positions. Center the T.O.
    # mark against the bolster tab at the model's takeoff trim setting.
    for xy, z, forward, aft in (("-0.49691999\t1.41809", -.88387001, "-0.87384999", "-0.80923998"),
                                ("0.49693999\t1.41671", -.88749999, "-0.87730998", "-0.81257999")):
        for key, old in ((-1, forward), (1, aft)):
            prefix = f"\t\tANIM_trans_key\t{key}\t{xy}\t"
            text = replace(text, prefix+old+"\n", prefix+f"{z+.033262+key*.075:.8f}\n")
    return text


def indexed(text):
    lines = text.split("\n")
    vertices, indices = [], []
    for i, line in enumerate(lines):
        if line.startswith("VT\t"):
            vertices.append(i)
        elif line.startswith(("IDX10\t", "IDX\t")):
            indices.extend(map(int, line.split()[1:]))
    references = Counter(indices)
    return lines, vertices, indices, references


def shafts(text):
    """Extend the buried ends. Move the two printed scales without stretching them."""
    lines, vertices, indices, references = indexed(text)
    for start, expected in ((404973, 37), (394596, 25)):
        local = Counter(indices[start:start+10377])
        extended = marks = 0
        for k, count in local.items():
            line = vertices[k]
            fields = lines[line].split()
            z = float(fields[3])
            if z >= .15:
                continue
            if references[k] != count:
                raise ValueError("Yoke shares a vertex with another part")
            if -.006 < z < 0:
                dz = -.065
                extended += 1
            elif .008 < z < .145 and float(fields[8]) > .98:
                dz = .009
                marks += 1
            else:
                raise ValueError("Unexpected yoke tube or decal location")
            fields[2] = f"{float(fields[2])+dz*.00023:.9f}"
            fields[3] = f"{z+dz:.9f}"
            lines[line] = "\t".join(fields)
        if extended != expected or marks != 4:
            raise ValueError("Yoke shaft vertex count changed")
    return "\n".join(lines)


def low_hulls(text):
    """Let a ray to the trim hat reach it from either pilot eye."""
    lines, vertices, indices, references = indexed(text)
    for start in (4788, 4914):
        local = Counter(indices[start:start+126])
        if len(local) < 24:
            raise ValueError("Missing yoke drag region")
        for k, count in local.items():
            if count != references[k]:
                raise ValueError("Yoke drag surface shared with other controls")
            record = vertices[k]
            fields = lines[record].split()
            y = float(fields[2])
            if y > .072:
                fields[2] = f"{.072+.35*(y-.072):.8f}"
                lines[record] = "\t".join(fields)
    return "\n".join(lines)


def switches(mesh, pilot):
    """Local grip coordinates, in millimeters relative to each moving assembly."""
    x, y, z = (6.45, 144.4, 208.85) if pilot else (-1.85, 146.1, 212.5)
    result = mesh.target("sim/autopilot/ap_disc_trim_interrupt", "AP DISC / trim interrupt",
                         [(x+u, y-.338*v, z+.941*v) for u, v in
                          ((-11, -11), (11, -11), (11, 11), (-11, 11))])
    x, y, z = (9.29, 129.41, 238.88) if pilot else (2.03, 131.25, 242.44)
    for name, desc, dx, dy in (("pitch_trim_down_elec", "Trim nose down", 0, 1),
                               ("pitch_trim_up_elec", "Trim nose up", 0, -1),
                               ("aileron_trim_left", "Trim left", -1, 0),
                               ("aileron_trim_right", "Trim right", 1, 0)):
        wedge = [(0, 0), (dx-dy, dy+dx), (dx+dy, dy-dx)]
        result += mesh.target("sim/flight_controls/"+name, desc,
                              [(x+13*u, y+8.49*v, z-9.84*v) for u, v in wedge])
    return result


def index_marks(mesh):
    """The line on each tab turns with the tube but does not slide with the grip."""
    # Angles are from vertical in the rotating frame. At zero yoke input
    # the centers of the two fixed 0 marks are at -6.84 and -6.57 degrees.
    light = (233/4096, 1-2242/4096)
    for start, aft, left, right in (
        (415350, 116.90, (-48.8, 14.79), (-44.8, 15.22)),
        (415668, 120.53, (35.7, 14.83), (39.6, 15.57)),
    ):
        def point(pair, z, inset=0.):
            degrees, radius = pair
            a = math.radians(degrees)
            r = (radius-inset)/1000
            return r*math.sin(a), r*math.cos(a), z/1000
        first = len(mesh.indices)
        mesh.face([point(left, aft-24), point(left, aft),
                   point(right, aft), point(right, aft-24)], light)
        mesh.face([point(left, aft), point(left, aft, 2.2),
                   point(right, aft, 2.2), point(right, aft)], light)
        mesh.add(f"TRIS\t{start} 318\n", mesh.draw(first))


def animate_switches(text):
    """Animate visible caps only. Leave the sockets and cursor regions fixed."""
    for first, count, cap, center, tilt in (
        (315453, 4968, 315465, (.00929, .12941, .23888), .060),
        (310167, 5286, 310167, (.00203, .13125, .24244), .023),
    ):
        def xyz(values):
            return " ".join(f"{x:.8f}" for x in values)

        def tris(index, size):
            return f"\t\t\tTRIS\t{index} {size}\n" if size else ""

        def translate(shift):
            return f"\t\t\tANIM_trans\t{xyz(shift)} {xyz(shift)}\n"

        # Tangent plane of the existing trim cap. Angular displacement
        # and button stroke are appearance estimates. No actuator writes.
        c = math.sqrt(1-tilt**2)
        n = (tilt*.757, c*.757, .653)
        u, v = (c, -tilt, 0.), (tilt*.653, c*.653, -.757)
        pivot = tuple(p-.004*d for p, d in zip(center, n))
        push = xyz(-.00125*d for d in (tilt, .94*c, .338))
        red = (tris(first, cap-first) + tris(cap, 432) + tris(cap+756, 432)
               + "\t\t\tANIM_begin\n"
               + f"\t\t\tANIM_trans\t0 0 0 {push} 0 1 sr20g6/field/disconnect_held\n"
               + tris(cap+432, 324) + tris(cap+1188, 642) + "\t\t\tANIM_end\n")
        hat = ("\t\t\tANIM_begin\n" + translate(pivot)
               + f"\t\t\tANIM_rotate\t{xyz(u)} -8 8 -1 1 sr20g6/field/pitch_rocker\n"
               + f"\t\t\tANIM_rotate\t{xyz(v)} -8 8 -1 1 sr20g6/field/roll_rocker\n"
               + translate(tuple(-p for p in pivot)) + tris(cap+1830, 3126)
               + "\t\t\tANIM_end\n" + tris(cap+4956, first+count-cap-4956))
        text = replace(text, tris(first, count), red+hat)
    return text


WATCH_SWITCHES = """
-- Both grips show the command. The simulator does not identify the
-- originating hand. These wrappers never send or replace a command.
sr20_pitch_rocker = create_dataref("sr20g6/field/pitch_rocker", "number")
sr20_roll_rocker = create_dataref("sr20g6/field/roll_rocker", "number")
sr20_disc = create_dataref("sr20g6/field/disconnect_held", "number")
local held = {}
local function clear_switches()
    held = {up=0, down=0, left=0, right=0, disc=0}
    sr20_pitch_rocker = 0
    sr20_roll_rocker = 0
    sr20_disc = 0
end
local function watch_switch(name, key)
    wrap_command(name, function(phase)
        if IN_REPLAY == 1 then return end
        held[key] = phase == 2 and 0 or 1
        sr20_pitch_rocker = held.up - held.down
        sr20_roll_rocker = held.right - held.left
        sr20_disc = held.disc
    end, function() end)
end
clear_switches()
watch_switch("sim/flight_controls/pitch_trim_up_elec", "up")
watch_switch("sim/flight_controls/pitch_trim_down_elec", "down")
watch_switch("sim/flight_controls/aileron_trim_left", "left")
watch_switch("sim/flight_controls/aileron_trim_right", "right")
watch_switch("sim/autopilot/ap_disc_trim_interrupt", "disc")
"""
