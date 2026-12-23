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
NOSE_SHIFT = 8.12165343 - 26 * 0.3048
TIP_SHIFT = 19.15 * 0.3048 - 5.7439899
DIHEDRAL = tan(radians(SETTINGS["_wing/6/_dihed_design"]))
BLADES = (93208, 94080, 94952)
PITCH_TRAVEL = 30.0 - 13.4  # Hartzell HC-E3YR-1RF/F7392S-1, TCDS §I
# OBJ8 and ACF have different origins. Keep the upper leg sockets fixed.
OBJ_Z = 1.148293972 * 0.3048
NOSE_DZ = NOSE_AXLE_Z_FT * 0.3048 - OBJ_Z - (-1.50848 - 0.68267 + 0.12342)
MAIN_DZ = MAIN_AXLE_Z_FT * 0.3048 - OBJ_Z - (0.088179998 - 0.067740001)
MAIN_DX = {1: -TRACK_FT*0.1524 + 0.9684 + 0.42625001,
           2: TRACK_FT*0.1524 - 0.97206002 - 0.4226}
ORIGINS = {"-2.7241299": NOSE_SHIFT, "-2.6050401": NOSE_SHIFT, "-0.68267": NOSE_DZ}


def nose_travel(fraction):
    """Cancel fore/aft axle motion as the painted strut rotates under load."""
    angle = radians(5.0002026 * fraction)
    return (0.36954999 + 0.15482)*sin(angle) - (0.68267 - NOSE_DZ - 0.12342)*(1-cos(angle))


def gear(vertex, part):
    x, y, z, nx, ny, nz, u, v = vertex
    if part == "pant":
        # Shorten only the fairing ahead of the tire, preserving its opening.
        d, slope = blend(-z, 0.023, 0.193, 0.055)
        z += d
        nz /= 1 - slope
    else:
        # Re-rake the leg between its original socket and the new wheel center.
        # Translate the fairing and axle together below the exposed strut.
        if part == "nose":
            dx, dz = 0, NOSE_DZ
            t, slope = blend(-y, 0.07, 0.24, 1)
        else:
            dx, dz = MAIN_DX[part], MAIN_DZ
            t, slope = blend(-y, 0.016, 0.195, 1)
        if t == 0:
            return vertex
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


def blend(value, start, stop, amount):
    """Smoothstep displacement and derivative along a fixed axis."""
    t = min(1, max(0, (value-start)/(stop-start)))
    return amount*t*t*(3-2*t), amount*6*t*(1-t)/(stop-start)


def shell(vertex):
    """Static vertices only. Preserve the firewall, wing roots and control hinges."""
    x, y, z, nx, ny, nz, u, v = vertex
    if abs(x) > 5.03:
        # Extend the stationary span between the ailerons and light housings.
        d, slope = blend(abs(x), 5.03, 5.31, TIP_SHIFT)
        x += copysign(d, x)
        y += d * DIHEDRAL
        nx = (nx - ny * copysign(slope * DIHEDRAL, x)) / (1 + slope)
    elif z < -1.32:
        # Taper into the cowl and move its forward inlet assembly as one piece.
        d, slope = blend(-z, 1.32, 2.25, NOSE_SHIFT)
        z += d
        nz /= 1 - slope
    else:
        return vertex
    return (x, y, z, *unit((nx, ny, nz)), u, v)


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
    if p[0] == "ANIM_trans" and p[3] == "-1.50848":
        return "\n".join((
            row,
            "ANIM_trans_begin sim/flightmodel2/gear/tire_vertical_deflection_mtr[0]",
            *(f"ANIM_trans_key {n/100:.2f} 0 0 {nose_travel(n/10):.8f}" for n in range(16)),
            "ANIM_trans_end",
        ))
    if p[0] == "ANIM_trans" and p[3] in ORIGINS:
        p[3] = p[6] = f"{float(p[3])+ORIGINS[p[3]]:.8f}"
    elif p[0] == "ANIM_trans" and p[3] == "-0.067740001":
        side = 1 if float(p[1]) < 0 else 2
        p[1] = p[4] = f"{float(p[1])+MAIN_DX[side]:.8f}"
        p[3] = p[6] = f"{float(p[3])+MAIN_DZ:.8f}"
    elif p[0] == "ATTR_landing_gear" and int(p[-2]) in MAIN_DX:
        p[1] = f"{float(p[1])+MAIN_DX[int(p[-2])]:.8f}"
        p[3] = f"{float(p[3])+MAIN_DZ:.8f}"
    elif p[0] == "LIGHT_PARAM":
        x, y, z, *_ = shell((*map(float, p[2:5]), 0, 1, 0, 0, 0))
        p[2:5] = [f"{axis:.8f}" for axis in (x, y, z)]
    elif p[0] == "ANIM_rotate_key" and p[2].lstrip("-") == "40.012508":
        # The donor maps 30 degrees to 40. Re-key only the main skin rotations,
        # leaving secondary linkage motion and left/right signs intact.
        p[1:] = ["32", "-32" if p[2].startswith("-") else "32"]
    elif p == ["TRIS", "353373", "30312"]:
        return "\n".join(pitch_groups())
    elif p == ["TRIS", "74511", "3012"]:
        return "# SR20 G6 has no TKS filler caps"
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
    for start in BLADES:
        radius = max(hypot(x,y) for x,y,*_ in vertices[start:start+872])
        for i in range(start, start+872):
            vertices[i] = blade(vertices[i], radius)
            rows[first+i] = vt(vertices[i])
    for draw, count, part in [(302847,10032,1), (312879,10032,2),
                              (322911,3342,"nose"), (326253,8232,"pant")]:
        for i in set(indices[draw:draw+count]):
            new = gear(vertices[i], part)
            if new != vertices[i]:
                rows[first+i] = vt(new)
                vertices[i] = new
    for lo,hi in [(17015,19394), (20887,25934), (27328,71044), (84433,84465), (88336,88948)]:
        for i in range(lo, hi):
            updated = shell(vertices[i])
            if updated != vertices[i]:
                rows[first+i] = vt(updated)
                vertices[i] = updated

    extra = {}
    ids = [extra.setdefault(v, len(vertices)+len(extra)) for tri in overlays(vertices, indices) for v in tri]
    rows[counts] = f"POINT_COUNTS {len(vertices)+len(extra)} 0 0 {len(indices)+len(ids)}"
    output = rows[:last] + [vt(v) for v in extra] + rows[last:commands]
    output.extend(f"IDX {i}" for i in ids)
    output.append(f"TRIS {len(indices)} {len(ids)}")
    output.extend(transform_command(row) for row in rows[commands:])
    convenience_lights.wing_tips(output)
    path.write_bytes(("\n".join(output)+"\n").encode("ascii"))
    return {"blade_diameter_in": 74, "trim_triangles": len(ids)//3, "cowling_shift_m": NOSE_SHIFT}
