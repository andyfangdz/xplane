"""Optional lighting, SR20 POH pp. 7-57/58. Local OBJ8 coordinates in metres.

The lamp locations follow the current cabin, steps and centre dome. Switch
dimensions, layout and light output are estimates. The default aircraft's
four aimable reading lamps remain independent of this circuit.
"""
import re

FIELD = "sr20g6/field/"
POSITIONS = ((-18, "OFF"), (0, "AUTO"), (18, "ON"))
# Own both the fixture material and its spill, or leave both to the donor.
ENABLED = "0.5 1.5 " + FIELD + "enabled"


def targets(mesh):
    block = "\tANIM_begin\n\tANIM_show\t" + ENABLED + "\n\tATTR_draw_disable\n"
    for x, mode in POSITIONS:
        block += mesh.target(FIELD + "cabin_light_" + mode.lower(), "Cabin lights " + mode,
                             [(x+u, 1_988, z) for u, z in
                              ((-9, 104), (9, 104), (9, 142), (-9, 142))])
    return block + "\tATTR_manip_none\n\tATTR_draw_enable\n\tANIM_end\n"


def selector(mesh):
    """Three detents. A recessed track, ribbed cap, index and fixed legends."""
    start = len(mesh.indices)
    black, trim, edge, white = ((u/4096, 1-v/4096) for u, v in
                                ((1100, 2600), (1130, 2620), (1150, 2630), (233, 2242)))

    def face(x, z, width, height, y):
        return [((x+u*width/2)/1000, y/1000, (z+v*height/2)/1000)
                for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    def bevel(x, z, w, h, y, end, slope, colour):
        a = face(x, z, w, h, y)
        b = face(x, z, w - slope*2, h - slope*2, end)
        for i in range(4):
            mesh.face([a[i-1], a[i], b[i], b[i-1]], colour)
        mesh.face(b, colour)

    bevel(0, 123, 62, 39, 2018, 2003, 2, trim)
    mesh.face(face(0, 130, 52, 14, 2002.8), black)
    glyphs = dict(A="25755", F="74644", N="57775", O="75557", T="72222", U="55557")
    for x, mode in POSITIONS:
        for j, char in enumerate(mode):
            for v, mask in enumerate(glyphs[char]):
                for u in range(3):
                    if int(mask) & (4 >> u):
                        pos = x + (j - (len(mode)-1)*.5)*4 + u - 1
                        mesh.face(face(pos, 112+v, 1, 1, 2002.8), white)
        mesh.face(face(x, 119, .8, 3, 2002.8), white)
    fixed = mesh.draw(start)
    start = len(mesh.indices)
    bevel(0, 130, 14, 15, 2003, 1993, 1, edge)
    for x in (-4, -2, 2, 4):
        bevel(x, 130, 1.3, 11, 1993, 1991, .35, trim)
    mesh.face(face(0, 129, 1, 10, 1992.8), white)
    return (fixed + "\tANIM_begin\n"
            "\tANIM_trans\t-0.018 0 0 0.018 0 0 0 2 " + FIELD + "cabin_light_mode\n"
            + mesh.draw(start) + "\tANIM_end\n")


def spills():
    def lamp(x, y, z, size, cone, intensity):
        return (f"\tLIGHT_SPILL_CUSTOM\t{x} {y} {z} 0.87 0.56 0.32 {intensity} "
                f"{size} 0 -1 0 {cone} none\n")

    def group(name, lamps):
        return ("\tANIM_begin\n\tANIM_show\t0.5 1.5 " + FIELD + name + "_lit\n"
                + "".join(lamps) + "\tANIM_end\n")

    sides = (-1, 1)
    return (group("dome", [lamp(0, 1.993, .232, 1.5, .43, .8)] +
                  [lamp(x*.28, y, z, .56, .44, .55) for x in sides
                   for y, z in ((1.18, -.81), (1.12, .31))])
            + group("steps", [lamp(x*.68, .835, .94, .65, .63, .8) for x in sides])
            + group("baggage", [lamp(x*.18, 1.73, 1.19, 1.05, .48, .7) for x in sides]))


def install(mesh):
    switch = selector(mesh)
    old = ("\tATTR_light_level\t0\t1\tsim/flightmodel2/lights/"
           "generic_lights_brightness_ratio[4]\t1750\n\tTRIS\t576912 4032\n")
    fixture = "\tATTR_light_level\t0\t1\t" + FIELD + "dome_lit\t1750\n\tTRIS\t576912 4032\n"
    lamp = re.findall(r"^\tLIGHT_PARAM\tairplane_generic_pm .*? 4 53cd .*\n", mesh.obj, re.M)
    if len(lamp) != 1 or mesh.obj.count(old) != 1:
        raise ValueError("Unexpected interior dome fixture")
    native = "\tANIM_begin\n\tANIM_hide\t" + ENABLED + "\n"
    custom = "\tANIM_begin\n\tANIM_show\t" + ENABLED + "\n"
    end = "\tANIM_end\n"
    mesh.obj = mesh.obj.replace(old, native + old + end + custom + fixture + end)
    mesh.obj = mesh.obj.replace(lamp[0], native + lamp[0] + end + spills())
    mesh.obj = mesh.obj.rstrip("\n") + "\n\tATTR_light_level_reset\n" + custom + switch + end


def wing_tips(rows):
    """Keep the halo lenses emissive on the always-hot branch with BAT 1 off."""
    native = ("\tATTR_light_level\t0\t1\tsim/flightmodel2/lights/"
              "generic_lights_brightness_ratio[10]\t2000")
    draw = "\tTRIS\t351459 1020"
    if rows.count(native) != 1 or rows[rows.index(native)+1] != draw:
        raise ValueError("Unexpected Spectra recognition light surfaces")
    index = rows.index(native)
    ready = "0.5 1.5 " + FIELD + "electrics_ready"
    rows[index:index+2] = [
        "\tANIM_begin", "\tANIM_hide\t"+ready, native, draw, "\tANIM_end",
        "\tANIM_begin", "\tANIM_show\t"+ready,
        "\tATTR_light_level\t0\t1\t"+FIELD+"halo_level\t2000", draw, "\tANIM_end"]
    # Estimated lamp centres under the two outboard leading edges. These
    # shine down on the ramp independently of the forward facing LAND lamps.
    # A show directive can resume a previous hide. Keep both inhibits
    # in the same scope and never resume drawing inside the group.
    rows.extend(["ANIM_begin", "ANIM_hide\t-0.5 0.5 "+FIELD+"electrics_ready",
                 "ANIM_hide\t-0.5 0.5 "+FIELD+"ground_lit"])
    for x in (-5.74, 5.74):
        rows.append(f"LIGHT_SPILL_CUSTOM\t{x} 1.28 -0.17 0.97 0.91 0.82 1 2.5 0 -1 0 0.55 none")
    rows.append("ANIM_end")
