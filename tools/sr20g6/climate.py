"""Bind the existing G6 ventilation buttons and annunciator lenses (POH 7-63–65).

Positions are millimetres in the checked cockpit object frame. No new visible
mesh. Each pick surface is 0.3 mm ahead of the outer face of its moulding.
"""
import math


PATH = "objects/Indicator_Lights.obj"
STOCK = "8df06eb0137bab1f4c02e3e76c6fdb886185dec5ea32dcb8fea55eca67bc1114"
PREFIX = "sr20g6/field/"
AC = "laminar/sr22/button/air_con_toggle"
KEYS = (
    ("vent_panel", "Panel vents", (265.584, 1514.277, -857.767)),
    ("vent_feet", "Panel and foot vents", (265.113, 1534.759, -859.697)),
    ("vent_split", "Panel, foot and windshield vents", (264.876, 1553.587, -861.153)),
    ("vent_defrost", "Windshield defrost", (264.821, 1573.444, -863.069)),
    ("vent_recirc", "Recirculate cabin air", (309.838, 1543.219, -852.543)),
)
# Local axes in the tilted faceplate, in increasing aircraft x and y.
RIGHT = (.98463, 0., .17467)
UP = (.01465, .99647, -.08261)


def corners(key, centre):
    x, y = (6., 4.) if key == "vent_recirc" else (7., 5.)
    return [tuple(c + u*r + v*t for c, r, t in zip(centre, RIGHT, UP))
            for u, v in ((-x, -y), (x, -y), (x, y), (-x, y))]


def fit_knobs(obj):
    """Trim just the two oversized, eccentric invisible pick hulls.

    The upper hull shadows the recirculation button in the left seat at
    detents 2 and 3. Both visible knobs measure 16.5 mm at the base,
    15.3 mm at the shoulder and 14.5 mm at the lip, 13 mm forward. Retain
    the 16-sided hulls with a small edge allowance, on their shaft axes.
    """
    lines = obj.splitlines(keepends=True)
    vertices = [i for i, line in enumerate(lines) if line.startswith("VT\t")]
    indices = [int(k) for line in lines if line.startswith("IDX") for k in line.split()[1:]]
    for start, first in ((3918, 2445), (4056, 2557)):
        ids = set(indices[start:start+138])
        if (ids != set(range(first, first+112)) or ids.intersection(indices[:start] + indices[start+138:])
                or obj.count(f"TRIS\t{start} 138\n") != 1):
            raise ValueError("Expected isolated temperature and fan knob hulls")
        for i in ids:
            j = vertices[i]
            cols = lines[j].split()
            x, y, z = map(float, cols[1:4])
            r, h = (.01515, .01315) if z > .008 else (.0167, 0.)
            scale = r / math.hypot(x, y)
            cols[1:4] = [f"{a:.8f}" for a in (x*scale, y*scale, h)]
            lines[j] = "\t".join(cols) + "\n"
    return "".join(lines)


def targets(mesh):
    mesh.obj = fit_knobs(mesh.obj)
    # The snowflake remains the donor's command, immediately before this group.
    block = "".join(mesh.target(PREFIX + key, label, corners(key, centre))
                    for key, label, centre in KEYS)
    mesh.add("TRIS\t7740 12\n", block + "\tATTR_manip_none\n")


def lights(obj):
    # Each six-index pair of triangles belongs to ONE light. Their OBJ order
    # differs from both the interior pushbutton mesh and the command order.
    old = ("\tATTR_light_level\t0\t1\tno_ref\t1250\n\tTRIS\t1968 30\n"
           "\tATTR_light_level\t0\t1\tlaminar/sr22/annunciators/air_con 1250\n\tTRIS\t1998 6\n")
    if obj.count(old) != 1:
        raise ValueError("Expected unmodified climate indicator group")
    order = ("recirc", "defrost", "split", "feet", "panel", "ac")
    new = "".join(f"\tATTR_light_level\t0\t1\t{PREFIX}vent_{key}_lamp\t1250\n"
                  f"\tTRIS\t{1968 + i*6} 6\n" for i, key in enumerate(order))
    return obj.replace(old, new)
