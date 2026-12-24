"""Add the fire extinguisher and the blank bolster panels. See cabin_details.md.

Both are our own meshes, in one small object with its own texture. The donor
atlases have no free area large enough for a readable label.
"""
from math import cos, pi, sin, tau
from pathlib import Path
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFont

if __package__:
    from .caps import PANEL, REFS, cross, unit
else:
    from caps import PANEL, REFS, cross, unit


ACF = "SR20_G6.acf"
NAME = "SR20_cabin"
OBJ = f"objects/{NAME}.obj"
DONOR = "SR22_int1.obj"
CLICKS = "SR22_cockpit.obj"
LAMPS = "objects/Indicator_Lights.obj"

# Texture layout in pixels, left, top, right, bottom.
SIZE = 1024, 512
LABEL = 0, 0, 640, 512
BLANK = 656, 8, 976, 248
DIAL = 656, 264, 784, 392
CONSOLE = 656, 400, 752, 506
#           swatch corner, colour, metalness, gloss
PAINT = {"red": ((800, 264), (150, 14, 16), 0, 205),
         "chrome": ((864, 264), (176, 178, 182), 235, 200),
         "steel": ((928, 264), (92, 94, 98), 200, 130),
         "brass": ((800, 328), (150, 116, 58), 225, 170),
         "black": ((864, 328), (16, 16, 17), 0, 120)}
SWATCH = 48


def add(a, b, k=1.):
    return tuple(x+k*y for x, y in zip(a, b))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


class Mesh:
    """Triangles with their own vertices, wound for X-Plane from the normals."""
    def __init__(self):
        self.vertices, self.indices = [], []

    def face(self, points, normals, uvs):
        a, b, c = points[:3]
        if len(points) == 4 and a == b:
            b = points[3]
        outward = dot(cross(add(b, a, -1), add(c, a, -1)), normals[0])
        start = len(self.vertices)
        self.vertices += [(*p, *n, u/SIZE[0], 1-v/SIZE[1]) for p, n, (u, v) in zip(points, normals, uvs)]
        ids = range(start, start+len(points))
        # Front faces are clockwise as seen by the viewer.
        ids = ids if outward < 0 else ids[::-1]
        for i in range(1, len(ids)-1):
            self.indices += (ids[0], ids[i], ids[i+1])

    def flat(self, points, normal, paint):
        self.face(points, [normal]*len(points), [swatch(paint)]*len(points))

    def box(self, center, axes, size, paint):
        for i in range(3):
            for side in (-1, 1):
                n = tuple(side*x for x in axes[i])
                mid = add(center, n, size[i]/2)
                j, k = (i+1) % 3, (i+2) % 3
                self.flat([add(add(mid, axes[j], a*size[j]/2), axes[k], b*size[k]/2)
                           for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1))], n, paint)

    def turned(self, base, axes, profile, paint, sides=24, uv=None):
        """Revolve (distance along the axis, radius) pairs with smooth normals."""
        front, side, axis = axes
        slopes = []
        for i in range(len(profile)):
            (a0, r0), (a1, r1) = profile[max(i-1, 0)], profile[min(i+1, len(profile)-1)]
            slopes.append(unit((a1-a0, r0-r1)))
        def ring(i, j):
            angle = tau*j/sides - pi
            out = add(tuple(cos(angle)*x for x in front), side, sin(angle))
            a, r = profile[i]
            point = add(add(base, axis, a), out, r)
            normal = unit(add(tuple(slopes[i][0]*x for x in out), axis, slopes[i][1]))
            return point, normal, uv(j/sides, a) if uv else swatch(paint)
        for i in range(len(profile)-1):
            for j in range(sides):
                corner = [ring(i, j), ring(i+1, j), ring(i+1, j+1), ring(i, j+1)]
                if profile[i][1] == 0:
                    corner = corner[:3]
                elif profile[i+1][1] == 0:
                    corner = [corner[0], corner[1], corner[3]]
                self.face(*zip(*corner))

    def strip(self, base, axes, path, widths, thick, paint):
        """Bend a flat bar along (distance, height) points."""
        front, side, axis = axes
        mids = [add(add(base, axis, a), front, h) for a, h in path]
        ups = []
        for i in range(len(path)):
            (a0, h0), (a1, h1) = path[max(i-1, 0)], path[min(i+1, len(path)-1)]
            da, dh = unit((a1-a0, h1-h0))
            ups.append(add(tuple(da*x for x in front), axis, -dh))
        def corner(i, across, up):
            return add(add(mids[i], side, across*widths[i]/2), ups[i], up*thick/2)
        for i in range(len(path)-1):
            for up in (-1, 1):
                n = [tuple(up*x for x in ups[k]) for k in (i, i, i+1, i+1)]
                self.face([corner(i, -1, up), corner(i, 1, up), corner(i+1, 1, up), corner(i+1, -1, up)],
                          n, [swatch(paint)]*4)
            for across in (-1, 1):
                self.flat([corner(i, across, -1), corner(i, across, 1),
                           corner(i+1, across, 1), corner(i+1, across, -1)],
                          tuple(across*x for x in side), paint)
        for i, sign in ((0, -1), (len(path)-1, 1)):
            end = cross(side, ups[i])
            end = tuple(sign*x*(1 if dot(end, axis) > 0 else -1) for x in end)
            self.flat([corner(i, -1, -1), corner(i, -1, 1), corner(i, 1, 1), corner(i, 1, -1)], end, paint)


def swatch(paint):
    (u, v), *_ = PAINT[paint]
    return u+SWATCH/2, v+SWATCH/2


# The bottle lies in the recess of the left footwell wall, forward of the
# drink holder, with its valve aft (AMM 26-20, Figure 26-20-1). Metres in the
# cockpit frame. The wall is at x -0.5915 by the pedals and -0.5965 by the
# holder, so the bottle follows its slight taper.
FOOT = -.5545, 1.040, -1.030
AXIS = unit((-.0208, 0., 1.))
RADIUS = .033    # 2.6 in cylinder
HEIGHT = .2604   # 10.25 in overall
LABEL_SPAN = .010, .172


def extinguisher(mesh):
    up = (0., 1., 0.)
    inboard = cross(up, AXIS)
    # The label faces up and inboard to the seats.
    front = unit(add(tuple(.8*x for x in inboard), up, .6))
    around = front, cross(AXIS, front), AXIS
    upright = up, inboard, AXIS
    def at(a, height=0., side=0.):
        return add(add(add(FOOT, AXIS, a), up, height), inboard, side)
    def label(u, a):
        x0, y0, x1, y1 = LABEL
        lo, hi = LABEL_SPAN
        return x0+1+u*(x1-x0-2), y1-1-(a-lo)/(hi-lo)*(y1-y0-2)

    r = RADIUS
    lo, hi = LABEL_SPAN
    mesh.turned(FOOT, around, [(.002, 0.), (0., .023), (.003, .0305), (lo, r)], "red")
    mesh.turned(FOOT, around, [(lo, r), (hi, r)], "red", uv=label)
    mesh.turned(FOOT, around, [(hi, r), (.184, .0300), (.194, .0215), (.200, .0125)], "red")
    # Valve: neck, body, gauge, nozzle.
    mesh.turned(FOOT, around, [(.199, .0125), (.214, .0125), (.214, 0.)], "brass", 12)
    mesh.box(at(.2265), upright, (.030, .022, .026), "chrome")
    look = unit(add(add(tuple(.80*x for x in inboard), up, .35), AXIS, .48))
    level = unit(cross(up, look))
    dial = level, cross(look, level), look
    face = at(.2265, 0., .009)
    mesh.turned(face, dial, [(0., .0135), (.0085, .0135), (.0085, .0118), (.0075, .0118)], "chrome", 18)
    x0, y0, x1, y1 = DIAL
    ring = [(cos(tau*k/18), sin(tau*k/18)) for k in range(18)]
    center = add(face, look, .0076)
    for (c0, s0), (c1, s1) in zip(ring, ring[1:]+ring[:1]):
        mesh.face([center]+[add(add(center, level, .0119*c), dial[1], .0119*s) for c, s in ((c0, s0), (c1, s1))],
                  [look]*3, [((x0+x1)/2, (y0+y1)/2)]
                  + [((x0+x1)/2+c*(x1-x0)/2, (y0+y1)/2-s*(y1-y0)/2) for c, s in ((c0, s0), (c1, s1))])
    down = unit(add(tuple(-x for x in up), AXIS, .25))
    aim = inboard, cross(down, inboard), down
    mesh.turned(at(.230, -.013), aim, [(0., .0055), (.014, .0055), (.016, .0042), (.016, 0.)], "black", 10)
    # Carrying handle and the discharge lever above it.
    mesh.strip(FOOT, upright, [(.216, .016), (.203, .029), (.186, .037), (.155, .038)],
               [.016, .018, .018, .016], .0022, "chrome")
    mesh.strip(FOOT, upright, [(.150, .0470), (.175, .0485), (.200, .0475), (.222, .0430), (.238, .0350),
                               (.249, .0230), (HEIGHT-.002, .0070)],
               [.015, .018, .019, .019, .021, .024, .025], .0022, "chrome")
    mesh.box(at(.2265, .0275), upright, (.027, .012, .009), "chrome")
    # Safety pin through the lever post, with its pull ring inboard.
    pin = up, cross(inboard, up), inboard
    mesh.turned(at(.2265, .030, -.010), pin, [(0., .0013), (.026, .0013)], "steel", 6)
    hub = at(.2265, .0205, .0165)
    count, thin = 14, .0011
    def link(j, k):
        out = add(tuple(cos(tau*j/count)*x for x in up), AXIS, sin(tau*j/count))
        n = add(tuple(cos(tau*k/5)*x for x in out), inboard, sin(tau*k/5))
        return add(add(hub, out, .0095), n, thin), n, swatch("steel")
    for j in range(count):
        for k in range(5):
            mesh.face(*zip(link(j, k), link(j+1, k), link(j+1, k+1), link(j, k+1)))
    # Bracket: a plate on the wall, a band with an over-center latch and a
    # hook under the neck.
    wall = -(r+.0030)
    mesh.box(at(.110, 0., wall), upright, (.030, .0020, .185), "steel")
    for a in (.030, .196):
        mesh.turned(at(a, .009, wall+.0008), pin, [(0., .0035), (.0014, .0030), (.0018, 0.)], "chrome", 8)
    band = r+.0004, r+.0016
    mesh.turned(FOOT, around, [(.036, band[0]), (.036, band[1])], "steel")
    mesh.turned(FOOT, around, [(.036, band[1]), (.055, band[1])], "steel")
    mesh.turned(FOOT, around, [(.055, band[1]), (.055, band[0])], "steel")
    latch = front, cross(AXIS, front), AXIS
    mesh.box(add(add(FOOT, AXIS, .0455), front, band[1]+.0012), latch, (.0024, .020, .013), "chrome")
    mesh.box(at(.206, -.016, -.016), upright, (.003, .036, .012), "steel")


# Blank panels, x0, x1, z0, z1 and the height added to the bolster crown. The
# wide one covers the whole of the donor's ICE PROTECT group with its two
# legend strips. The narrow one closes the fourth exterior light switch.
BLANKS = ((-.2898, -.2139, -.8872, -.8312, .0004), (-.3250, -.3100, -.8788, -.8402, 0.))


def crown(z):
    dz = z+.8595
    return 1.4764-.1351*dz-2.815*dz*dz, .1351+5.63*dz


def blank(mesh, x0, x1, z0, z1, lift):
    """A shallow plate that follows the bolster, with sunken bevelled edges."""
    u0, v0, _, _ = BLANK
    bevel = .0008
    xs = [x0, x0+bevel, x1-bevel, x1]
    zs = [z0, z0+bevel] + [z0+(z1-z0)*k/7 for k in range(1, 7)] + [z1-bevel, z1]
    def corner(i, j):
        x, z = xs[i], zs[j]
        y, slope = crown(z)
        nx, edge = (-1, 0, 0, 1)[i], {0: -1, len(zs)-1: 1}.get(j, 0)
        y += lift-(.0022 if nx or edge else 0.)
        # Four texels a millimetre, as fine as the grain beside it.
        return (x, y, z), unit((nx, 1., slope+edge)), (u0+4+(x-x0)*4000, v0+4+(z-z0)*4000)
    for i in range(3):
        for j in range(len(zs)-1):
            mesh.face(*zip(corner(i, j), corner(i+1, j), corner(i+1, j+1), corner(i, j+1)))


# The donor's oxygen panel on the console: a flat plate tilted by 30 degrees.
# The blank covers its lettering and the frame lines around it, and leaves the
# two screws at its left corners. Outline in millimetres right and up on the plate.
PLATE = -.0391, 1.252222, -.646990
PLATE_UP, PLATE_NORMAL = (0., .75**.5, -.5), (0., .5, .75**.5)
OXYGEN = ((-20.8, -24.2), (17.2, -24.2), (17.2, 24.4), (-20.8, 24.4),
          (-20.8, 17.7), (-27.4, 17.7), (-27.4, -17.5), (-20.8, -17.5))
OXYGEN_LIFT = .45


def plate(x, y, height):
    """A point on the oxygen panel from millimetres."""
    point = add(PLATE, (1., 0., 0.), x/1000)
    return add(add(point, PLATE_UP, y/1000), PLATE_NORMAL, height/1000)


def oxygen_blank(mesh):
    u0, v0, _, _ = CONSOLE
    def vertex(x, y, height, normal):
        return plate(x, y, height), normal, (u0+3+(x+27.4)*2, v0+3+(24.4-y)*2)
    # Inward normal of each edge of the outline, which runs anticlockwise.
    inward = []
    for (ax, ay), (bx, by) in zip(OXYGEN, OXYGEN[1:]+OXYGEN[:1]):
        length = abs(bx-ax)+abs(by-ay)
        inward.append((-(by-ay)/length, (bx-ax)/length))
    inner = [tuple(p+.8*(a+b) for p, a, b in zip(point, inward[i-1], inward[i]))
             for i, point in enumerate(OXYGEN)]
    for i, (nx, ny) in enumerate(inward):
        j = (i+1) % len(OXYGEN)
        out = add(tuple(-nx*x for x in (1., 0., 0.)), PLATE_UP, -ny)
        normal = unit(add(out, PLATE_NORMAL))
        mesh.face(*zip(*(vertex(*p, h, normal) for p, h in (
            (OXYGEN[i], -.3), (OXYGEN[j], -.3), (inner[j], OXYGEN_LIFT), (inner[i], OXYGEN_LIFT)))))
    a, b, c, d, e, f, g, h = inner
    for part in ((c, d, e, h, a, b), (h, e, f, g)):
        mesh.face(*zip(*(vertex(*p, OXYGEN_LIFT, PLATE_NORMAL) for p in part)))


LEVER = re.compile(r"\tANIM_begin\n\tANIM_trans[^\n]*\n\tANIM_rotate_begin[^\n]*/o2_valve_on\n"
                   r"(?:(?!\tANIM_(?:begin|end))[^\n]*\n)*\tANIM_end\n")
LAMP = re.compile(r"\tATTR_light_level[^\n]*/annunciators/o2_\w+[ \t]+1250\n\tTRIS[^\n]*\n")
# The fixed housing around the lever, in millimetres on the plate.
HOUSING = (-14., 3.5), (-18., 7.), (-1.2, 9.)
HOUSING_TRIANGLES = 404


def without_lever(obj):
    obj, count = LEVER.subn("", obj)
    if count != 1:
        raise ValueError("Expected one oxygen lever")
    return obj


def without_lamps(obj):
    obj, count = LAMP.subn("", obj)
    if count != 8:
        raise ValueError("Expected eight oxygen lamps")
    return obj


def without_housing(obj, expected=HOUSING_TRIANGLES):
    """Collapse the housing's triangles, which share a draw call with the console."""
    rows = obj.split("\n")
    inside, places, vertex = set(), [], 0
    for i, row in enumerate(rows):
        if row.startswith("VT"):
            offset = add(tuple(map(float, row.split()[1:4])), PLATE, -1)
            spot = offset[0], dot(offset, PLATE_UP), dot(offset, PLATE_NORMAL)
            if all(lo <= x*1000 <= hi for x, (lo, hi) in zip(spot, HOUSING)):
                inside.add(vertex)
            vertex += 1
        elif row.startswith("IDX"):
            places += [(i, k) for k in range(1, len(row.split()))]
    tokens = {i: rows[i].split() for i, _ in places}
    count = 0
    for k in range(0, len(places), 3):
        corners = places[k:k+3]
        if all(int(tokens[i][j]) in inside for i, j in corners):
            count += 1
            i, j = corners[0]
            for row, column in corners[1:]:
                tokens[row][column] = tokens[i][j]
            for row, _ in corners:
                rows[row] = "\t".join(tokens[row])
    if count != expected:
        raise ValueError(f"Expected {expected} triangles of the oxygen switch housing, found {count}")
    return "\n".join(rows)


def model():
    mesh = Mesh()
    extinguisher(mesh)
    for part in BLANKS:
        blank(mesh, *part)
    oxygen_blank(mesh)
    return mesh


def obj8(mesh):
    head = ["I", "800", "OBJ", "", "GLOBAL_cockpit_lit", f"TEXTURE\t{NAME}.png",
            f"TEXTURE_NORMAL\t{NAME}_NML.png", "NORMAL_METALNESS", "GLOBAL_specular\t1",
            f"POINT_COUNTS\t{len(mesh.vertices)}\t0\t0\t{len(mesh.indices)}", ""]
    rows = ["VT\t"+"\t".join(f"{x:.8f}" for x in v) for v in mesh.vertices]
    rows += [""]+[f"IDX\t{i}" for i in mesh.indices]
    return "\n".join([*head, *rows, "", f"TRIS\t0 {len(mesh.indices)}", ""])


def _text(draw, center, message, height, color, scale):
    font = ImageFont.truetype("arialbd.ttf", height*scale)
    draw.text((center[0]*scale, center[1]*scale), message, color, font=font, anchor="mm")


def _label(im):
    """Our own wording. No maker's name or mark."""
    k = 4
    x0, y0, x1, y1 = LABEL
    w, h = x1-x0, y1-y0
    big = Image.new("RGB", (w*k, h*k), PAINT["red"][1])
    d = ImageDraw.Draw(big)
    def bar(top, bottom, color):
        d.rectangle((0, top*k, w*k, bottom*k-1), color)
    white, green, black = (206, 206, 200), (10, 84, 52), (22, 22, 22)
    bar(118, 384, white)
    bar(118, 140, green)
    bar(362, 384, green)
    mid = w/2
    for x in (mid, 24, w-24):
        _text(d, (x, 129), "HALON 1211", 13, white, k)
    _text(d, (mid, 170), "FIRE", 38, PAINT["red"][1], k)
    _text(d, (mid, 203), "EXTINGUISHER", 27, PAINT["red"][1], k)
    _text(d, (mid, 229), "FOR CLASS B AND C FIRES", 13, black, k)
    for i, line in enumerate(("1  HOLD UPRIGHT, PULL PIN", "2  AIM AT BASE OF FIRE FROM 8 FT",
                              "3  PRESS LEVER, SWEEP SIDE TO SIDE")):
        _text(d, (mid, 256+18*i), line, 12, black, k)
    _text(d, (mid, 326), "VENTILATE THE CABIN AFTER USE", 11, PAINT["red"][1], k)
    _text(d, (mid, 344), "CHECK GAUGE AND PIN BEFORE FLIGHT", 11, black, k)
    _text(d, (mid, 373), "RECHARGE OR REPLACE AFTER EACH USE", 12, white, k)
    im.paste(big.resize((w, h), Image.Resampling.LANCZOS), (x0, y0))


def _dial(im):
    k = 4
    x0, y0, x1, y1 = DIAL
    w = x1-x0
    big = Image.new("RGB", (w*k, w*k), (200, 200, 196))
    d = ImageDraw.Draw(big)
    ring = (14*k, 14*k, (w-14)*k, (w-14)*k)
    d.arc(ring, 150, 235, (150, 14, 16), 12*k)
    d.arc(ring, 235, 305, (10, 110, 60), 12*k)
    d.arc(ring, 305, 390, (150, 14, 16), 12*k)
    c = w*k/2
    d.line((c, c, c, 20*k), (16, 16, 17), 4*k)
    d.ellipse((c-6*k, c-6*k, c+6*k, c+6*k), (16, 16, 17))
    _text(d, (w/2, 92), "PRESSURE", 12, (16, 16, 17), k)
    im.paste(big.resize((w, w), Image.Resampling.LANCZOS), (x0, y0))


def _grain(shape):
    """Fine moulded grain from smoothed noise, zero mean and unit spread."""
    field = np.random.default_rng(20).normal(size=shape)
    for axis in (0, 1):
        field = (np.roll(field, 1, axis)+2*field+np.roll(field, -1, axis))/4
    return (field-field.mean())/field.std()


def textures():
    color = Image.new("RGB", SIZE, PAINT["black"][1])
    # NORMAL_METALNESS: normal in red and green, metalness in blue, gloss in alpha.
    normal = Image.new("RGBA", SIZE, (128, 128, 0, 120))
    normal.paste((128, 128, 0, PAINT["red"][3]), LABEL)
    for (u, v), rgb, metal, gloss in PAINT.values():
        area = u, v, u+SWATCH, v+SWATCH
        color.paste(rgb, area)
        normal.paste((128, 128, metal, gloss), area)
    _label(color)
    _dial(color)
    normal.paste((128, 128, 0, 210), DIAL)
    x0, y0, x1, y1 = BLANK
    height = _grain((y1-y0, x1-x0))
    # The trim is painted darker toward the panel, so follow it.
    tone = np.linspace(*BLANK_TONE, y1-y0)[:, None]
    shade = np.clip(tone+1.5*height, 0, 255).astype("uint8")
    color.paste(Image.merge("RGB", [Image.fromarray(shade)]*3), (x0, y0))
    slope_v, slope_u = np.gradient(height)
    bump = [Image.fromarray(np.clip(128+7*s, 0, 255).astype("uint8")) for s in (-slope_u, slope_v)]
    flat = [Image.new("L", bump[0].size, value) for value in (0, BLANK_GLOSS)]
    normal.paste(Image.merge("RGBA", bump+flat), (x0, y0))
    # Smooth and as dark as the plates beside it on the console.
    x0, y0, x1, y1 = CONSOLE
    shade = CONSOLE_TONE+1.2*_grain((y1-y0, x1-x0, 1))
    color.paste(Image.fromarray(np.clip(shade.round(), 0, 255).astype("uint8")), (x0, y0))
    normal.paste((128, 128, 0, CONSOLE_GLOSS), CONSOLE)
    return color, normal


# As dark as the donor's rockers (42), lighter toward the pilot like the trim.
BLANK_TONE, BLANK_GLOSS = (36, 48), 120
CONSOLE_TONE, CONSOLE_GLOSS = (47., 47., 48.5), 124


def attach(contents: bytes) -> bytes:
    """Load the object with the placement and lighting of the donor's interior."""
    if NAME.encode() in contents:
        raise ValueError("Add the cabin details once")
    count = re.findall(rb"(?m)^P _obja/count (\d+)\r?$", contents)
    donor = re.findall(rb"(?m)^P _obja/(\d+)/_v10_att_file_stl " + re.escape(DONOR.encode()) + rb"\r?$", contents)
    if len(count) != 1 or len(donor) != 1:
        raise ValueError("Unexpected list of aircraft objects")
    rows = contents.splitlines(keepends=True)
    prefix = b"P _obja/" + donor[0] + b"/"
    new = b"P _obja/" + count[0] + b"/"
    if any(row.startswith(new) for row in rows):
        raise ValueError("The next object slot is in use")
    copy = [row.replace(prefix, new, 1).replace(DONOR.encode(), NAME.encode()+b".obj")
            for row in rows if row.startswith(prefix)]
    last = max(i for i, row in enumerate(rows) if row.startswith(b"P _obja/"+str(int(count[0])-1).encode()+b"/"))
    rows[last+1:last+1] = copy
    old = b"P _obja/count "
    return b"".join(rows).replace(old+count[0], old+str(int(count[0])+1).encode(), 1)


def convert(package: Path):
    acf, panel = package/ACF, package/PANEL
    clicks, interior, lamps = package/CLICKS, package/"objects"/DONOR, package/LAMPS
    if (package/"Cirrus SR22.acf").exists() or not acf.is_file():
        raise ValueError("Expected staged Field Edition")
    for path in (acf, panel, clicks, interior, lamps):
        if path.resolve() != package.resolve()/path.relative_to(package) or path.stat().st_nlink > 1:
            raise ValueError("Refusing a linked aircraft file")
    if REFS[1] not in panel.read_text(encoding="latin1"):
        raise ValueError("Convert the avionics and CAPS first")
    contents = attach(acf.read_bytes())
    # The SR20 has no oxygen system.
    edited = {clicks: without_lever(clicks.read_text(encoding="latin1")),
              interior: without_housing(without_lever(interior.read_text(encoding="latin1"))),
              lamps: without_lamps(lamps.read_text(encoding="latin1"))}
    mesh = model()
    color, normal = textures()
    (package/OBJ).write_text(obj8(mesh), encoding="ascii", newline="\n")
    color.save(package/f"objects/{NAME}.png")
    normal.save(package/f"objects/{NAME}_NML.png")
    for path, text in edited.items():
        path.write_text(text, encoding="latin1", newline="\n")
    acf.write_bytes(contents)
    return dict(object=OBJ, triangles=len(mesh.indices)//3)
