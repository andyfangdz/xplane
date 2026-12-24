"""Convert a staged Laminar SR22 exterior OBJ8. See geometry.md for the measurements."""

from hashlib import sha256
from math import copysign, cos, hypot, pi, radians, sin, tan
from pathlib import Path

if __package__:
    from . import convenience_lights
    from .airframe import MAIN_AXLE_Z_FT, NOSE_AXLE_Z_FT, SETTINGS, TRACK_FT
else:
    import convenience_lights
    from airframe import MAIN_AXLE_Z_FT, NOSE_AXLE_Z_FT, SETTINGS, TRACK_FT


# Draw ranges, UV charts and pivots are specific to this release. Do not guess
# which vertices belong to a component after an upstream re-export.
EXTERIOR = "26e57c91ba17edb0906f18b84f1a211d8604f7288f7d13d51a0862d791796640"
ALBEDO = "3bdc3ce1bd67f18bb37e6b9003e49a771cd4585d9a2d1f3f131e68c1834a0125"
RADIUS = 37 * 0.0254
HUB = 0.19  # keep the root sockets and spinner intact
TIP_SHIFT = 19.15 * 0.3048 - 5.7439899
DIHEDRAL = tan(radians(SETTINGS["_wing/6/_dihed_design"]))
BLADES = (93208, 94080, 94952)
PITCH_TRAVEL = 30.0 - 13.4  # Hartzell HC-E3YR-1RF/F7392S-1, TCDS §I
# OBJ8 and ACF have different origins. Keep the upper leg sockets fixed.
OBJ_Z = 1.148293972 * 0.3048
NOSE_SOCKET_Z = -1.50848
NOSE_AXLE = (-0.36954999 - 0.15482, -0.68267 + 0.12342)  # Y, Z from the socket
# The strut turns about its socket, so the drawn axle travels forward as it
# rises. Match the ACF wheelbase at the parked deflection, 39 mm of the 100 mm key.
NOSE_PARKED = radians(5.0002026 * 0.39)
NOSE_DZ = ((NOSE_AXLE_Z_FT*0.3048 - OBJ_Z - NOSE_SOCKET_Z - NOSE_AXLE[0]*sin(NOSE_PARKED))
           / cos(NOSE_PARKED) - NOSE_AXLE[1])
MAIN_DZ = MAIN_AXLE_Z_FT * 0.3048 - OBJ_Z - (0.088179998 - 0.067740001)
MAIN_DX = {1: -TRACK_FT*0.1524 + 0.9684 + 0.42625001,
           2: TRACK_FT*0.1524 - 0.97206002 - 0.4226}
# The SR20 G6 has landing lights at the wing tips only (AMM 33-00). The donor
# has a third in the cowl chin. These index ranges hold its recess, the raised
# frame plate and the nine screws. RIM is the skin edge around that plate.
CHIN_LAMP = [(137238, 137250), (137358, 137433), (143913, 143937), (144777, 144807),
             (145161, 145191), (146025, 146031), (146037, 146043), (146067, 146073),
             (146085, 146091), (154023, 154035), (154140, 154215), (160722, 160746),
             (161574, 161604), (161964, 161994), (162840, 162846), (162864, 162870),
             (162882, 162888), (170445, 170901), (171333, 171381), (171414, 171486),
             (172500, 172512), (172518, 172530), (198396, 200940), (203802, 204120)]
RIM = (33719, 33716, 42847, 42848, 35678, 35679, 39360, 37409, 37410, 37411, 37476,
       37474, 37416, 37417, 37428, 37413, 37414, 38972, 39253, 39254, 38973, 38974,
       39302, 39300, 39329, 39330, 41309, 41307, 41308, 42842, 42845, 42846, 42840,
       42841, 42843, 42844, 42839, 42836, 35630, 35629, 42837, 42838, 41311, 41312)


def gear(vertex, part):
    """Re-rake a leg between its original socket and the new wheel center.
    The fairing and the axle move together below the exposed strut."""
    x, y, z, nx, ny, nz, u, v = vertex
    if part == "nose":
        # The nose leg is a long, flat leaf. Stretch it along its length.
        d, slope = blend(-z, 0.10, 0.62, NOSE_DZ)
        z += d
        nz /= 1 - slope
    else:
        dx, dz = MAIN_DX[part], MAIN_DZ
        t, slope = blend(-y, 0.016, 0.195, 1)
        x += t*dx
        z += t*dz
        ny += slope * (nx*dx + nz*dz)
    return (x, y, z, *unit((nx, ny, nz)), u, v)


def unit(v):
    length = hypot(*v)
    return tuple(a / length for a in v)


def blade(vertex, old_radius):
    """Shorten along the radius. Transform normals by the inverse transpose."""
    x, y, z, nx, ny, nz, u, v = vertex
    r = hypot(x, y)
    if r <= HUB:
        return vertex
    radial = (RADIUS - HUB) / (old_radius - HUB)
    tangent = (HUB + radial * (r - HUB)) / r
    delta = (nx*x + ny*y) / (r*r) * (1/radial - 1/tangent)
    normal = unit((nx/tangent + x*delta, ny/tangent + y*delta, nz))
    return (x*tangent, y*tangent, z, *normal, u, v)


def tip(vertex, angle):
    """Round the donor's square blade end, before the blade is shortened."""
    x, y, z, nx, ny, nz, u, v = vertex
    # Radius s and chordwise c of a blade that points along its own axis.
    s, c = y*cos(angle) - x*sin(angle), x*cos(angle) + y*sin(angle)
    start, length = 0.9187, 0.0713  # outside the painted black band
    if s <= start:
        return vertex

    def outline(s, taper):
        # Center and half chord between the tapered and the straight edge.
        lead, trail = 0.0150 - taper*(s-start), -0.1006
        return (lead+trail)/2, (lead-trail)/2

    center, half = outline(s, 0.545)  # the donor's narrow end
    q = max(-1, min(1, (c-center)/half))
    round_ = (1-abs(q)**2.4)**(1/2.4)
    s1 = start + (s-start)*round_
    center, half = outline(s1, 0.345)
    c1 = center + q*half
    z -= 0.17*(c1-c)  # stay on the twisted blade face
    ns, nc = ny*cos(angle) - nx*sin(angle), nx*cos(angle) + ny*sin(angle)
    if hypot(ns, nc) > 0.5:
        # Turn the normals of the rim with the outline, not those of the faces.
        a, b = unit((round_**1.4/length, copysign(abs(q)**1.4, q)/half))
        ns, nc = a*hypot(ns, nc), b*hypot(ns, nc)
    return (c1*cos(angle) - s1*sin(angle), s1*cos(angle) + c1*sin(angle), z,
            *unit((nc*cos(angle) - ns*sin(angle), ns*cos(angle) + nc*sin(angle), nz)), u, v)


def blend(value, start, stop, amount):
    """Smoothstep displacement and derivative along a fixed axis."""
    t = min(1, max(0, (value-start)/(stop-start)))
    return amount*t*t*(3-2*t), amount*6*t*(1-t)/(stop-start)


def shell(vertex):
    """Static vertices only. Preserve the wing roots and control hinges."""
    x, y, z, nx, ny, nz, u, v = vertex
    if abs(x) <= 5.03:
        return vertex
    # Extend the stationary span between the ailerons and light housings.
    d, slope = blend(abs(x), 5.03, 5.31, TIP_SHIFT)
    x += copysign(d, x)
    y += d * DIHEDRAL
    nx = (nx - ny * copysign(slope * DIHEDRAL, x)) / (1 + slope)
    return (x, y, z, *unit((nx, ny, nz)), u, v)


def close_chin(vertices, indices):
    """Skin over the donor's chin landing light, in its own index slots."""
    slots = [i for a, b in CHIN_LAMP for i in range(a, b)]
    rim = [vertices[i] for i in RIM]
    middle = [sum(axis)/len(rim) for axis in zip(*rim)]

    def fit(x, z):
        # Least squares to the height and slope of the skin at the rim, within 4 mm.
        d = z + 2.2
        return 0.9573 - 0.5817*d + 0.4829*x*x + 0.7714*d*d, 0.9658*x, -0.5817 + 1.5428*d

    def inner(edge, t):
        x, z, u, v = (m + t*(e-m) for m, e in ((middle[k], edge[k]) for k in (0, 2, 6, 7)))
        y, dx, dz = fit(x, z)
        flat = unit((dx, -1, dz))
        normal = unit([n + t*(e-n) for n, e in zip(flat, edge[3:6])])
        return (x, y + t*(edge[1]-fit(edge[0], edge[2])[0]), z, *normal, u, v)

    count = len(RIM)
    rings = [list(RIM)]
    for t in (0.8, 0.55, 0.3):
        rings.append(range(len(vertices), len(vertices)+count))
        vertices.extend([inner(edge, t) for edge in rim])
    center = len(vertices)
    vertices.append(inner(rim[0], 0))
    patch = []
    for k in range(count):
        n = (k+1) % count
        for a, b in zip(rings, rings[1:]):
            patch += [a[n], a[k], b[k], a[n], b[k], b[n]]
        patch += [rings[-1][n], rings[-1][k], center]
    # Collapse the rest of the lamp to a point.
    for i, new in zip(slots, patch + [RIM[0]]*(len(slots)-len(patch))):
        indices[i] = new


def pitch_groups():
    """Spin and disc visibility remain on the parent. Each blade pitches locally."""
    # The ACF has effective aerodynamic stops. The OBJ starts at fine pitch,
    # so map that dataref interval to relative rotation about each socket.
    fine, coarse = (SETTINGS[f"_prop/0/_{end}_pitch"] for end in ("min", "max"))
    if not -180 < fine < coarse < 180:
        raise ValueError("Invalid propeller pitch stops")
    keys = ((-180, 0), (fine, 0), (coarse, PITCH_TRAVEL), (180, PITCH_TRAVEL))
    yield "TRIS 353373 16020"
    for i in range(3):
        a = i * 2*pi/3
        yield "ANIM_begin"
        yield "ANIM_trans 0 0 0.033 0 0 0.033"
        yield (f"ANIM_rotate_begin {-sin(a):.8f} {cos(a):.8f} 0 "
               "sim/flightmodel2/engines/prop_pitch_deg[0]")
        for key, angle in keys:
            yield f"ANIM_rotate_key {key:.7f} {angle:.7f}"
        yield "ANIM_rotate_end"
        yield "ANIM_trans 0 0 -0.033 0 0 -0.033"
        yield f"TRIS {369393+i*4764} 4764"
        yield "ANIM_end"


def transform_command(row):
    p = row.split()
    if not p:
        return row
    if p[0] == "ANIM_trans" and p[3] == "-0.68267":
        p[3] = p[6] = f"{float(p[3])+NOSE_DZ:.8f}"
    elif p[0] == "ANIM_trans" and p[3] == "-0.067740001":
        side = 1 if float(p[1]) < 0 else 2
        p[1] = p[4] = f"{float(p[1])+MAIN_DX[side]:.8f}"
        p[3] = p[6] = f"{float(p[3])+MAIN_DZ:.8f}"
    elif p[0] == "ATTR_landing_gear" and int(p[-2]) in MAIN_DX:
        p[1] = f"{float(p[1])+MAIN_DX[int(p[-2])]:.8f}"
        p[3] = f"{float(p[3])+MAIN_DZ:.8f}"
    elif p[0] == "LIGHT_PARAM" and p[1].startswith("airplane_landing") and abs(float(p[2])) < 1:
        return "# SR20 G6 has no chin landing light"
    elif p[0] == "LIGHT_PARAM":
        if p[1].startswith("airplane_strobe") and p[9] == "5000cd":
            p[9] = "25000cd"  # the donor's right front strobe is five times too dim
        x, y, z, *_ = shell((*map(float, p[2:5]), 0, 1, 0, 0, 0))
        p[2:5] = [f"{axis:.8f}" for axis in (x, y, z)]
    elif p[0] == "ANIM_rotate_key" and p[2].lstrip("-") == "40.012508":
        # The donor maps 30 degrees to 40. Re-key only the main skin rotations,
        # leaving secondary linkage motion and left/right signs intact.
        p[1:] = ["32", "-32" if p[2].startswith("-") else "32"]
    elif p[0] == "ANIM_rotate_key" and p[2] in ("15.000035", "20.000238"):
        # The six hinge straps lagged the flap. Turn them with it.
        p[1:] = ["32", "32"]
    elif p == ["TRIS", "353373", "30312"]:
        return "\n".join(pitch_groups())
    elif p == ["TRIS", "74511", "3012"]:
        return "# SR20 G6 has no TKS filler caps"
    elif p == ["TRIS", "337557", "90"]:
        return "# SR20 G6 has no chin landing light"
    else:
        return row
    return "\t".join(p)


def cross(a, b, p):
    return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])


def clip(polygon, a, b):
    """Clip a convex decal element to a triangle half-plane in UV space."""
    result = []
    for q, p in zip(polygon[-1:] + polygon[:-1], polygon):
        d, e = cross(a, b, q), cross(a, b, p)
        if (d < 0) != (e < 0):
            result.append(tuple(x+(y-x)*d/(d-e) for x, y in zip(q, p)))
        if e >= 0:
            result.append(p)
    return result


# Original stroked lettering. Coordinates in a 10 x 16 unit design grid.
LETTERS = {
    "S": [(10, 0), (2, 0), (0, 2), (0, 6), (2, 8), (8, 8), (10, 10), (10, 14), (8, 16), (0, 16)],
    "R": [(0, 16), (0, 0), (8, 0), (10, 2), (10, 6), (8, 8), (0, 8), (4, 8), (10, 16)],
    "2": [(0, 3), (2, 0), (8, 0), (10, 2), (10, 5), (0, 14), (0, 16), (10, 16)],
    "0": [(2, 0), (8, 0), (10, 2), (10, 14), (8, 16), (2, 16), (0, 14), (0, 2), (2, 0)],
    "G": [(10, 0), (2, 0), (0, 2), (0, 14), (2, 16), (10, 16), (10, 9), (5, 9)],
    "6": [(9, 0), (2, 0), (0, 2), (0, 14), (2, 16), (8, 16), (10, 14), (10, 9), (8, 7), (0, 7)],
}


def trim():
    # Cover just the two baked-in model emblems. The black and white UV
    # swatches are opaque areas of the installed paint. Never edit the textures.
    dark, light = (1680, 654), (3615, 525)
    plaque = [(-48,-15), (48,-15), (51,-12), (51,12), (48,15), (-48,15), (-51,12), (-51,-12)]
    for cx, cy, skew in [(1308, 483, 0.044), (1608, 3454, -0.106)]:
        def project(points):
            return [(cx+x, cy+y+x*skew) for x, y in points]
        yield project(plaque), 0.001, dark
        yield project([(11,-13), (47,-13), (49,-11), (49,11), (47,13), (11,13)]), 0.0016, light
        for glyph, x0 in zip("SR20G6", [-45, -31, -17, -3, 18, 32]):
            path = LETTERS[glyph]
            for (x,y), (u,v) in zip(path, path[1:]):
                a,b = unit((u-x, v-y))
                # A slight forward rake with squared, overlapping stroke ends.
                quad = [(i+x0-0.09*(j-8)+a*s-b*t, j-8+b*s+a*t)
                        for i,j,s,t in [(x,y,-0.7,-1.2), (u,v,0.7,-1.2),
                                        (u,v,0.7,1.2), (x,y,-0.7,1.2)]]
                yield project(quad), 0.0022, light if x0 < 10 else dark
    # TKS labels are baked into the wings under the deleted caps. Borrow
    # adjacent wing paint with an exact UV translation across each footprint.
    for x,y in [(3921,584), (3937,2969)]:
        yield [(x+26*cos(i*pi/12), y+26*sin(i*pi/12)) for i in range(24)], 0.0007, None


def overlays(vertices, indices):
    """Conform trim to the actual skin by barycentric interpolation."""
    patches = []
    for shape, offset, swatch in trim():
        xs, ys = zip(*shape)
        patches.append((min(xs), max(xs), min(ys), max(ys), shape, offset, swatch))
    for start in range(106368, 282213, 3):
        tri = [vertices[i] for i in indices[start:start+3]]
        uv = [(p[6]*4096, (1-p[7])*4096) for p in tri]
        du, dv = zip(*uv)
        if max(dv) < 450 or min(dv) > 3480 or max(du) < 1250:
            continue
        area = cross(*uv)
        if abs(area) < 1e-7:
            continue
        if area < 0:
            uv.reverse()
            tri.reverse()
        a,b,c = uv
        xmin, xmax, ymin, ymax = min(du), max(du), min(dv), max(dv)
        for left,right,top,bottom,shape,offset,swatch in patches:
            if xmax < left or xmin > right or ymax < top or ymin > bottom:
                continue
            poly = clip(clip(clip(shape, a,b), b,c), c,a)
            new = []
            for pt in poly:
                weights = (cross(b,c,pt), cross(c,a,pt), cross(a,b,pt))
                v = [sum(x*y for x,y in zip(ch, weights))/abs(area) for ch in zip(*tri)]
                n = unit(v[3:6])
                pos = [x+offset*y for x,y in zip(v,n)]
                # Give even the solid paint a nonzero UV area for normal mapping.
                if swatch:
                    u,w = swatch[0]+pt[0]*0.001, swatch[1]+pt[1]*0.001
                else:
                    u,w = pt[0]-85, pt[1]
                new.append((*pos, *n, u/4096, 1-w/4096))
            for j in range(1, len(poly)-1):
                if abs(cross(poly[0], poly[j], poly[j+1])) < 1e-6:
                    continue
                # OBJ8 uses clockwise winding. Restore source winding on mirrored charts.
                yield (new[0], new[j], new[j+1]) if area > 0 else (new[0], new[j+1], new[j])


def vt(vertex):
    return "VT\t" + "\t".join(f"{x:.9f}" for x in vertex)


def index_rows(indices):
    whole = len(indices)//10*10
    for i in range(0, whole, 10):
        yield "IDX10 " + " ".join(map(str, indices[i:i+10]))
    yield from (f"IDX {i}" for i in indices[whole:])


def convert(package: Path):
    """Only operate on a separate staged package made by package.py."""
    path = package / "objects/SR22_exterior.obj"
    if ((package / "Cirrus SR22.acf").exists() or path.stat().st_nlink > 1
            or path.resolve() != package.resolve() / "objects" / path.name):
        raise ValueError("Refusing to edit a donor or linked exterior")
    raw = path.read_bytes()
    if (sha256(raw).hexdigest() != EXTERIOR
            or sha256((package / "objects/ext.png").read_bytes()).hexdigest() != ALBEDO):
        raise ValueError("Unknown Laminar exterior or paint. Review OBJ8 draw ranges and UV layout.")
    rows = raw.decode("ascii").splitlines()
    counts = next(i for i,row in enumerate(rows) if row.startswith("POINT_COUNTS"))
    first = next(i for i,row in enumerate(rows) if row.startswith("VT"))
    last = next(i for i,row in enumerate(rows) if row.startswith("IDX"))
    commands = next(i for i,row in enumerate(rows) if row.strip().startswith("TRIS"))
    vertices = [tuple(map(float,row.split()[1:])) for row in rows[first:last] if row.startswith("VT")]
    indices = [int(x) for row in rows[last:commands] if row.startswith("IDX") for x in row.split()[1:]]
    source = len(vertices)
    for n, start in enumerate(BLADES):
        for i in range(start, start+872):
            vertices[i] = tip(vertices[i], n*2*pi/3)
        radius = max(hypot(x,y) for x,y,*_ in vertices[start:start+872])
        for i in range(start, start+872):
            vertices[i] = blade(vertices[i], radius)
            rows[first+i] = vt(vertices[i])
    for draw, count, part in [(302847,10032,1), (312879,10032,2), (322911,3342,"nose")]:
        for i in set(indices[draw:draw+count]):
            new = gear(vertices[i], part)
            if new != vertices[i]:
                rows[first+i] = vt(new)
                vertices[i] = new
    # The nose fairing keeps its shape. Its caster pivot carries it to the new axle.
    for lo,hi in [(17015,19394), (20887,25934), (27328,71044), (84433,84465), (88336,88948)]:
        for i in range(lo, hi):
            updated = shell(vertices[i])
            if updated != vertices[i]:
                rows[first+i] = vt(updated)
                vertices[i] = updated
    close_chin(vertices, indices)

    extra = {}
    ids = [extra.setdefault(v, len(vertices)+len(extra)) for tri in overlays(vertices, indices) for v in tri]
    rows[counts] = f"POINT_COUNTS {len(vertices)+len(extra)} 0 0 {len(indices)+len(ids)}"
    output = rows[:last] + [vt(v) for v in vertices[source:]] + [vt(v) for v in extra]
    output.extend(index_rows(indices + ids))
    output.extend(row for row in rows[last:commands] if not row.startswith("IDX"))
    output.append(f"TRIS {len(indices)} {len(ids)}")
    output.extend(transform_command(row) for row in rows[commands:])
    convenience_lights.wing_tips(output)
    path.write_bytes(("\n".join(output)+"\n").encode("ascii"))
    return {"blade_diameter_in": 74, "trim_triangles": len(ids)//3}
